# Host-local Maven scheduler: design investigation

## Current deployment (2026-11-29)

The user chose an assumed 8 GiB verification demand, a 2 GiB reserve, and memory-only admission. The current host has the scheduler installed and enabled with `min_available_bytes` 10 GiB, `cpu_checks` false, a 30-second healthy interval, and a one-hour queue timeout. These memory values are assumptions rather than a completed verification benchmark; the scheduler does not enforce a hard memory cap or check CPU. A real socket test confirmed that a request waited below the memory threshold and was removed on cancellation without launching Maven. The service is running as root and the `maven-build` group exists; no other accounts have been added. The two other hosts have not been installed or validated. Their earlier reported RAM sizes imply that the 5.7 GiB Ubuntu host cannot meet the 10 GiB physical-memory admission threshold. The rest of this document records earlier investigation and may describe superseded implementation status.

## Decision summary

Do not deploy a scheduler until the target hosts' operating systems, service manager, cgroup delegation, and participating accounts are known. A process group and a shared file lock alone cannot establish that every descendant has exited: a descendant can create another session, and an owner can be killed while its children survive. The issue requires fail-closed behavior in those cases. A privileged setup with a service-managed per-build cgroup is a candidate, but its availability and cross-user authorization must be verified on each host.

## Existing behavior

This repository installs agent workflow skills using user-level symlinks. It has no host service, Maven integration, or existing shared-state infrastructure. The installer deliberately preserves existing installations; host setup should be separate and must not change that behavior.

## Proposed architecture and contracts

A host-local coordinator owns the queue and launches each ordinary build in a dedicated, tracked cgroup. Clients submit a request containing the project working directory and an argument vector over a group-restricted Unix socket; arguments are used only to execute the command, never written to status or persistent state. The coordinator authenticates the connecting account with OS-provided peer credentials. It reports only owner, project, a fixed executable label, elapsed time, queue position, and reason. An override is separately tracked and visibly marked; it skips admission and can overlap ordinary work.

The coordinator must retain an ordinary admission until the cgroup is demonstrably empty. If it cannot verify emptiness, it must stop admissions and require administrator investigation. On restart it must reconcile existing build cgroups before accepting ordinary work and discard old queued requests. It must not infer ownership from a PID alone. Whether the coordinator can safely launch a command as the connecting user while preserving necessary environment and supplementary groups is an implementation prerequisite, not an assumed property.

Queue ordering is assigned atomically by the coordinator at receipt, before resource checks. Cancellation removes a waiting request. A disconnected running client triggers termination, but admission remains held until the cgroup is empty. Timeouts apply to queue and resource waiting. Signal handling must forward termination to the build cgroup and wait for verified cleanup.

## Resource checks

Require explicit local configuration for available memory, CPU pressure, healthy duration, and maximum wait. The implementation must identify all applicable host and ancestor cgroup limits, including CPU quotas and memory limits, and fail closed on missing or unsupported measurements. Define sampling and threshold units precisely in implementation and test both host and constrained cases. Healthy samples must remain continuous for the configured interval. Resource health is an admission check, not a guarantee for the duration of a build.

## Security and operations

The socket and state directory must restrict access to the configured participant group; setup must validate ownership and permissions. Do not store arguments, environment values, or command output. Group membership permits participants to see the limited status of other participants. Project paths may themselves contain sensitive information and this exposure must be documented. Direct Maven invocations bypass coordination; shell integration is opt-in and cannot intercept every invocation.

## Verification and rollout

Test FIFO under concurrent clients, cancellation, timeout, missing measurements, cgroup limits, restart reconciliation, PID reuse, escaped process groups, termination, override visibility, argument redaction, and access restrictions. Run existing tests as well. Measure representative build peaks and service reserves independently on each server before configuration. Validate one server before rolling out to others. Removal must stop new submissions, wait for tracked cgroups to empty, and remove only scheduler-owned files and service configuration.

## Open decisions

Target host access and OS/service-manager details are not available in this checkout. Confirm cgroup version and delegation, coordinator privilege model, user credential transition, resource metrics, and installation locations before implementation. A Python-only client-side lock is insufficient to satisfy the stated cleanup guarantees across users.

## Earlier implementation status (historical)

`maven_scheduler/resources.py` is an isolated prototype for configuration validation and sampling visible Linux cgroup v2 ancestors. It is not connected to a scheduler and must not be used for admission yet. In particular, CPU PSI alone has not been validated as sufficient for CPU quota throttling, and the code does not establish whether cgroup namespaces or mounts conceal applicable ancestors. Both conditions need a fail-closed solution before integration. The repository does not yet contain the coordinator, client, host installer, signal handling, or rollout tooling.

`maven_scheduler/queue.py` provides in-memory FIFO admission bookkeeping and deliberately has no process-launching interface. It is not a coordinator: it has no socket, persistence/recovery, client authentication, or process containment. Finite CPU quotas currently cause the resource sampler to fail closed because quota throttling has not been implemented. No deployment should use these components yet.

## Initial host observations

User-provided snapshots identify a second Ubuntu 26.04.1 host with systemd and cgroup v2, 4 visible CPUs and 5.7 GiB RAM. Its systemd state was degraded, CPU PSI some avg10 was 44.63%, and 2.1 GiB swap was in use at the time; Maven was not on the reported PATH. A third host runs Ubuntu 24.04.4 with systemd and cgroup v2, 22 visible CPUs, 30 GiB RAM, and Maven 3.8.7. The current host runs Ubuntu 26.04.1, systemd and cgroup v2 with Maven 3.9.12. These are snapshots, not build peak measurements or validated thresholds. Investigate failed units and sustained pressure on the second host before rollout. SSH connectivity and representative workload measurements are still unverified.

`maven_scheduler/containment.py` adds preliminary cgroup lifecycle and fail-closed recovery operations. Its tests simulate the cgroup filesystem; real delegated-cgroup behavior, launcher synchronization, privilege separation, and integration are not yet validated. It is not deployment-ready.

`maven_scheduler/launcher.py` and its isolated helper now gate execution until a caller-provided cgroup attachment succeeds, then resolve the account locally and drop credentials before executing. This is a preliminary internal interface: it accepts arbitrary commands and environment, so it must only be invoked by a coordinator that authenticates the peer and enforces the intended policy. It is not integrated, hardened, or validated against a real cgroup. Signal forwarding, descendant cleanup, timeout handling, and production installation remain outstanding.

`maven_scheduler/protocol.py` supplies bounded JSON frames and Linux peer-credential lookup, with socket-pair tests. It does not create or secure a listening socket, authenticate group membership, or implement the coordinator. The overall system cannot yet run a scheduled build.

`maven_scheduler/coordinator.py` now links queue admission, the gated launcher, and cgroup-empty checks. It reconciles before accepting requests and blocks admission on uncertain launch or cleanup. It is an internal core only: there is still no authenticated socket service, client, signal forwarding, override integration, installation, or real-cgroup end-to-end validation. It must not be deployed.

The coordinator can forward a signal to the launched process and retains admission while its cgroup remains populated. This does not yet forward termination to every descendant; that requirement remains open and prevents deployment.

The coordinator core now starts and reports explicit overrides separately from ordinary builds. There is no user-facing warning or command yet, and this behavior has only simulated coverage.

## Local cgroup probe

On the current Ubuntu 26.04.1 host, a transient systemd service with `Delegate=yes` successfully created a build cgroup, attached and ran `/bin/sleep`, observed `populated 1` during execution and `populated 0` after exit, and removed the cgroup. A second transient service launched a shell that started a detached-session child and exited; the cgroup remained populated after the parent exited, and `cgroup.kill` cleared it before removal. These were root-run containment probes, not cross-user scheduler tests, Maven calibration, or deployment validation.

Graceful termination now signals a snapshot of cgroup members via pidfds, checking each member against the build subtree first. A root-run delegated-cgroup probe on the current host confirmed SIGTERM reached a detached-session child after its parent exited. New children can race a scan; the coordinator still holds admission until the subtree is empty and a service must repeat scans or escalate. Namespace/mount verification and cross-user validation remain prerequisites for using this code.

## Local compile measurement

A 2026-11-28 measurement on the current Ubuntu 26.04.1 host compiled an isolated `git archive HEAD` of `/root/drones_columbus`, using `nice -n 10 mvn -B -DskipTests compile`. It completed successfully in 36.9 seconds. The enclosing transient systemd service reported `memory.peak` of 2,479,144,960 bytes and `cpu.stat` usage of 102,963,403 microseconds. These figures include the small measurement process, use a warm local dependency cache, and cover compilation only, not tests or verification. They are not production thresholds and do not establish the capacity reserved for other services. An earlier attempt could not read `memory.peak` from the build subgroup because the memory controller was not enabled there; the successful measurement used the parent service cgroup instead. The archived source and build outputs were removed with the temporary directory.

The memory admission sample now uses the smaller remaining headroom implied by each visible ancestor's `memory.high` and `memory.max`, in addition to host `MemAvailable`. This is deliberately conservative because cgroup usage can include reclaimable memory. A missing `memory.high` measurement fails closed.

The project includes Testcontainers tests. Containers launched by a separate Docker daemon are outside the Maven process cgroup, so a cgroup peak for Maven alone does not measure their resource demand or prove their cleanup. Calibration for test and verification workloads must measure host-wide effects and container activity as well. The scheduler tracks Maven descendants; it cannot claim ownership of independently managed containers.

## Local test and verify attempts

On 2026-11-28, `./mvnw test -B` and `./mvnw verify -B` were attempted sequentially at nice level 10 in an isolated archive of `drones_columbus` commit `97d4462d0fd8b7ad7d5069252582f42d834fac06`. Each transient systemd service reached its 15-minute runtime limit before completion; neither is a passing result or complete calibration. Systemd recorded service-cgroup peaks of approximately 4.8 GiB for test and 3.9 GiB for verify. Those values exclude Docker-managed containers. Spot checks showed host available memory falling to about 4.2 GiB during the test run, but the complete minimum and CPU pressure series were lost when the timed-out sampler was terminated. The verify run reused the same isolated archive and caches after the interrupted test run.

A Testcontainers database associated with a session observed during the first run was stopped and removed after its service timed out. Additional Testcontainers-labelled containers were present afterward; ownership could not be established confidently from the available evidence, so they were left untouched. Review their ownership before any cleanup. The existing application checkout was not modified. Longer bounded runs, full host/container sampling, and an explicit reserve for other services are still needed before thresholds can be set.

## Interrupted default verification benchmark

On 2026-11-29, an uncapped `./mvnw verify -B` run was started on the current host using an isolated archive of commit `97d4462d0fd8b7ad7d5069252582f42d834fac06` and default Maven settings. At approximately 15 minutes the host experienced a global out-of-memory event; the kernel reported killing a Java process in another agent's cgroup. The benchmark was stopped to limit further impact. Systemd recorded 15 minutes 56.597 seconds elapsed and approximately 5.1 GiB service-cgroup peak. This is a partial, interrupted result, not a successful verification time; Docker-managed containers are outside the service-cgroup peak. Host memory subsequently recovered. Several Testcontainers-labelled containers appeared during the run, but ownership could not be established conclusively amid concurrent activity; they were not removed. Investigate and identify them before cleanup. The original project checkout was not modified.
