#!/usr/bin/env python3
"""Run a bounded PostgreSQL read using a private connection file and psql.

The database role and READ ONLY transactions enforce database permissions.
SQL screening prevents common accidents; it is not a general SQL sandbox.
"""
import argparse
import csv
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile

PROBE = """SELECT json_build_object(
 'user', current_user, 'database', current_database(),
 'read_only', current_setting('transaction_read_only'),
 'elevated', EXISTS (
   WITH RECURSIVE inherited(oid) AS (
     SELECT oid FROM pg_roles WHERE rolname = current_user
     UNION SELECT m.roleid FROM pg_auth_members m JOIN inherited i ON m.member = i.oid
   ) SELECT 1 FROM pg_roles r JOIN inherited i ON r.oid = i.oid
     WHERE r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls
 ),
 'database_create', has_database_privilege(current_database(), 'CREATE'),
 'schema_create', EXISTS (SELECT 1 FROM pg_namespace WHERE nspname !~ '^pg_'
   AND nspname <> 'information_schema' AND has_schema_privilege(oid, 'CREATE')),
 'table_write', EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON c.relnamespace = n.oid
   WHERE c.relkind IN ('r','p','v','m','f') AND n.nspname !~ '^pg_'
   AND n.nspname <> 'information_schema'
   AND has_table_privilege(c.oid, 'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')),
 'sequence_write', EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON c.relnamespace = n.oid
   WHERE c.relkind = 'S' AND n.nspname !~ '^pg_' AND has_sequence_privilege(c.oid, 'UPDATE'))
);"""
FORBIDDEN = {"insert", "update", "delete", "merge", "create", "alter", "drop", "truncate",
             "grant", "revoke", "copy", "call", "do", "vacuum", "analyze", "refresh",
             "reindex", "cluster", "set", "reset", "commit", "rollback", "begin",
             "savepoint", "release", "prepare", "execute", "deallocate", "listen", "notify",
             "unlisten", "into", "lock"}
UNSAFE_FUNCTIONS = {"nextval", "setval", "set_config", "pg_sleep", "pg_sleep_for", "pg_sleep_until",
                    "pg_terminate_backend", "pg_cancel_backend", "pg_reload_conf", "pg_rotate_logfile",
                    "pg_read_file", "pg_read_binary_file", "pg_ls_dir", "pg_stat_file",
                    "lo_import", "lo_export", "lo_unlink", "dblink", "dblink_exec"}


def screened_sql(text):
    if not text.strip() or len(text) > 32768:
        raise ValueError("Provide one focused SQL read of at most 32768 characters")
    # Remove literals, quoted identifiers and nested comments before examining
    # SQL keywords. Retain a placeholder so quoted text cannot join tokens.
    visible, i = [], 0
    while i < len(text):
        if text.startswith("--", i):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end + 1
            visible.append(" ")
        elif text.startswith("/*", i):
            depth, i = 1, i + 2
            while i < len(text) and depth:
                if text.startswith("/*", i):
                    depth, i = depth + 1, i + 2
                elif text.startswith("*/", i):
                    depth, i = depth - 1, i + 2
                else:
                    i += 1
            if depth:
                raise ValueError("Unterminated SQL comment")
            visible.append(" ")
        elif text[i] in "'\"":
            quote, i = text[i], i + 1
            identifier = []
            while i < len(text):
                if text[i] == quote:
                    i += 1
                    if i < len(text) and text[i] == quote:
                        identifier.append(quote)
                        i += 1
                        continue
                    break
                if text[i] == "\\":
                    # Avoid ambiguous escape-string and client interpretations.
                    raise ValueError("Backslash escapes are outside this read helper's SQL subset")
                identifier.append(text[i])
                i += 1
            else:
                raise ValueError("Unterminated SQL literal or identifier")
            visible.append(" " + ("".join(identifier) if quote == '"' else "quoted") + " ")
        elif text[i] in "\\$":
            raise ValueError("psql commands, variables and dollar-quoted code are not supported")
        else:
            visible.append(text[i])
            i += 1
    normalized = "".join(visible).strip()
    if ";" in normalized:
        raise ValueError("Use one SQL read without a semicolon; the helper supplies transaction boundaries")
    words = re.findall(r"[A-Za-z_][A-Za-z_0-9]*", normalized.lower())
    if not words or words[0] not in {"select", "with", "explain"}:
        raise ValueError("Only SELECT, read-only WITH, or non-executing EXPLAIN is supported")
    if FORBIDDEN.intersection(words):
        raise ValueError("SQL contains a write, lock, transaction or execution keyword")
    if any(w in UNSAFE_FUNCTIONS or w.startswith(("pg_advisory_", "pg_logical_", "dblink_")) for w in words):
        raise ValueError("SQL contains a function outside read-only investigation")
    if words[0] == "explain" and "select" not in words:
        raise ValueError("EXPLAIN must describe a SELECT")
    return text.strip(), words[0] == "explain"


def private_file(path):
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Connection file must be owned by this user and readable only by its owner")


def connection(path):
    private_file(path)
    data = json.loads(path.read_text())
    if set(data) - {"host", "port", "database", "user", "password", "sslrootcert"}:
        raise ValueError("Unexpected connection settings; do not supply a DSN or admin options")
    for key in ("host", "database", "user", "password", "sslrootcert"):
        if not isinstance(data.get(key), str) or not data[key] or any(c in data[key] for c in "\x00\r\n"):
            raise ValueError("Missing or invalid connection field: " + key)
    if not re.fullmatch(r"[A-Za-z0-9.-]+", data["host"]):
        raise ValueError("Use the selected database's DNS hostname")
    if data["user"].lower() in {"doadmin", "postgres", "root"}:
        raise ValueError("Supply a dedicated read-only database user")
    if type(data.get("port")) is not int or not 1 <= data["port"] <= 65535:
        raise ValueError("Supply a valid integer PostgreSQL port")
    if not Path(data["sslrootcert"]).is_absolute() or not Path(data["sslrootcert"]).is_file():
        raise ValueError("The selected cluster's TLS CA file is missing")
    return data


def pgpass(value):
    return str(value).replace("\\", "\\\\").replace(":", "\\:")


def invoke(executable, env, sql, timeout, csv_output=False):
    argv = [executable, "-X", "--quiet", "--no-password", "--set", "ON_ERROR_STOP=1"]
    argv += ["--csv"] if csv_output else ["--tuples-only", "--no-align"]
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        result = subprocess.run(argv, input=sql.encode(), env=env, stdout=output,
                                stderr=errors, timeout=timeout + 5)
        output.seek(0)
        errors.seek(0)
        body = output.read(65537)
        error = errors.read(8192).decode(errors="replace")
    return result.returncode, body[:65536].decode(errors="replace"), len(body) > 65536, error


def run(config, sql, limit=100, timeout=10):
    if type(limit) is not int or not 1 <= limit <= 500 or type(timeout) is not int or not 1 <= timeout <= 30:
        raise ValueError("Row limit must be 1–500 and timeout 1–30 seconds")
    query, explain = screened_sql(sql)
    executable = shutil.which("psql")
    if not executable:
        raise ValueError("psql is required; install the PostgreSQL client before using this connector")
    # Do not inherit a service file, arbitrary PGOPTIONS or another DB target.
    env = {k: v for k, v in os.environ.items() if not k.startswith("PG")}
    env.update(PGHOST=config["host"], PGPORT=str(config["port"]), PGDATABASE=config["database"],
               PGUSER=config["user"], PGSSLMODE="verify-full", PGSSLROOTCERT=config["sslrootcert"],
               PGCONNECT_TIMEOUT=str(timeout),
               PGOPTIONS="-c default_transaction_read_only=on -c statement_timeout=" + str(timeout * 1000) +
               " -c lock_timeout=1000 -c idle_in_transaction_session_timeout=15000 -c search_path=pg_catalog,public")
    with tempfile.TemporaryDirectory(prefix="agent-db-readonly-") as temp:
        password_file = Path(temp) / "pgpass"
        fd = os.open(password_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(":".join(pgpass(config[k]) for k in ("host", "port", "database", "user", "password")) + "\n")
        env["PGPASSFILE"] = str(password_file)
        code, body, truncated, error = invoke(executable, env, "BEGIN READ ONLY;\n" + PROBE + "\nROLLBACK;", timeout)
        if code or truncated:
            raise ValueError("Read-only role verification failed: " + error.replace(config["password"], "[redacted]"))
        rows = [line for line in body.splitlines() if line.startswith("{")]
        if len(rows) != 1:
            raise ValueError("Could not verify PostgreSQL role restrictions")
        role = json.loads(rows[0])
        if role["read_only"] != "on" or role["user"] != config["user"] or role["database"] != config["database"]:
            raise ValueError("Unexpected database identity or transaction mode")
        if any(role[k] for k in ("elevated", "database_create", "schema_create", "table_write", "sequence_write")):
            raise ValueError("Database user has elevated or write privileges; supply a restricted user")
        statement = query if explain else "SELECT * FROM (\n" + query + "\n) AS bounded_read LIMIT " + str(limit)
        code, body, truncated, error = invoke(executable, env, "BEGIN READ ONLY;\n" + statement + "\n;\nROLLBACK;", timeout, True)
        if code:
            raise ValueError("Read query failed: " + error.replace(config["password"], "[redacted]"))
    if truncated:
        return {"role_verified": True, "read_only": True, "rows": [], "truncated": True,
                "row_limit": limit, "statement_timeout_seconds": timeout,
                "note": "Output exceeded 64 KiB; select fewer/smaller columns or rows."}
    reader = csv.DictReader(io.StringIO(body))
    sensitive = re.compile(r"password|passwd|secret|token|authorization|cookie|private.?key", re.I)
    records = [{key: "[redacted]" if key and sensitive.search(key) else value
                for key, value in row.items()} for row in reader]
    return {"role_verified": True, "read_only": True, "rows": records[:limit],
            "truncated": truncated or len(records) > limit, "row_limit": limit,
            "statement_timeout_seconds": timeout}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--connection-file", type=Path, required=True)
    parser.add_argument("--sql-file", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--timeout", type=int, default=10)
    args = parser.parse_args()
    if not 1 <= args.limit <= 500 or not 1 <= args.timeout <= 30:
        parser.error("Row limit must be 1–500 and timeout 1–30 seconds")
    try:
        result = run(connection(args.connection_file), args.sql_file.read_text(), args.limit, args.timeout)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, KeyError, TypeError, csv.Error, subprocess.TimeoutExpired) as exc:
        parser.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    main()
