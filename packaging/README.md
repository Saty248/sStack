# Experimental Maven scheduler packaging

**Pre-release:** Cross-user and cgroup integration tests pass and a focused security review was performed. The full verification workload has not completed a benchmark on the target hosts. The installer does not configure, enable, or start the service.

The service requires Linux systemd, cgroup v2 with delegation, Python 3, and an administrator-verified host cgroup view. The `--confirm-host-view` flag in the unit is an administrator assertion that PID 1 and the visible cgroup hierarchy are the actual host's; matching namespaces and a root cgroup mount do not prove this inside a container. When optional CPU checks are enabled, finite CPU quotas prevent admission. Test the exact service and kernel before rollout.

For a future deployment, a root-owned `/opt/maven-scheduler` would hold `maven_scheduler/` and `daemon_entry.py`; `/usr/local/bin/maven-schedule` would hold the client entry point. All code and parent directories must be root-owned and not writable by participating users. `/etc/maven-scheduler/config.json` must be a root-owned regular file, not group/world writable, with explicit `min_available_bytes`, `cpu_checks`, `healthy_seconds`, and `max_wait_seconds` settings. The supplied template disables CPU checks, as requested. If enabled, `min_cpu_idle_percent` and `max_cpu_pressure_percent` are also required; pressure uses PSI `some avg10`. The Unix socket is restricted to group `maven-build`; create that group and grant membership only to participants before starting the service. Members can see one another's project paths and limited status.

The proposed systemd unit uses `Delegate=yes` and `KillMode=control-group` so that systemd owns the service subtree and kills it during shutdown. The daemon refuses startup if old build cgroups are live or it cannot verify them. A crash can leave a socket pathname; verify the service is stopped and its old cgroup is empty before an administrator removes a stale socket. Never remove live cgroups or infer safety from a PID alone. On boot queued commands are not replayed.

The intended explicit client commands are `maven-schedule status`, `maven-schedule run -- mvn verify`, and `maven-schedule run -- ./mvnw verify`. `--override` before `--` bypasses queue and health checks and can overlap an ordinary build. Direct `mvn`, `./mvnw`, other paths, and tools that invoke Maven internally bypass this service unless explicitly integrated. No application repository needs modification.

Each run captures the client's nice value and umask. The contained launcher
applies them after dropping to the authenticated user's identity, so an outer
`nice -n 19 maven-schedule run -- mvn verify` also lowers the actual build's
priority and a private umask remains private. The daemon's own settings are not
changed. Linux `/proc/self/status` must expose the client's Umask field. Invalid
settings are rejected; if the user's OS permissions cannot apply a requested
priority, the build fails rather than inheriting a different priority silently.
The service does not grant priority-boost privileges.

Update the installed client and daemon together. Run requests now require nice
and umask fields; mixed versions are rejected instead of inventing defaults.
Installed service code is copied into `/opt/maven-scheduler`, so pulling this
repository does not update a running host service. Follow the controlled
stop/cleanup/reinstall procedure with administrator authorization.

For rollback, stop the unit and verify its full cgroup is empty before removing scheduler-owned package and unit files; do not remove a group or files shared with other services. Restarting or removing the service while builds run terminates those builds. Preserve the configuration until it is no longer needed for review.

For a staging-only rehearsal, run `python3 packaging/install_scheduler.py --destdir /tmp/scheduler-stage` with an empty destination. Host installation would require administrator access and `python3 packaging/install_scheduler.py`; review the bundle and target paths first. The installer refuses existing scheduler files and does not create the participant group or configuration. It must be run from a trusted root-owned checkout on the host.

After installation and validation, users can opt in for the current Bash or Zsh session with `source /opt/maven-scheduler/shell-integration.sh`. Its `mvn` function schedules calls written as `mvn ...`; its `mvnw` function schedules `./mvnw ...` in the current directory. Sourcing replaces functions of those names in the current shell. Direct `./mvnw` calls, absolute Maven paths, command bypasses such as `command mvn`, and Maven started by other programs are not intercepted. Remove the functions with `unset -f mvn mvnw`; omit the source line from shell startup to disable future opt-in. Agents must explicitly source it or invoke `maven-schedule` themselves.

See [OPERATIONS.md](OPERATIONS.md) for setup, recovery, removal, and the opt-in environment variables for dynamic-memory VPS installations. Dynamic mode estimates future capacity and does not guarantee that RAM is currently available.

When CPU checks are enabled, CPU idle is measured between successive `/proc/stat` samples, using the lower idle percentage of the host and the service's effective CPU set. Both CPU idle and PSI thresholds must be healthy. Missing, inconsistent, or changing CPU data resets the baseline and prevents admission.
