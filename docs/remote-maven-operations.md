# Operate the remote Maven queue

Use the [setup guide](remote-maven-setup.md) for installation. These commands
operate on the configured VPS and preserve the original Columbus verification
and publication policy.

## Submit and observe

In a registered workspace, the existing Maven command waits for its remote job.
It prints the job ID and a submission recovery directory. Temporary transport
failures retry with backoff and retain the same request and job; the attached
process remains active. One observer per server/account/job is allowed on a host.
A detached invocation returns after acceptance:

```bash
sstack-maven submit -- verify -B
sstack-maven list
sstack-maven status <job-id>
sstack-maven logs <job-id>
sstack-maven wait <job-id> --submission /private/submission/recovery-directory
sstack-maven result <job-id>
```

Ctrl-C detaches the local observer. Accepted remote work continues. Cancellation
is explicit:

```bash
sstack-maven cancel <job-id>
```

After the process itself stops during an uncertain submission, retry its saved
request. This retains the same idempotency key:

```bash
sstack-maven resubmit /private/submission/recovery-directory
```

Do not submit a fresh request merely because the original response was lost.
Distinct required command invocations remain distinct jobs. This is not a cache
that skips verification or a real push hook.

The queue replaces only an older waiting revision of the same authenticated
task and check. A different module cwd or test command remains a separate check.
Manual invocations without a stable task identity remain separate jobs.

## Results and source patches

Results include the snapshot and command digests, toolchain profile digest,
cleanup outcome, artifact hashes, and available resource measurements. A
successful Maven process that modified source is `source_changes_required`.
It does not satisfy final verification.

New build outputs covered by the input snapshot's `.gitignore` rules are
excluded from source-change patches. Every captured input is still compared,
including a tracked baseline inside an ignored directory. Changing ignore rules
during the build cannot hide new source changes.

Resource measurements use the shared build slice. When jobs overlap, a job's
reported `build_peak_bytes` can include memory used by its sibling; treat it as
the slice peak observed during that job, not an isolated per-job measurement.
The worker keeps a reset `memory.peak` descriptor open for each attempt because
opening a new descriptor reads the slice's lifetime peak instead of the
attempt's peak, as described by the [kernel's memory controller documentation](https://docs.kernel.org/admin-guide/cgroup-v2.html#memory).

Download named artifacts through the authenticated client:

```bash
sstack-maven artifact <job-id> source.patch /private/path/to/source.patch
sstack-maven artifact <job-id> maven.log /private/path/to/maven.log
```

Review and apply accepted source changes deliberately, then run a fresh check.
Never copy the entire remote workspace over dirty local files. A result for an
older snapshot does not approve new edits. Report test counts and coverage only
from the reports that actually exist.

## Diagnose waiting and failures

Status reads remain independent of build execution. A queued job is different
from an unavailable SSH observer or an unresponsive control service. The normal
queue deadline is six hours. The normal active runtime limit is ninety minutes.
The limit begins when the scheduler reports actual execution, not at submission.

Inspect these units on the VPS:

```bash
systemctl status remote-maven.service maven-scheduler.service remote-maven-docker.service
journalctl -u remote-maven.service -u maven-scheduler.service --since '-30 minutes'
systemctl show sstack-builds.slice -p ControlGroup -p EffectiveMemoryMax
```

The private build Docker endpoint is:

```bash
docker --host unix:///run/sstack-build-docker/docker.sock ps
```

Do not substitute the ordinary host Docker endpoint in cleanup commands. Verify
actual container cgroups under the build slice; Docker inspection can leave the
configured default parent field blank even when the process is correctly placed.

The worker stops on a log larger than 64 MiB or critically low free storage.
Submission requires a default 10 GiB free-disk reserve. Execution keeps a default
4 GiB reserve. Archives are limited to 128 MiB compressed and 256 MiB expanded.
Source manifests and request headers have separate bounds. These limits produce
explicit infrastructure failures rather than an implicit local fallback.

## Recover after interruption

For an idle scheduler whose head reports `resources` despite ample host
`MemAvailable`, check whether retained build cache is exhausting cgroup headroom.
The optional [guarded cache maintenance](remote-maven-cache-maintenance.md)
recovers actual headroom without changing caps, bypassing admission or restarting
the in-memory scheduler. It skips running builds and genuine host-memory pressure.

Queued records survive service restart. The worker reconciles any old active
attempt with actual scheduler and dedicated Docker resources. It records that
attempt as interrupted after cleanup, then resumes eligible waiting work.
It does not rerun the interrupted attempt automatically.

If cleanup cannot be verified, the job becomes `cleanup_blocked` and admission
stays closed. Inspect owned processes and containers before restarting. A missing
parent PID does not prove its descendants exited. Preserve unrelated resources.

After recovery, retrieve the interrupted result and explicitly submit a new
attempt if the check is still required.

## Expire stored artifacts

Run maintenance from the root-owned installed package on the VPS. It is a dry-run
unless `--apply` is present:

```bash
cd /opt/sstack-remote-maven
python3 -m remote_maven.maintenance
python3 -m remote_maven.maintenance --apply
```

The default retention is fourteen days. Active jobs and undelivered callbacks
retain their artifacts. Queue metadata remains after artifact expiry. Snapshot
deletion shares a lock with acceptance so an incoming job cannot lose its source.
This installation does not add a daily timer automatically.

## Restore Vaadin frontend prerequisites

When a Columbus checkout needs generated user-app routes for local frontend
checks, run the project's documented package prerequisite using the remote
bridge with `SSTACK_MAVEN_RESTORE_VAADIN=1` in the invoking environment. A
successful job returns a hashed `vaadin-generated.tar.gz` containing its
generated frontend tree; the attached client verifies the result and source
snapshot before restoring ignored files. Missing artifacts and conflicting local
files fail the command. Preserve or reconcile conflicting files before retrying.
The restore does not apply source patches or replace tracked files. A detached
Use `wait <job> --submission <recovery-directory>` after interruption to restore
with the saved checkout snapshot and restore setting. Plain `wait` has no source
context and cannot restore the generated files.

## Upgrade a deployment

Pause acceptance on the VPS, then inspect and drain the queue. Status reads,
accepted jobs, and retries of accepted request IDs remain available:

```bash
cd /opt/sstack-remote-maven
python3 -m remote_maven.maintenance --pause
```

Account for all accepted work.
Do not overwrite running Python modules or remove the database to force setup.

When no jobs are queued or active, stop the control service, back up the installed
package and configuration, and copy the reviewed release into the root-owned
package directory. Preserve `/var/lib/sstack-remote-maven`. Revalidate changed
units before starting services. Verify scheduler containment and any interrupted
attempts before accepting new jobs.

Resume ordinary acceptance after verification:

```bash
python3 -m remote_maven.maintenance --resume
```

The installer refuses existing destinations. Upgrades currently use this explicit
drain, backup, and replacement procedure rather than an automatic upgrader.

## Run controlled live recovery tests

`tests/run_remote_maven_live.py` tests an idle deployment with a disposable Maven
fixture. It requires an explicit marker in that fixture and
`--allow-disruptive-tests`. It pauses ordinary admission, changes deadlines only
for its owned tests, interrupts an owned active job, verifies queue survival and
timeout cleanup, and checks a source-changing successful test. It restores the
server configuration and acceptance state in a finally block.

The administrator key is provided as a private file path. Its contents never
appear in command arguments or source. The helper retains a private configuration
backup on the server until restoration succeeds. If SSH fails during restoration,
recover `/etc/sstack/remote-maven.validation-backup.json` before resuming use.

## Roll back user routing

From the stable source checkout:

```bash
python3 packaging/remote-maven/install_client.py --uninstall
```

This removes the managed startup block and owned entry commands. It preserves
unrelated user startup content. Removing the bridge restores normal local Maven
behavior. Make that change deliberately; transport failures never do it for you.

Drain or explicitly stop remote work before removing server units. Verify actual
process and container cleanup. Preserve evidence and callback records required
for recovery. Remove only package-owned resources.

## T3 callbacks

Callbacks are optional until a valid host webhook has been configured. Pending
notification delivery is not a reason to run Maven again. A resumed agent reads
the authoritative result and checks the current source and task before acting.
Duplicate events and stale snapshots cannot start duplicate pushes or approve
new source. Callback deferral does not alter existing PR-watch behavior.
