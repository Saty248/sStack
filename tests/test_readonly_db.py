"""Exercise SQL/credential boundaries with a fake psql, never a production DB."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "skills/digitalocean-db-readonly/scripts/query.py"
spec = importlib.util.spec_from_file_location("readonly_query", HELPER)
query = importlib.util.module_from_spec(spec)
spec.loader.exec_module(query)


class SQLScreenTests(unittest.TestCase):
    def test_select_cte_plan_literals_and_nested_comments(self):
        for sql in ("SELECT id, name FROM app.items", "WITH x AS (SELECT 1 AS id) SELECT id FROM x",
                    "SELECT 'delete; update' AS note", "SELECT /* outer /* nested */ safe */ count(*) FROM app.items",
                    "EXPLAIN (FORMAT JSON) SELECT id FROM app.items"):
            self.assertEqual(query.screened_sql(sql)[1], sql.startswith("EXPLAIN"))

    def test_writes_transactions_psql_execution_and_multistatements_are_rejected(self):
        for sql in ("DELETE FROM app.items", "SELECT 1; DELETE FROM app.items", "SELECT 1;",
                    "WITH x AS (DELETE FROM app.items RETURNING *) SELECT * FROM x",
                    "SELECT * INTO scratch FROM app.items", "SELECT * FROM app.items FOR UPDATE",
                    "EXPLAIN ANALYZE SELECT 1", "SELECT pg_sleep(10)", 'SELECT "pg_sleep"(10)',
                    "SELECT set_config('transaction_read_only', 'off', true)", "SELECT nextval('seq')",
                    "SELECT 1\\gexec", "SELECT $$code$$", "/* unterminated", "SELECT 'unterminated"):
            with self.subTest(sql=sql), self.assertRaises(ValueError):
                query.screened_sql(sql)


class ReadOnlyConnectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="db test's spaces ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.ca = self.root / "ca.crt"
        self.ca.write_text("fixture CA; not a real TLS test\n")
        self.connection = self.root / "connection.json"
        self.config = {"host": "fixture.db.example.invalid", "port": 25060, "database": "fixture",
                       "user": "fixture_reader", "password": "fixture-password:no-real-credentials",
                       "sslrootcert": str(self.ca)}
        self.write_config()
        self.sql = self.root / "query.sql"
        self.sql.write_text("SELECT id, name FROM app.items")
        self.audit = self.root / "audit.jsonl"
        executable = self.bin / "psql"
        executable.write_text("#!" + sys.executable + "\n" + r'''
import json, os, stat, sys
from pathlib import Path
text = sys.stdin.read()
assert '-X' in sys.argv and '--quiet' in sys.argv and '--no-password' in sys.argv
assert os.environ['PGSSLMODE'] == 'verify-full'
assert 'default_transaction_read_only=on' in os.environ['PGOPTIONS']
assert 'statement_timeout=' in os.environ['PGOPTIONS']
assert 'lock_timeout=1000' in os.environ['PGOPTIONS']
assert text.startswith('BEGIN READ ONLY;') and text.rstrip().endswith('ROLLBACK;')
assert 'PGPASSWORD' not in os.environ and 'PGSERVICE' not in os.environ
password_file = Path(os.environ['PGPASSFILE'])
assert stat.S_IMODE(password_file.stat().st_mode) == 0o600
assert 'fixture-password' not in ' '.join(sys.argv) and 'fixture-password' not in text
with open(os.environ['WORKFLOW_DB_AUDIT'], 'a') as stream:
    stream.write(json.dumps({'sql': text, 'argv': sys.argv, 'password_file': str(password_file)}) + '\n')
if 'json_build_object' in text:
    role = {'user': os.environ['PGUSER'], 'database': os.environ['PGDATABASE'], 'read_only': 'on',
            'elevated': False, 'database_create': False, 'schema_create': False,
            'table_write': False, 'sequence_write': False}
    role.update(json.loads(os.environ.get('WORKFLOW_ROLE_OVERRIDE', '{}')))
    print(json.dumps(role))
elif 'intentional_failure' in text:
    print('fixture-password:no-real-credentials', file=sys.stderr)
    sys.exit(1)
elif os.environ.get('WORKFLOW_LARGE_OUTPUT'):
    print('payload\n' + 'x' * 70000)
else:
    assert 'LIMIT 3' in text or 'EXPLAIN' in text
    print('id,name,api_token\n1,one,fixture-sensitive-value\n2,two,fixture-sensitive-value')
''')
        executable.chmod(0o700)
        self.env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ.get("PATH", ""),
                        WORKFLOW_DB_AUDIT=str(self.audit), PGPASSWORD="do-not-inherit", PGSERVICE="do-not-inherit")

    def write_config(self):
        self.connection.write_text(json.dumps(self.config))
        self.connection.chmod(0o600)

    def run_query(self, ok=True, **env):
        result = subprocess.run([sys.executable, str(HELPER), "--connection-file", str(self.connection),
                                 "--sql-file", str(self.sql), "--limit", "3"],
                                text=True, capture_output=True, env=dict(self.env, **env))
        self.assertEqual(result.returncode == 0, ok, result.stderr + result.stdout)
        self.assertNotIn(self.config["password"], result.stderr + result.stdout)
        return json.loads(result.stdout) if ok else result

    def test_bounded_read_tls_private_password_and_redaction(self):
        result = self.run_query()
        self.assertTrue(result["role_verified"])
        self.assertEqual(len(result["rows"]), 2)
        self.assertEqual(result["rows"][0]["api_token"], "[redacted]")
        self.assertNotIn("fixture-sensitive-value", json.dumps(result))
        calls = [json.loads(line) for line in self.audit.read_text().splitlines()]
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(not Path(call["password_file"]).exists() for call in calls))

    def test_elevated_inherited_or_write_privileges_stop_before_query(self):
        for field in ("elevated", "database_create", "schema_create", "table_write", "sequence_write"):
            self.audit.unlink(missing_ok=True)
            self.run_query(ok=False, WORKFLOW_ROLE_OVERRIDE=json.dumps({field: True}))
            self.assertEqual(len(self.audit.read_text().splitlines()), 1)

    def test_unexpected_database_identity_or_transaction_mode_is_rejected(self):
        for field, value in (("user", "another_user"), ("database", "another_db"), ("read_only", "off")):
            self.run_query(ok=False, WORKFLOW_ROLE_OVERRIDE=json.dumps({field: value}))

    def test_insecure_connection_file_admin_and_missing_ca_are_rejected(self):
        self.connection.chmod(0o644)
        self.run_query(ok=False)
        self.connection.chmod(0o600)
        self.config["user"] = "doadmin"
        self.write_config()
        self.run_query(ok=False)
        self.config["user"] = "fixture_reader"
        self.config["sslrootcert"] = str(self.root / "missing-ca")
        self.write_config()
        self.run_query(ok=False)

    def test_large_results_do_not_become_misleading_partial_rows(self):
        result = self.run_query(WORKFLOW_LARGE_OUTPUT="1")
        self.assertTrue(result["truncated"])
        self.assertEqual(result["rows"], [])

    def test_password_is_redacted_from_client_failure(self):
        self.sql.write_text("SELECT intentional_failure FROM app.items")
        result = self.run_query(ok=False)
        self.assertIn("[redacted]", result.stderr)


if __name__ == "__main__":
    unittest.main()
