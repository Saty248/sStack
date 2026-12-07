# Build dashboard deployment validation

Validated on December 7, 2026 at 13:24 UTC on the dedicated build VPS,
`159.195.4.223`.

## Result

The dashboard is available at **https://builds.satylabs.com**. It requires the
separate dashboard login. Passwords and administrative credentials are outside
the repository and are not included in this report.

External checks verified TLS, an unauthenticated `401` login challenge,
authenticated `200` responses from `/` and `/api/status`, and the active-job
milestone endpoint. The static page was 13,627 bytes. Its live response contained
eight waiting jobs, one preparing job and 87 eligible successful history records.
These counts are observations, not fixed dashboard settings.

The domain's existing Cloudflare browser integrity policy rejected the default
Python urllib user agent with error 1010. Browser-compatible requests passed.
No zone security policy was changed.

## Existing builds

These services retained both their original main process IDs and activation
times throughout installation:

| Service | Main PID | Active since, server timezone |
|---|---:|---|
| `remote-maven.service` | 2589633 | December 4, 23:36:03 CET |
| `maven-scheduler.service` | 7799 | December 4, 08:20:35 CET |
| `remote-maven-docker.service` | 127808 | December 4, 09:24:40 CET |

The active remote job was already preparing at the first VPS inspection. It was
still preparing at final validation, with a fresh worker heartbeat and advancing
observer log. This deployment did not run Maven or establish a completed Maven
test result. No existing service, accepted job, build package, queue policy,
memory cap, swap configuration or firewall rule was changed.

## Observed resources

| New service | Current memory | Peak memory | Configured maximum |
|---|---:|---:|---:|
| Dashboard | 16,707,584 bytes | 18,710,528 bytes | 96 MiB |
| Tunnel connector | 21,561,344 bytes | 22,114,304 bytes | 160 MiB |

Combined current usage was approximately **36.5 MiB** at this observation. This
is one live sample, not a load-test result or a memory reservation. Both units
run with low scheduling priority and separate CPU/memory caps outside the build
slice. Cloudflared `2026.12.0` was verified against its official release asset
SHA256 before installation.

## Behavior checks

- Six Python tests passed: authentication and loopback enforcement, read-only
  HTTP behavior, WAL writer compatibility, FIFO order, grouped averages,
  private-data exclusion and bounded milestone extraction.
- A jsdom check rendered the actual live payload: eight queue rows and fifty
  recent-result rows. HTML injection stayed inert; connection failure retained
  the last observation, and a later successful refresh cleared the error.
- Deployment source hashes matched the local Python and HTML files.
- `git diff --check` passed. No browser screenshot or new Maven run was claimed.

Initial filesystem sandbox testing exposed SQLite WAL's shared-memory access
requirement. The dashboard's own unit was corrected and restarted; the existing
build units were not. Database access remains `mode=ro` plus `query_only=ON`.
Large immutable manifests are cached between job state changes to keep repeated
observations small.

For setup and operational commands, see the
[dashboard README](../build_dashboard/README.md).

## Timer correction — December 7, 13:40 UTC

### Test strategy

Use persisted submission/start/finish timestamps for job timing. Anchor browser
updates to a fresh server time and a monotonic browser clock, independently of
the cached metadata observation. Test visible counters in the DOM and verify the
actual Cloudflare-served HTML and API after deployment.

### Tests added or updated

- `tests/test_build_dashboard.py`: preparing, running, completed and cancelled
  job totals; frozen terminal waiting time; fresh HTTP clock anchor.
- `tests/test_build_dashboard_ui.cjs`: second-by-second total time, unstarted
  execution, refresh and reload continuity, cached observations, transition to
  execution, fixed completed waiting time, finished clocks, and hours with
  visible seconds.

### Commands run

```bash
python3 -m unittest tests.test_build_dashboard -v
node tests/test_build_dashboard_ui.cjs /path/to/an/existing/node_modules/jsdom
git diff --check
```

All seven Python tests and the UI timing scenarios passed. Both new timing tests
failed on the original implementation before the repair. The actual public page
also rendered its live payload and advanced the total by five seconds without
starting a fabricated execution clock. HTTPS authentication remained intact.

### Coverage of acceptance criteria

The panel now shows **Total elapsed** from submission and **Execution elapsed**
from the recorded Maven start. It never converts a missing start into zero and
then increments that value. Counters survive automatic refresh and page reload;
the average-duration bar is hidden before execution begins. The section is named
**Current job** because an accepted job can still be preparing.

During public validation, job `309f6694a98c4a7f882461d0413fe737` showed approximately
1h 31m total and **Not started** for execution. An independent scheduler status
read confirmed no running request and a resource-memory wait. The existing
memory gate was not changed.

Only the dashboard service restarted. Worker, scheduler, build Docker and tunnel
process IDs and activation times matched before and after. Source hashes matched
the deployed Python and HTML; the previous files were backed up on the VPS at
`/var/backups/sstack-build-dashboard/timer-20261207T134033Z`.

### Remaining gaps

No new Maven job was started to test the dashboard. Execution-start and completed
clock transitions were verified with controlled job timestamps; the real
preparing-state clock was checked through public HTTPS. DOM checks do not claim a
browser screenshot or hardware-rendered layout check.
