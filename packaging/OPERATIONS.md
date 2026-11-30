# Scheduler operations (pre-release)

**Pre-release:** A focused security review and cross-user integration tests have been performed. The user-selected 8 GiB build assumption is not a measured upper bound; verify it under realistic conditions before depending on it.

## Before setup

Verify the service runs on the host, not inside a container hiding cgroup ancestors. Confirm systemd, cgroup v2, and memory controller files are available. If optional CPU checks are enabled, PSI is required and a finite CPU quota on any visible ancestor causes ordinary builds to wait until timeout. Establish which accounts should see one another's build owner and project path. Direct Maven invocations and independently managed containers can bypass the scheduler.

Measure representative compile, test, and verify workloads, including host-wide demand from containers started by tests. Record peak memory and CPU pressure, normal and peak background service usage, and reserve sufficient capacity for those services. The earlier local compile measurement is not sufficient for test thresholds. Record the evidence and chosen memory headroom for each host. CPU checks are explicitly disabled in the supplied configuration, so high CPU use does not prevent admission. Sampling is periodic, so admission cannot guarantee later capacity and builds are not stopped automatically when load rises.

## Setup after validation

1. From a trusted root-owned checkout, run `sudo python3 packaging/install_scheduler.py`. It refuses to replace existing scheduler files and does not configure or start anything. The root-owned code and every ancestor of the installation paths must not be group/world writable or symlinks.
2. Create the `maven-build` group if it does not already exist, after checking that its name is not used for an unrelated purpose. Add only participating accounts. Group membership changes generally require a new login.
3. Create root-owned `/etc/maven-scheduler` and `/etc/maven-scheduler/config.json`; ensure neither is group/world writable. The supplied `packaging/config.template.json` sets `min_available_bytes` to 10 GiB, `cpu_checks` to false, `healthy_seconds` to 30, and `max_wait_seconds` to 3600. The 30-second healthy interval and one-hour maximum queue wait are initial operational settings, not build time limits; adjust them as appropriate. The memory value is based on the user-provided assumption and reserve, not a measured peak. With CPU checks disabled, the scheduler can start a build even when CPUs are busy.
4. Verify the host view assertion in the unit's `--confirm-host-view` flag. Namespace matching checks alone do not prove that a container exposes all host ancestors. Then run `sudo systemctl daemon-reload` and start `maven-scheduler.service`. Enable it only when automatic startup is intended.
5. As separate participating users, check `maven-schedule status`, run two representative builds, and confirm FIFO, the waiting reason, completion, and cleanup. Test a waiting cancellation, a running cancellation with descendants, a timeout, and a service restart in a controlled maintenance window. Do not infer safety from unit tests alone.

Users can source `/opt/maven-scheduler/shell-integration.sh` for opt-in `mvn` and `mvnw` functions. `mvnw` is a helper that runs the local `./mvnw` through the scheduler; a direct `./mvnw` bypasses it. Other shells, tools, agents, absolute paths, and `command mvn` must explicitly opt in. `maven-schedule run --override -- mvn ...` skips the queue and resource checks, warns the caller, and may overlap an ordinary build.

The client captures its nice value and umask for each request. These settings
reach the actual contained build, not only the queueing client. They are applied
after the launcher drops user privileges. A denied priority change fails the
build without granting privileges or selecting a different setting. Other
process attributes, such as shell resource limits, are not forwarded.

When updating this protocol, deploy matching client and daemon revisions after
accounting for running builds. Old run messages without process settings are
rejected. Do not hot-replace an active service's code: use the documented
stop/verified-cleanup/removal procedure, then install the reviewed revision.

## Status and recovery

The updated client uses a 30-second service-response timeout for connection,
submission, status and each update. The daemon normally emits an update every
five seconds, so regular queue/build heartbeats allow a healthy command to run
longer than 30 seconds. To change the response timeout, put the global option
before the action: `maven-schedule --heartbeat-timeout 45 run -- mvn verify`.
It accepts a finite positive number and does not set a build runtime limit.

On a missed response the client fails and closes its connection. A responsive
daemon cancels a waiting request or terminates the running build and verifies
cleanup; a stalled daemon cannot guarantee immediate cleanup. Inspect its status,
journal and cgroup before resubmitting. There is no automatic retry or bypass.

DeliverV2 supplies a private `MAVEN_SCHEDULER_PROGRESS_FILE` path for structured
client telemetry. The client writes only bounded state, wait-reason categories,
request identity, timestamps and durations, then removes the variable from the
build environment. Command arguments and raw logs are excluded. The checkpoint
emits safe live progress and offers a nonblocking task-status snapshot.

Deploy the updated client package on each scheduler host to enable these client
features. Global skill links do not update root-owned service code. The socket
request format is unchanged by this fix; the existing process-settings protocol
still applies. Preserve configuration and use verified cleanup/removal followed
by installation of the reviewed revision. Do not hot-replace active service code.

`maven-schedule status` shows running and waiting requests, limited owner/project information, reasons, and elapsed time; it does not show arguments. Socket access is restricted to the configured group and root. An unknown or failed cleanup blocks ordinary admission. Do not remove a build cgroup or socket merely because its original PID is absent: PIDs are reused and descendants can remain.

For uncertain cleanup, an administrator should stop new submissions, inspect `systemctl status maven-scheduler.service`, its journal, and the service's cgroup subtree. Identify and account for all remaining processes and separately managed containers. Stop the service only when terminating its builds is acceptable; systemd's unit uses `KillMode=control-group`. Confirm the service cgroup is absent or its `cgroup.events` reports `populated 0` before removing a stale socket or restarting. If containment or ownership cannot be established, keep the service stopped and investigate. A restart discards queued requests; it does not replay commands. No permanent scheduler history is kept.

For removal, stop the service and verify its cgroup is empty. Disable the unit if enabled, remove only the files installed for this scheduler, and reload systemd. Preserve configuration as needed for audit. Do not remove a group, account, or unrelated file that another service uses.

When CPU checks are enabled, CPU idle is measured between successive `/proc/stat` samples, using the lower idle percentage of the host and the service's effective CPU set. Both CPU idle and PSI thresholds must be healthy. Missing, inconsistent, or changing CPU data resets the baseline and prevents admission.

## Planning with an assumed 8 GiB verification build

The user has proposed 8 GiB (8,589,934,592 bytes) as an assumed peak build demand and 2 GiB (2,147,483,648 bytes) reserved for other services on each machine. The resulting `min_available_bytes` is 10 GiB (10,737,418,240 bytes). This is an assumption, not a measured upper bound, and it must account for independently managed test containers. Do not set a production configuration from this assumption alone if 8 GiB excludes those containers. In the default fixed mode, `MemAvailable` refers to physical-memory availability, not RAM plus swap. Therefore, a machine with less than 10 GiB of physical RAM cannot admit an ordinary request at this threshold even with swap enabled. Overrides bypass this protection and can cause overlap or memory exhaustion.

`config.template.json` contains the proposed 10 GiB memory threshold and disables CPU checks. Its 30-second healthy interval and one-hour queue timeout are initial operational choices, not measured limits. If the minimum memory threshold exceeds the host's possible `MemAvailable`, ordinary requests will time out rather than starting.

## Dynamic-memory VPS

For a new installation on a VPS whose provider expands guest memory under pressure, the installer can persist an explicitly assumed capacity from the environment:

```bash
sudo env MAVEN_SCHEDULER_MEMORY_MODE=dynamic \
  MAVEN_SCHEDULER_MEMORY_CAPACITY_GIB=16 \
  python3 packaging/install_scheduler.py
```

This opt-in writes a new `/etc/maven-scheduler/config.json` using the existing template's 10 GiB threshold, with `memory_mode` set to `dynamic` and `dynamic_memory_capacity_bytes` set to 16 GiB. The environment is used only during installation; systemd reads the persisted root-owned configuration. The installer refuses to overwrite an existing configuration or installation. It does not create the participant group or start or enable the service. Omit both variables for the original installer behavior.

In dynamic mode, estimated headroom is `configured capacity - (Linux MemTotal - Linux MemAvailable)`, floored at zero. Linux's observed total and available memory are still required to estimate current usage; the environment supplies the maximum capacity. The estimate is capped by visible ancestor `memory.max` and `memory.high` headroom. Missing, malformed, or inconsistent measurements fail closed. Status identifies the dynamic mode and declared capacity, and startup logs a warning.

**This estimate counts memory the provider has not yet supplied.** It cannot verify expansion speed, provider capacity, or burst guarantees, and it may admit a build when Linux currently has too little RAM, potentially causing an OOM kill of the build or unrelated services. Verify the provider's behavior under controlled conditions before using dynamic mode; the mode is not a memory reservation or hard cap. If a cgroup limit remains below the threshold, the request continues waiting even if the configured provider capacity is higher. Independently managed test containers may consume memory outside the build cgroup.
