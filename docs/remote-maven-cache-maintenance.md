# Recover an idle queue blocked by cold build cache

The dedicated build VPS can retain file cache after Maven and its containers
finish. Linux may report ample `MemAvailable` while the build slice still has a
large `memory.current` charge. The scheduler's strict `memory.high`/`memory.max`
headroom check can then keep the next job waiting indefinitely.

The cache-maintenance timer recovers real cgroup headroom. Fresh remote-server
installations include it and start it with the scheduler. It preserves
the existing admission rule, healthy interval, FIFO ordering and resource caps.
It does not estimate cache as already free, override admission or restart the
in-memory scheduler. Accepted requests retain their original connections.

## Conditions and bounded action

Every 30 seconds, a short Python process checks the existing scheduler socket.
It requests reclamation only when:

1. The fixed-host scheduler reports no running request, no cleanup block, and a
   waiting head explicitly blocked by the same memory threshold as the config.
2. Host `MemAvailable` already meets that threshold; only cgroup headroom fails.
3. The selected build subtree has enough clean inactive file cache after
   conservatively subtracting all dirty and writeback pages.
4. A second status read still reports the same kind of idle memory block, and
   the final observation is fresh.

It writes one request to the build slice's `memory.reclaim`, using
`swappiness=0`. The requested size is the headroom deficit plus a 256 MiB margin,
capped at 512 MiB per invocation. The kernel can reclaim more or less than
requested; the tool records the actual charge change. Partial reclamation
(`EAGAIN`) is measured. Other failures, missing measurements, unsupported flags
and conflicting policy refuse action; there is no unrestricted fallback.

The original scheduler then measures actual headroom again and applies its
existing five-second healthy interval. No build is submitted or retried by this
tool. It does not touch `vm.drop_caches`, limits, queue records or source files.

The two idle observations reduce the start/reclaim race; they are not an atomic
lock on admission. A request that begins immediately afterward remains subject
to bounded file-cache reclamation rather than a kill, cancellation or limit
change. The helper itself does not have authority to submit scheduler overrides.

The [kernel cgroup documentation](https://docs.kernel.org/admin-guide/cgroup-v2.html#memory)
describes `memory.reclaim`, its best-effort behavior and swappiness control. The
live VPS runs Linux 6.12.111 and supports this interface. A host without the
required kernel interface must not activate this component.

## Files and deployment

For a new VPS, follow the [normal server setup](remote-maven-setup.md). The fresh
remote-server installer stages this component by default and adds its timer to
the scheduler's `Wants`. Staging does not start any service; scheduler activation
starts the timer. The following procedure adds it to an **existing** deployment
without restarting the scheduler.

Source files:

- `maven_scheduler/cache_reclaim.py`: standard-library-only tool, also executable
  as a standalone script.
- `packaging/remote-maven/sstack-cache-reclaim.service` and `.timer`.
- `tests/test_maven_cache_reclaim.py`.

On the dedicated VPS, copy the script to the root-owned
`/opt/sstack-cache-reclaim/cache_reclaim.py` and the units to
`/etc/systemd/system/`. This does not replace any installed scheduler or worker
module. The units target `/sys/fs/cgroup/sstack.slice/sstack-builds.slice` and
read `/etc/maven-scheduler/config.json`. Validate these paths for another VPS.

Before applying, inspect the scheduler and run the dry-run from the host:

```bash
install -d -m 700 /run/sstack-cache-reclaim
python3 -I -B /opt/sstack-cache-reclaim/cache_reclaim.py \
  --config /etc/maven-scheduler/config.json \
  --cgroup /sys/fs/cgroup/sstack.slice/sstack-builds.slice
```

After reviewing the result, install/validate the supplied units and activate only
the new maintenance service and timer:

```bash
systemd-analyze verify /etc/systemd/system/sstack-cache-reclaim.service \
  /etc/systemd/system/sstack-cache-reclaim.timer
systemctl daemon-reload
systemctl start sstack-cache-reclaim.service
systemctl enable --now sstack-cache-reclaim.timer
```

The oneshot runs at low priority, with a 48 MiB memory cap, no swap, a 10% CPU cap
and a 15-second timeout. It is outside the build slice. Its sandbox permits
writing only the target `memory.reclaim` and its private runtime lock directory.
`CAP_SYS_PTRACE` permits the read check of PID 1's namespace identities; the tool
does not attach to or signal processes. No existing service needs a restart.

Observe it with:

```bash
systemctl list-timers --all sstack-cache-reclaim.timer
journalctl -u sstack-cache-reclaim.service --since '-30 minutes'
maven-schedule status
```

To disable future checks without disturbing builds:

```bash
systemctl disable --now sstack-cache-reclaim.timer
```

The general skill installer and the separate host-local scheduler installer do
not activate this component. The dedicated **remote-server** installer includes
it. A repository pull alone does not change an already installed VPS package;
use this add-on procedure for an existing deployment rather than rerunning the
fresh installer over live services.

## Regression checks

```bash
python3 -m unittest tests.test_maven_cache_reclaim tests.test_maven_resources \
  tests.test_maven_coordinator -v
```

The regression recreates the cache-only block and proves the unchanged admission
sampler accepts the recovered budget. Other cases cover dry-run behavior, active
jobs, cleanup blocks, changed heads, genuine host pressure, insufficient clean
cache, invalid counters, threshold mismatch, partial reclaim and unsupported
kernel flags.

## Live validation on December 7, 2026

The initial read-only diagnosis found approximately 29.4 GiB host `MemAvailable`
but only 7.91 GiB raw headroom below the build slice's 26 GiB `memory.high`.
The scheduler had no running job; its original waiting request was
`35d752d477f34a399b32fda8dc5d60bc`, for accepted remote job
`309f6694a98c4a7f882461d0413fe737`.

The first live request asked the kernel to reclaim 366,379,008 bytes. The observed
charge reduction was 396,849,152 bytes; headroom rose from 8,491,991,040 to
8,888,840,192 bytes. This demonstrates why requested and observed reclamation
are recorded separately. The original request then passed the existing healthy
interval and started Maven at 14:07:12 UTC without resubmission.

The accepted job completed successfully: **389 tests reported, zero failures,
zero errors and one skip**, with cleanup verified. The timer subsequently
recovered another idle cache block, and the next job
`cdf6e6f8aad24f14a7c1beda64140a70` was observed running. A dry-run during execution
returned `skipped`, and the timer remained scheduled.

Worker, scheduler, dedicated Docker, dashboard and tunnel PIDs and activation
times matched before and after activation. The admission configuration hash,
26 GiB soft limit, 28 GiB hard limit and 8 GiB swap allowance were unchanged.
No accepted job or running build was cancelled, restarted or duplicated.

All **36 focused resource/coordinator/maintenance tests passed**, including ten
new maintenance tests, and `git diff --check` passed. The first sandboxed service
probe refused action before reclamation because it lacked permission to inspect
PID 1's namespaces. The final unit grants only the capability required for that
read check and completed successfully. No namespace validation was bypassed.

Private deployment receipts are stored outside Git under the administrator's
`~/.local/state/sstack/build-dashboard-admin/` directory; no SSH or Cloudflare
credential is included in this document.

## Fresh-server publication checks

The fresh remote-server installer now stages cache maintenance by default and
adds its timer to scheduler startup. Its `--with-dashboard` option stages the
authenticated dashboard and its separate configuration helper. No live login,
SSH key or Cloudflare connector token is copied into these packages.

Before publication, the complete Python suite ran **193 tests with seven skips**
and no failures. Six fresh-install/configuration tests cover staged files,
startup wiring, existing-target preservation, CLI setup and unique private
logins. UI clock regressions passed separately. `install.py --check` verified
45 skill links and all 554 bundled pstack files; `git diff --check` passed.

Fresh setup was exercised in isolated destination directories. A new VPS still
needs the documented host toolchains, kernel/cgroup checks, private SSH and tunnel
credentials, and live execution/callback acceptance tests. A source checkout
alone does not configure or activate a machine.
