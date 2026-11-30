# Development cleanup

Standalone host maintenance for Linux, Docker, Git, GitHub CLI and T3. Nothing is
installed in an application repository. Python uses only its standard library.
The T3 daily task invokes the utility; the user service only records Docker use.

## Install

Requires Linux, Python 3.10+, Docker access, Git, authenticated GitHub CLI,
a systemd user manager, and a connected T3 environment for scheduled worktree
cleanup. Node.js is optional, for the orchestration tests only.

```bash
git clone https://github.com/Saty248/sStack.git ~/src/sStack
python3 ~/src/sStack/dev-cleanup/install.py --start-tracker
```

The installer creates host-bound settings with deletion disabled. Existing
settings are preserved. The main sStack installer does not install this utility.

- Source: `~/.local/share/dev-cleanup/`
- Config: `~/.config/dev-cleanup/config.json`
- State and reports: `~/.local/state/dev-cleanup/`
- Tracker: `dev-cleanup-tracker.service` (user service)
- Cleanup: scheduled separately in T3, initially paused for dry-run review

To update an existing installation, pull this repository and rerun this installer.
Restart the tracker to load changed code; restarting resets its observation window.

## Rules

Only containers labeled `org.testcontainers=true`, `dev-cleanup.eligible=true`, or
in an explicitly configured development Compose project are opted in. An empty
Compose project list matches no projects. Persistent restart policies and running,
paused, restarting, never-started, protected, and unknown containers are preserved.
Stopped containers require more than 24 hours since `FinishedAt`; creation age
is not used. Their removal does not immediately remove volumes or images.

Volumes must have Docker's anonymous-volume label, verified test provenance,
no reference from any container, and more than 24 hours of observed detachment.
The live volume-event stream must also show a complete 24-hour observation window
without recent mount/unmount activity. Provenance comes from observed opted-in
container mounts or the exact-name `approved_anonymous_test_volumes` list. An
anonymous name alone does not prove its data is disposable. Named volumes are
always preserved, even when unused. No `prune`, forced removal, global cleanup,
network removal, cache removal, or volume-directory deletion is performed.

Images require no container reference, no configured protection, and more than
15 days of recorded container-use inactivity. A live Docker event subscription
records even short-lived container use; reference snapshots add a conservative
last-use update while a container still exists. A tracker restart, disconnect,
sleep, clock discontinuity, unknown image association or stale heartbeat makes
the observation window incomplete. The window then starts over. The install day
does not provide 15 days of historical evidence. Image creation dates are unused.
Build caches, Maven dependencies and other package caches are preserved.

Worktrees must be immediate children of a configured worktree directory, clean,
unlocked, associated only with settled inactive T3 threads, and free of local user
processes referencing the directory or Docker containers with overlapping bind
mounts. Primary checkouts and protected branches are
preserved. GitHub must confirm a PR merged more than 24 hours ago with both the
same branch and exactly the local HEAD. This also handles squash merges without
requiring branch ancestry. Local commits after that PR are preserved. Git removal
is non-forced, and branches and T3 threads are retained.

Ignored local data is also preserved. Recognized ignored build directories may
be removed with their eligible worktree: `target`, `node_modules`, `.turbo`,
`.vite`, `__pycache__`, `.pytest_cache`. Other ignored files, including local
settings, defer removal. A worktree is not eligible just because a PR was merged.

T3 metadata must be complete, from this environment and less than two minutes old.
Failed GitHub, Docker, process or T3 checks skip the affected resources. Checks
cannot form an atomic transaction across T3, Git and Docker: activity can start
between checks. Immediate rechecks, settled-thread requirements and non-forced
deletion reduce this race; unknown associations always defer deletion.

## Run and test

```bash
python3 ~/.local/share/dev-cleanup/dev_cleanup.py
```

This is a Docker dry-run. Without a fresh T3 snapshot, all worktrees are skipped.
To include worktrees, have the T3 agent execute `daily_task.js` as functions.exec
JavaScript. It collects thread metadata only, rechecks the inventory, saves a
snapshot and invokes the Python entry point. Do not run that file with Node or a
shell. Node is optional and used only by the orchestration test below.

```bash
cd ~/.local/share/dev-cleanup
python3 -m unittest -v test_cleanup
node test_daily_task.mjs
systemctl --user status dev-cleanup-tracker.service
```

The Python tests use fake Docker and temporary Git fixtures. They never remove
existing containers, volumes, images or worktrees. Secrets are not stored: Docker
environment variables and chat contents are not logged. GitHub access uses
existing `gh` credentials and HTTPS verification.

## Review and activation

Read the generated `~/.local/state/dev-cleanup/latest-report.json`.
The first report is informational; it never authorizes deletion by itself.
After the user explicitly approves that report, set `apply_enabled` to the JSON
boolean `true` and enable the existing T3 daily task. The T3 orchestration then
passes `--apply`; direct CLI deletion likewise requires both the config switch
and `--apply`. Do not enable either gate before that review. Recheck current state
on every run rather than executing the old report as a deletion list.

`dev-cleanup.keep=true` protects an individual labeled resource. Exact-name/ID
lists in config add protection. Do not add a persistent Compose project to the
development allowlist. Review unknown anonymous volume IDs individually before
adding them to `approved_anonymous_test_volumes`; this never bypasses detachment,
reference, named-volume, activity-history or protection checks.

## Configure each machine

Install this folder on each machine using the command above. Do not copy config,
state or reports between machines.

The installer copies source to the home directory, creates a new host/daemon-bound
config with deletion disabled, installs the user service, and starts only tracking.
Existing configuration is preserved. A local Docker Unix socket and an existing
systemd user manager are required. For a different socket, use `--docker-socket`.
Verify user lingering is enabled if tracking must continue after logout.

Set `t3_environment_id` from T3's environment tools. Add each repository with its
absolute primary `root`, absolute `worktree_root`, and `github_repo` as owner/name.
Ask the T3 agent on that machine to configure and run the utility:

> Configure the standalone utility at ~/.local/share/dev-cleanup for this server.
> Fill its T3 environment ID and repository/worktree paths in its config. Preserve
> the existing safety rules. Execute daily_task.js as functions.exec JavaScript to
> collect metadata and generate a dry-run. Create a paused daily T3 scheduled task
> that executes that runner. Keep deletion disabled until I review the report.

A daily task can use an interval of 86400000 milliseconds. The T3 runner is
host-orchestration code for the Codex functions.exec environment; it is not a
standalone Node executable. It loads T3 metadata without retaining chat content,
then runs Python from the home directory. Follow any returned command session
until completion and summarize the JSON report. It never changes configuration.

Review that machine's first dry-run before enabling deletion. The config never
targets another machine through a Docker context, SSH, or a linked T3 environment.

## Stop or roll back

Pause the T3 daily task and set `apply_enabled=false`. Stop recording with:

```bash
systemctl --user disable --now dev-cleanup-tracker.service
```

No Docker containers are owned or left running by this utility. Keep state and
reports for inspection. Removing the utility cannot restore deleted data. Restarting
the tracker safely begins a new inactivity observation window.
