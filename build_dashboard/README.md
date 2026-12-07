# Build room: the read-only VPS dashboard

Build room shows the shared remote Maven queue in a browser. It uses one Python
standard-library process, a static HTML page and a dedicated Cloudflare Tunnel.
It has no framework, npm dependencies, containers or separate database.

It observes the existing services. It cannot submit, cancel or retry builds,
change Maven settings, or restart the worker, scheduler or build Docker daemon.
No Columbus repository changes are needed.

## What it shows

- All submitters' waiting jobs in FIFO order: check, modules, threads, ID and wait.
- The active job, total elapsed time since submission, execution elapsed time,
  worker heartbeat and recent test milestones.
- Fifty recent terminal results, including test counts and cleanup status.
- Averages, medians and ranges from up to 100 successful jobs. Groups distinguish
  checks, modules, profiles, selected tests and thread counts.
- Current build-slice RAM, memory limit and swap use.

Total elapsed time begins at submission and includes waiting. Execution elapsed
time begins at the recorded Maven start and includes cleanup and result
collection. A job still preparing shows **Not started** for execution, while its
total and waiting timers continue. Clocks use server timestamps plus a monotonic
browser clock; refreshing, reloading or receiving cached status does not reset
them. Finished clocks and completed queue waits remain fixed. The historical
execution average is separate from the total, and its bar is hidden before a
recorded execution start. Queue waiting is separate from execution duration.
Unsuccessful, interrupted and source-changing jobs are excluded from averages.
Historical durations span different source revisions; they are not completion
guarantees or controlled performance comparisons.

The browser polls every ten seconds while visible. Responses are cached for five
seconds across viewers. Job metadata is cached between state changes, avoiding
repeated parsing of large source manifests. Only the last 64 KiB of an active
log is inspected; only exact test milestones are returned. Raw logs, environment
variables, callback URLs, credentials and arbitrary Maven properties are omitted.

## Installation layout

| Component | Location |
|---|---|
| Python and HTML | `/opt/sstack-build-dashboard/server.py`, `index.html` |
| Private configuration | `/etc/sstack/build-dashboard.json` |
| HTTP listener | `127.0.0.1:9186` |
| Dashboard service | `sstack-build-dashboard.service` |
| Tunnel binary | `/usr/local/bin/cloudflared` |
| Private connector token | `/etc/cloudflared/build-dashboard.token` |
| Tunnel service | `cloudflared-build-dashboard.service` |
| Local connector metrics | `127.0.0.1:9187` |

The dashboard has a 96 MiB memory cap, no swap and a 10% CPU cap. The connector
has a 160 MiB cap, no swap and a 20% CPU cap, with `GOMAXPROCS=1` and a 64 MiB Go
memory target. Both use low scheduling priority outside the build slice. Caps
are ceilings, not reservations or measured usage.

SQLite uses `mode=ro`, `query_only=ON`, short read transactions and a 100 ms busy
timeout. The observer never imports the worker's mutable `Store`. WAL readers
still coordinate through the shared-memory sidecar, so the sandbox permits
access to the state directory. Job files and the rest of the filesystem remain
mounted read-only. Do not bind-mount an individual `-shm` file: SQLite can replace
its inode. Do not use `immutable=1` on the live WAL database; it can miss jobs.

## Deploy without restarting builds

On a **fresh VPS**, use `packaging/remote-maven/install_server.py --with-dashboard`
as shown in the [server setup guide](../docs/remote-maven-setup.md). It stages the
dashboard, configuration helper and tunnel unit alongside the queue components,
without starting them or copying another server's credentials. Then run:

```bash
python3 /opt/sstack-build-dashboard/configure.py --hostname builds.example.com
```

This generates a unique random password and prints the path to its mode-0600
login record, `/var/lib/sstack-build-dashboard/login.json`. The dashboard config
contains only the digest. The command refuses existing configuration and does
not print a password, start services or change DNS. Replace the example hostname
with one you own, and continue with tunnel installation and activation below.

For an **existing VPS**, preserve the installed queue and use the following
standalone deployment steps. Do not rerun the fresh server installer over it.

1. Record `MainPID` and `ActiveEnterTimestamp` for `remote-maven.service`,
   `maven-scheduler.service` and `remote-maven-docker.service`.
2. Copy `server.py` and `index.html` into the separate root-owned dashboard
   directory. Do not overwrite the installed worker package.
3. Generate a password from at least 32 random bytes and store the login details
   privately outside Git. Create the following mode-0600 configuration.
   `auth_sha256` is the SHA256 hex digest of the UTF-8 `username:password` string;
   the fast digest requires a generated high-entropy password.

   ```json
   {
     "root": "/var/lib/sstack-remote-maven",
     "host": "127.0.0.1",
     "port": 9186,
     "auth_sha256": "<64-character SHA256 hex digest>",
     "cgroup_path": "/sys/fs/cgroup/sstack.slice/sstack-builds.slice",
     "runtime_seconds": 5400
   }
   ```

4. Install `sstack-build-dashboard.service`, validate with `systemd-analyze
   verify`, run `systemctl daemon-reload`, then enable/start only that unit.
   Check authenticated `/api/status` locally; unauthenticated requests must get
   401. `/healthz` returns no build data and needs no credentials.
5. Install the official `cloudflared` binary after verifying its SHA256 against
   the digest in Cloudflare's official GitHub release metadata. The initial live
   deployment used `2026.12.0`.
6. Create a dedicated remotely managed tunnel. Route an unused hostname such as
   `builds.satylabs.com` to `http://127.0.0.1:9186`, followed by a catch-all
   `http_status:404`. Create its proxied CNAME to `<tunnel-id>.cfargotunnel.com`.
   Preserve other DNS records and tunnels.
7. Save the dedicated connector token in its mode-0600 file. Install and start
   only `cloudflared-build-dashboard.service`. Its systemd `LoadCredential`
   configuration keeps the token out of process arguments. No inbound HTTP port
   or firewall change is required.
8. Check external HTTPS access: unauthenticated status must return 401, and the
   correct login must return live queue data. Verify the original build service
   identities are unchanged and build execution continues.

API provisioning needs **Zone: Read**, **DNS: Edit**, and **Cloudflare Tunnel:
Edit**, scoped to the domain and its account. DNS: Read differs from Zone: Read.
The account API token is only needed for provisioning. The connector retains
only its dedicated tunnel token. See Cloudflare's
[setup guide](https://developers.cloudflare.com/tunnel/get-started/) and
[run parameters](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/run-parameters/).

## Operate, upgrade or remove

```bash
systemctl status sstack-build-dashboard.service cloudflared-build-dashboard.service
journalctl -u sstack-build-dashboard.service -u cloudflared-build-dashboard.service --since '-15 minutes'
systemctl show sstack-build-dashboard.service cloudflared-build-dashboard.service \
  -p MemoryCurrent -p MemoryPeak -p CPUUsageNSec -p ActiveState
curl --fail http://127.0.0.1:9186/healthz
```

Upgrade only the dashboard source files and restart only its own service. Rotate
the login by replacing the configured digest, updating the private login record
and restarting the dashboard. Keep passwords out of shell arguments and Git.

To remove it, delete its dedicated DNS route, then stop/disable its two units.
Leave all remote Maven services, state, cgroups and accepted jobs intact.

## Verify

```bash
python3 -m unittest tests.test_build_dashboard -v

# Optional UI regression suite, using an existing jsdom installation:
node tests/test_build_dashboard_ui.cjs /absolute/path/to/node_modules/jsdom
```

Tests cover authentication, read-only HTTP behavior, WAL writer compatibility,
queue order, command-specific averages, private-data exclusion and bounded test
milestones. UI rendering is checked with jsdom when available. Live deployment
checks separately cover authenticated access and actual service resource use.
The UI timing cases cover preparing jobs, second-by-second updates, refresh and
reload, cached observations, execution start, frozen waiting time and completed
timers. No jsdom or Node dependency is installed on the VPS.
