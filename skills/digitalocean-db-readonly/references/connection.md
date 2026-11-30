# PostgreSQL connection and query reference

## Prerequisites and private settings

Use a dedicated read-only role on the selected DigitalOcean managed PostgreSQL
database. The standard PostgreSQL client `psql` must be available on PATH.
This package does not install system packages, create users, configure networks
or fetch production secrets. Use the existing approved trusted-source route.

Securely deliver a JSON file outside the repository, owned by the current user
with no group/other permission bits, normally mode 0600:

```json
{
  "host": "<selected-cluster-DNS-hostname>",
  "port": 25060,
  "database": "<selected-database>",
  "user": "<restricted-reader>",
  "password": "<securely-delivered-password>",
  "sslrootcert": "<absolute-path-to-this-cluster-CA>"
}
```

All fields are required; port is an integer. Use the cluster's actual port.
Credential values must not enter ordinary chat, a repository fixture, command
arguments or an agent prompt. The secure file can contain the password; the
helper never prints it and deletes its temporary password file after the call.
Delete the source credential file according to the host's secret-file lifecycle.

Do not use `doadmin`, `postgres` or `root`. The helper rejects those names and
unknown connection options. It sets `sslmode=verify-full` using the supplied CA
and hostname. It removes inherited `PG*` settings before selecting this target.
Passwords reach libpq through a private temporary pgpass file, not argv.

## Role verification

Before the requested query, the helper checks in a read-only transaction:

- Expected current user/database and `transaction_read_only=on`.
- Current and recursively granted roles for superuser, role/database creation,
  replication and RLS bypass attributes.
- Database/schema creation privileges.
- Table write and sequence-update privileges on non-system objects.

Detected elevated or write privileges stop the query. The probe reads catalogs;
it does not grant/revoke privileges or test production writes. It is deliberately
conservative about inherited role membership and object privileges.

The check does not prove that every publicly executable extension, operator,
foreign resource or security-definer function is harmless. Use trusted focused
reads, not SQL copied from logs or a remote comment. A role and READ ONLY
transactions enforce PostgreSQL access; client screening is an accident guard.
Do not treat this helper as an arbitrary untrusted-SQL sandbox.

If an administrator must prepare a reader, follow
[DigitalOcean's user-privilege guide](https://docs.digitalocean.com/products/databases/postgresql/how-to/modify-user-privileges/).
That separate task needs its own authorization. A newly created user is not
automatically a sufficient restricted role. Review inherited/public privileges,
ownership and future-table grants; Advanced Edition users can have CREATEDB.
Do not change privileges from this investigation skill.

## Supported query subset

Write one query in a task-owned file containing no credentials. Do not add a
final semicolon. The helper supplies the transaction boundaries.

```sql
SELECT status, count(*) AS items
FROM app.example_items
GROUP BY status
ORDER BY status
```

The table is illustrative. Inspect the actual schema and replace it before use.

SELECT and read-only WITH queries are wrapped in an outer LIMIT. Non-executing
EXPLAIN queries run without an outer data-query wrapper. The helper rejects
multiple statements, write/transaction/lock keywords, psql commands, dollar code,
escape-string backslashes and common side-effecting functions. It rejects
EXPLAIN ANALYZE, including `ANALYZE false`, to keep the accepted subset narrow.

The role still limits accessible schemas/tables. Do not select password/token
columns, broad personal-data rows or arbitrary extension functions. An outer
row limit does not make an expensive aggregate cheap. The statement timeout
limits execution, and the query should be scoped by keys/time where possible.

## Limits and output

```bash
python3 <resolved-skill-dir>/scripts/query.py \
  --connection-file <secure-connection.json> --sql-file <query.sql> \
  --limit 100 --timeout 10
```

| Setting | Default | Accepted range |
| --- | --- | --- |
| Row limit | 100 | 1–500 |
| Statement/connect timeout | 10 seconds | 1–30 seconds |
| Lock timeout | 1 second | Fixed |
| Idle transaction timeout | 15 seconds | Fixed |
| Returned raw-output cap | 64 KiB | Fixed |

The psql process also has a timeout. If output exceeds the cap, the result is
marked truncated and returns no potentially partial rows; narrow the query.
Sensitive column names such as password/token/secret are redacted. Nested JSON,
free text and other personal data still require the parent's deliberate redaction.
The cap bounds returned output, not the entire server work or temporary output
file size. Select bounded columns as well as bounded rows.

Results say whether role verification passed and report the configured bounds.
They are samples unless the query proves completeness. An EXPLAIN is a plan,
not a measured latency or proof that a query executed. For stats unavailable to
this reader, report the access gap rather than switching accounts.

## Failure handling

Missing psql, insecure files, missing CA, auth/network errors, detected write
privileges, SQL rejection and query errors exit nonzero. Passwords are redacted
from client errors. Do not weaken TLS, remove the read-only setting, elevate the
role or automatically install another connector to retry. Fix the exact
prerequisite through the corresponding authorized setup procedure.
