# Remote Maven execution

When the user's external sStack remote Maven profile registers Columbus, run its
supported compile, test, verify, and focused test commands on that VPS. Keep
formatting that edits source local. The project `verify` skill still selects
checks. Keep hooks, coverage gates, independent reviews, and publication policy.

Read the owning [setup guide](../../../docs/remote-maven-setup.md) and
[operations guide](../../../docs/remote-maven-operations.md) when setup or recovery
is needed. Configuration lives outside Columbus. Do not edit its hooks or wrapper.

The user-level Maven startup bridge covers standard `mvn` and explicit `./mvnw`.
Do not set `MAVEN_SKIP_RC`, change `HOME`, use embedded Maven, or select another
launcher to bypass it. Missing remote access blocks the check; do not run it locally.
Unsupported combinations of formatting and build goals need separate invocations.

Run `sstack-maven doctor` before checks. Keep the originating T3 turn active on
the one retained command session until it returns. The client reconnects after
transport interruptions and retries an uncertain submission with the original
request ID. Do not set up T3 Connect or webhook callbacks for build completion.

DeliverV2 routes direct Maven `run` commands to the remote client automatically
for a registered repository. It records remote result manifests and safe progress.
For a real project wrapper that hides Maven, use `--scheduler-wrapper` to preserve
the long queue allowance and monitor progress independently of tailed build logs.
Do not use the flag to claim a wrapper performed a check it did not select.

An accepted job survives a detached observer. Save its job ID and request recovery
directory. After an actual observer interruption, reconnect with `sstack-maven
wait <job> --submission <directory>` to retain the original snapshot and restore
settings. Retry an uncertain submission with `resubmit <directory>` using the same
request, not a fresh build. Stop a job
only through explicit cancellation. Do not interpret queue time as a frozen VPS.

On completion, fetch the actual result and match its snapshot, command, toolchain,
and current task. A passing old snapshot cannot approve new code. A returned source
patch requires review, deliberate application, and a fresh check. A timeout,
interruption, failed cleanup, or missing report is not a pass.

Before starting another observer or PR wrapper, check whether one is already
active. A local-only task stays local-only. Retain the ordinary T3 PR watch after
requested publication; it is separate from the attached build observer.
