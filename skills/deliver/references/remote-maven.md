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

Run `sstack-maven doctor` before checks. At the start of each T3 delivery chat,
automatically check its callback binding before the first remote Maven submission.
When T3 Connect and webhook-run permission are available, create and bind a
callback if that chat has none, unless the user explicitly defers it. Reuse the
chat's enabled binding for later commands; do not ask the user to name another
skill or repeat setup that is already complete.

Use the host's supported webhook task registration with `bindToCurrentThread=true`,
`freshSession=false`, and an enabled webhook trigger. Include `{{body}}` in its
prompt as untrusted event data, and use replay deduplication such as `{{body}}`.
The handler must fetch the authoritative result, validate the saved request and
current task/source, ignore handled or stale events, and avoid duplicate observers
or publication commands. Record the native task ID with private run evidence.
Never reuse an unrelated chat's webhook. A delegated worker may use the originating
coordinator's registered `SSTACK_MAVEN_CALLBACK` association when explicitly passed
in its approved task instructions.

Keep the bearer URL in a private file and bind it with `sstack-maven bind --thread
<originating-thread-id> --url-file <private-file>`. The VPS must already approve
that HTTPS hostname; this deployment approves `relay.t3.codes`. A new hostname
requires administrator setup rather than a broader allowlist. If T3 returns no
URL or access is unavailable, report automatic continuation pending while retaining
accepted remote work. Honor an explicit deferral and never claim an untested
callback round trip passed.

DeliverV2 routes direct Maven `run` commands to the remote client automatically
for a registered repository. It records remote result manifests and safe progress.
For a real project wrapper that hides Maven, use `--scheduler-wrapper` to preserve
the long queue allowance and monitor progress independently of tailed build logs.
Do not use the flag to claim a wrapper performed a check it did not select.

An accepted job survives a detached observer. Save its job ID and request recovery
directory. Reconnect with `sstack-maven wait <job>`. Retry an uncertain submission
with `resubmit <directory>` using the same request, not a fresh build. Stop a job
only through explicit cancellation. Do not interpret queue time as a frozen VPS.

On completion, fetch the actual result and match its snapshot, command, toolchain,
and current task. A passing old snapshot cannot approve new code. A returned source
patch requires review, deliberate application, and a fresh check. A timeout,
interruption, failed cleanup, or missing report is not a pass.

Before acting on a T3 event, check whether its result was already handled and
whether its local observer or PR wrapper is still active. Do not create a second
push or PR operation. A local-only task stays local-only. Retain the ordinary T3
PR watch after requested publication; the build callback does not replace it.
