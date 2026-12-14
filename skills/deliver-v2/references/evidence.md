# V2 checkpoint reference

Run `scripts/checkpoint.py --help` from the resolved V2 skill directory. It uses
Python 3.10+, Git and the existing Deliver private-file utilities. The installer
checks these sibling dependencies. It does not modify V1 checkpoint state.

State is outside the project at
`$XDG_STATE_HOME/agent-workflows-v2/<checkout-hash>/<task>/`, defaulting to
`~/.local/state/agent-workflows-v2`. Directory permissions are 0700; state,
approved-plan snapshots, command logs and report copies are 0600. Keep catalog,
selection, observation and source report files in a private task-owned location
outside the project as well. Never include credentials in commands or artifacts.

In the examples, `CP` means the complete command prefix:

```text
python3 <resolved-v2-skill>/scripts/checkpoint.py --project <checkout> --task <lowercase-task-slug>
```

`CP` is explanatory notation, not a shell executable or an installed alias.

## Initialize, confirm and approve

Create/reuse the actual canonical Columbus plan. It can be a draft during
investigation; approve only its completed scope. For a new PR, refresh the
remote's default branch with `git remote set-head origin -a` after fetching;
omitting `--base` resolves the local `origin/HEAD` to its branch at initialization.
Pass `--base` for a user-requested target or an existing PR's target. If the
remote default cannot be resolved, the helper fails rather than guessing. Use
the same actual base for the project wrapper and current policy classification.

```text
CP init --plan <plan-file> --tier S1 \
  --policy-ref <classification-evidence-reference> --thread-ref <current-thread-link> \
  --endpoint local --check verify --proof behavior
CP models --catalog <observed-catalog.json> --selection <confirmed-selection.json> \
  --user-ref <actual-model-selection-message-reference>
CP bootstrap --playbook feature
CP agent-ready --role investigator --provider <provider> --model <model>
CP approve --user-ref <actual-plan-approval-message-reference>
CP next
CP agent-ready --role implementer --provider <provider> --model <model>
```

`--endpoint pr` declares PR delivery and is the default. Use `--endpoint local` for an explicit local-only request. The helper
does not grant external permissions. Use the endpoint the user requested. For a
later separate PR task, reuse the existing project plan and initialize a distinct
PR checkpoint after authorization, then satisfy its current gates.

The user selects model/effort; `models` validates availability against the
observed catalog and capacity. `agent-ready` confirms eligibility without
spawning anything. Investigator and Arena design roles can run before plan
approval. All coding, verifier and review roles require approval.

Use `--intent plan-only` on init when only a plan was requested. Approval of that
plan does not permit implementation through this task. Start an explicitly
authorized delivery task to implement it. Explanation-only requests do not need
a delivery checkpoint or permission to change code.

## Load the execution instructions

`CP bootstrap --playbook <name>` requires confirmed models, verifies the bundle,
and prints the full execution adapter, upstream mode and selected playbook, then
the confirmed context and continuation rule. Read its stdout in the agent context
with sufficient output capacity, for example 12,000 tokens. If truncated, read
the missing ranges before proceeding. Do not redirect instruction reads into a
file or `/dev/null` and claim that they were loaded. A saved file does not load
itself into a model's context.

Bootstrap records the policy, playbook, approved-scope revision, base and model
selection it covers. It is required before agent eligibility, command execution,
work/review receipts and completion. In the same model context, after scope, base
or model changes, use `CP bootstrap --playbook <name> --incremental` only if the
full instructions are still available. It prints updated task context and, when
changed, the complete new playbook. It rejects an absent prior bootstrap or a
changed policy digest. A fresh or compacted context must run full bootstrap;
the checkpoint cannot verify what the model remembers. Do not repeat bootstrap
in an unchanged context.

## Execution workers and continuation

Follow the upstream playbook's delegation requirement. Register each actual
implementation owner, scoped no-comments cleanup agent and independent behavior
verifier before launch. These are execution runs, separate from canonical
Columbus adversarial/security review:

```text
CP work-start --kind implementation --run-id <unique-kickoff> \
  --provider <confirmed-provider> --model <confirmed-implementer-model>
CP work --kind implementation --run-id <same-kickoff> --report <unchanged-worker-report> \
  --verdict pass --source-ref <actual-host-execution-ref>
CP next
```

Repeat with kind `author-cleanup` using the implementer model and `verification`
using the verifier model. A kickoff can complete once; a changed assignment uses
a new kickoff. The cleanup agent reads the bundled no-comments skill and role.
The verifier drives the approved behavior facility and reports actual evidence.
It cannot edit the artifact during its run. Do not create synthetic reports or
use the parent thread as a claimed child execution in real delivery.

The implementation receipt records the execution context, allowing later
scoped cleanup edits. Cleanup and verifier receipts bind to final file content;
subsequent changes invalidate them. Report files remain hash-checked. A changed
scope/base/model/policy invalidates the execution context. Final checks and
canonical reviews still bind to the actual final artifact and finding round.
Accepted cleanup fixes and verification-driven code changes require renewed
affected evidence before the independent gate.

`CP next` returns the next action and a checklist derived from persisted receipts.
After scope/model approval, perform those actions without another finish prompt.
It includes work receipts, command checks/proofs, required independent reports,
findings and the requested endpoint. It does not launch tools or agents itself.

Before an ordinary final response, run `CP handoff`. A nonzero result with
`may_end_turn: false` means continue with its action. Passing checks alone do
not permit handoff. A local delivery must first pass `gate` and `local-complete`.
For requested PR maintenance, attach the actual T3 watch, then use
`CP handoff --watch-ref <actual-watch-call-ref>` while waiting. Keep following
host rules for watches, delegates and user interruptions.

For a pending implementation/cleanup/verifier or canonical-review delegate,
`CP handoff --agent-wait-ref <actual-running-child-ref> --run-id <registered-kickoff>`
permits a wait only while that current kickoff still lacks its required report.
A completed/stale kickoff cannot justify waiting. Follow a running T3 delegate's
returned `next`; host waiting instructions take precedence over this recorder.

A genuine blocker uses `CP block --reason <specific-reason> --evidence-ref
<actual-failed-tool-or-required-decision-ref>`. Handoff then reports the saved
blocker. Outstanding runnable checks/reviews are next actions, not a blocker.
Human model/plan decisions, planning-only endpoints and terminal completion are
also valid handoffs. These records cannot authenticate model comprehension,
child identity or arbitrary tool use; there is no host end-turn interception.

## Derive the full-mode runtime profile

`CP profile` is read-only and requires current model confirmation. It verifies
all files against the pinned pstack manifest, then emits absolute engine/worker/
adapter paths, the upstream pin, model/effort routes, concurrency, task/base/plan/
endpoint, scope-approval status, required evidence keys and project hook pointers.
There is no separate manager process or profile database.

It is optional derived context, not activation evidence. `execution_loaded`
reports whether the recorded bootstrap is current; the `engine` label alone
does not establish that a mode ran. Refresh it when needed after approval or
model/scope/policy changes. A profile with
`approval_current: false` never authorizes coding. If a file copy is useful,
write it in the private task directory outside the checkout with mode 0600. Pass
only relevant context to workers. A profile contains no credentials.

The helper verifies package integrity and the recorded selection; it does not
read/interpret Columbus policy or establish that the displayed project paths
are the current canonical procedures. The parent resolves and reads those from
the actual checkout. The [execution adapter](poteto-execution.md) describes the
full-mode handoff and the separate fresh-review briefing.

## Required evidence

`--check` and `--proof` repeat. The defaults are `verify` and `behavior`; these
are evidence key names, not Maven commands. Choose check keys from the actual
risk-selected local commands. Use `--no-checks` when no separate local check is
required; this does not remove the behavior proof, author checks, push hook or CI
requirements. Record the selection and its rationale in the plan. A proof command may run an
existing UI/API/CLI scenario, a behavior test or a relevant documentation check.
It is not automatically a browser E2E test. Avoid rerunning an identical expensive
command merely to fill a second key; choose a distinct task-behavior proof.

To refresh the project classification/check set:

```text
CP requirements --tier S2 --policy-ref <new-classification-reference> \
  --check module-tests --check selected-project-checks --proof original-scenario
```

Changed requirements invalidate prior receipts. An unchanged set does not.
Always pass the full set, not only newly added checks. The helper consumes the
repository's classification; it does not independently calculate caller tiers
or approve a downgrade. Preserve all repository-required checks.

## Run commands and retain actual results

```text
CP run --key check:module-tests --cwd <module-relative-to-checkout> --timeout 1200 -- <actual-command> <arguments>
CP run --key proof:original-scenario -- <actual-scenario-command> <arguments>
```

For a registered external remote Maven profile, direct Maven checks execute
through sStack's remote client instead of a scheduler on the T3 machine. The
actual Maven scheduler runs on the VPS. See the
[remote procedure](../../deliver/references/remote-maven.md). The client records
job manifests in a private companion artifact; command receipts retain and hash
that artifact. Final gates reject a changed artifact or a failed remote outcome.
The global bridge routes hidden Maven calls in unchanged hooks and wrappers.
Use `--scheduler-wrapper` for an actual long-running verification/publication
wrapper so its queue allowance and progress remain visible. This flag does not
prove that the wrapper selected any Maven checks.

Without that remote profile, the following host-local behavior applies.
There is no shell interpolation. To use a project script, pass its executable
and arguments. Direct `mvn` and `./mvnw` commands are executed as
`maven-schedule run -- <command> <arguments>`; the actual wrapped argv is
recorded. The host must have an accessible, configured scheduler; a missing
scheduler fails the receipt without falling back to Maven. Absolute paths to
`mvn` and `mvnw` are rejected; use `mvn` or `./mvnw` as supported by the host
scheduler. For project scripts that invoke Maven, arrange for the script to invoke `maven-schedule` around
Maven; the checkpoint helper cannot detect Maven hidden inside a script or shell.
For example, if a project wrapper accepts a command after `--`, use
`CP run --key check:verify --scheduler-wrapper -- ./wrapper -- maven-schedule run -- ./mvnw verify -B`.
Use the actual project wrapper and preserve its required behavior. Direct calls
outside the scheduler can overlap and are not protected. Never automatically
use the emergency override.

Explicit `--timeout` is 1–3600 seconds and includes queue time. Without it,
checkpoint runs default to 600 seconds. Direct Maven commands, direct
`maven-schedule run` commands (including their `--socket` and `--heartbeat-timeout` options), and wrappers
explicitly marked with `--scheduler-wrapper` have no default checkpoint timeout.
Merely including scheduler-like words in arguments does not change the timeout.
The wrapper flag does not schedule a command; the caller must ensure the wrapper
actually invokes the scheduler. An explicit timeout always takes precedence.
The scheduler's own configured queue timeout still applies. Inspect waiting requests with
`maven-schedule status`. The helper records argv,
exit code, `timeout_seconds` (`null` for no checkpoint timeout), timeout outcome,
output-file hash and artifact binding. It returns failure
for nonzero/timeout/missing executable or a source change during the command.
Only actual command execution can create a check/proof receipt. Ordinary check
failures remain in history; the latest outcome for a requirement wins.

Command output stays private and can still contain sensitive runtime output.
Inspect/redact only relevant excerpts before sharing. Do not put API tokens,
passwords or credential-bearing URLs in argv. This helper is not a process sandbox.

### Live progress and responsive waits

`run` prints a flushed progress line on stderr immediately and about every five
seconds. Stdout remains the final checkpoint JSON. Raw command output remains in
the private 0600 log. Live lines contain elapsed time and, with the updated
scheduler client, bounded queued/running state, wait reason, request ID and queue
time remaining. They never copy raw log text or command arguments.

The checkpoint passes a unique private `MAVEN_SCHEDULER_PROGRESS_FILE` to its
scheduled command. The client atomically publishes a small status record there
and removes this variable from the environment sent to the build. The parent
validates allowed fields before displaying them. Older clients or wrappers that
discard the variable still get generic command-alive updates; they cannot supply
detailed queue telemetry. Update the host client for the heartbeat timeout too.

Run commands through a host-managed resumable session. Use an initial yield of
1–10 seconds and at most one wait of 10 seconds per tool call. Return control to
the main agent between waits, answer user steering and report current queue
status every 30–60 seconds. Do not put the entire wait loop inside one tool call
or detach it with shell backgrounding. T3 controls message delivery; short waits
give the agent opportunities to respond without claiming instant interruption.
This is command monitoring, separate from the PR event watch.

`CP status` reads the last atomic checkpoint without waiting for the command's
exclusive lock. `active_command` shows elapsed time, private log path and the
latest scheduler telemetry while executing. Its `stale` flag marks a parent
heartbeat older than 30 seconds. Status is advisory, not proof of completion.
Competing state-changing operations fail promptly with a busy message. V1's
default locking behavior is unchanged.

A pending failed receipt is persisted before execution. An interrupted recheck
cannot reuse an older pass. Only a completed successful run on the unchanged
artifact can replace it with passing evidence. Rerun the check after reconciling
an interruption; do not edit a pending receipt into a pass.

The client defaults to a 30-second service-response timeout, including status
and initial submission. Override with the global option before `run`, for example
`maven-schedule --heartbeat-timeout 45 run -- mvn verify`. Regular service
updates keep a healthy queue/build alive for longer than that interval. A missed
response closes the connection and fails the check. The daemon normally observes
disconnect and cancels/terminates its request; a stalled daemon cannot promise
immediate cleanup. Inspect service status and containment before retrying.
There is no automatic retry, emergency override or new build runtime limit.

## Fresh review reports

Choose a unique kickoff ID before launch, record it, then start a fresh host
reviewer on that exact artifact. The ID labels the kickoff; record the actual
host run/link on the resulting report receipt.

```text
CP review-start --role adversarial --run-id <unique-kickoff-id> \
  --provider <confirmed-provider> --model <confirmed-model>
CP review --kind adversarial --run-id <same-kickoff-id> --report <unchanged-report> \
  --verdict pass --source-ref <actual-host-run-reference>
CP review --kind complexity --run-id <same-kickoff-id> --report <unchanged-complexity-report> \
  --verdict pass --source-ref <actual-host-run-reference>
```

At S2/S3, register a separate `security` kickoff and record `--kind security`.
Complexity must come from the current adversarial run. A reused kickoff ID is
rejected. A report for an artifact changed since kickoff is rejected. Optional
Interrogate uses role/kind `interrogate` and its selected panel models.

Launch all required independent reviewers against the same unchanged artifact
where possible. Collect their complete reports before recording blocking
findings: a blocking finding advances the checkpoint review round, so recording
it early would make other in-flight reports stale. If a reviewer cannot finish,
record the limitation and proceed with actionable findings; the missing review
remains required. Combine compatible repairs, then run all fresh reviewers that
current project policy requires on the repaired artifact.

Copy the canonical reports unchanged into the Columbus packet. Use
`--verdict blocking` for a blocking report. The helper records the coordinator's
verdict; it does not parse every project report format or authenticate agent
identity. The project packet validator and actual fresh launches remain required.

## Findings, amendments and repairs

```text
CP finding --id retry-1 --severity blocking --summary <finding-summary> \
  --source-ref <review-or-tool-reference>
```

Add the dated amendment to the canonical plan before changing code. Then:

```text
CP amend --within-scope --reason <in-scope-repair-reason>
CP bootstrap --playbook bug-fix --incremental
CP resolve --id retry-1 --disposition fixed --evidence-ref <fix-reference>
```

Amend without `--within-scope` for a material scope/design change. This revokes
approval until the user approves the revised plan. Scope judgement remains the
parent's responsibility. Exact-diff approval requirements are separate.

Resolve after the correction, before the final checks/review round. A blocking
finding starts a new review round; recording a disposition does not invalidate
checks or reviews recorded after that finding. Code, scope, model, policy and
requirement changes still invalidate their bound evidence. Allowed dispositions are `fixed`, `mitigated`, `accepted` and
`not-reproduced`. Acceptance also needs `--authority-ref` for the policy-authorized
decision. Missing reproduction alone does not justify dismissing a valid finding.

Run the applicable checks/proofs again and start new required reviewers. The
helper retains previous rounds. Use a new finding ID for a recurrence.

Before rerunning, record the actual changed paths and classify their impact as
documentation, formatting, tests, internal logic, authentication, schema, or
architecture, including mixed categories. Identify affected checks and relevant
trust or migration boundaries using repository evidence. This assessment guides
test selection and reviewer briefing; it does not override the checkpoint's
content-bound invalidation or waive any required Columbus review. Selective reuse
after a blocking fix requires a separate change to Columbus policy and its gates.

## What changes invalidate evidence

The binding includes:

- Current comparison-base commit.
- Tracked and nonignored untracked file bytes, paths, executable mode and symlinks.
- A staged version that differs from the worktree and HEAD.
- Approved plan scope, amendment revision, requirement round and model map. Blocking findings separately advance the review round.
- Execution-policy digest: V2 entrypoint/references and runtime helpers, upstream mode/worker and
  the complete bundle manifest. An upstream pin or adapter change invalidates
  earlier proof/review receipts even when application code is unchanged.

Upgrading an older V2 checkpoint to this execution policy preserves its history
but makes old receipts stale. Resume, reconcile the model map and plan, and
rerun required checks/reviews. Do not relabel or migrate old passes into new ones.
Relocating an otherwise identical package does not itself change the digest.

Ordinary staging/committing identical reviewed content keeps the content binding.
Remote PR readiness additionally binds to the current checked-out commit. A base
move invalidates prior local evidence. Generated ignored build output is outside
the file set; include nonignored task inputs and review relevant ignored artifacts
separately if they affect behavior. Submodules and conflicted indexes are rejected.

The following H2 plan sections are execution-only: Review packet, Fresh-context
review, Security review, Complexity and technical debt, Verification Results and
Lessons. Checkbox completion is also execution metadata. Updates there do not
invalidate scope. Put requirements/design/amendments in their canonical scope
sections; the helper cannot identify a hidden scope change written into a report.

## Local completion and PR observations

```text
CP gate
CP local-complete
CP handoff
```

The gate requires all declared passing commands, applicable reviews, unchanged
evidence files and no open blocking findings. `local-complete` ends local delivery. Its status remains inspectable; use a new checkpoint for unrelated work.

If the user later requests a PR, use `CP promote-pr --user-ref <actual-request-reference>` to reopen the same checkpoint; revalidate current evidence and record missing PR requirements.

For PR work, record E2E impact separately from executed tests, complete
the local gate, publish through Columbus's checked wrapper, immediately link the
PR in T3, then track it:

```text
CP impact --report <e2e-impact-report> --source-ref <actual-impact-tool-reference>
CP gate
CP track-pr --url https://github.com/owner/repo/pull/123
```

The parent obtains a fresh live GitHub observation and writes this shape:

```json
{
  "url": "https://github.com/owner/repo/pull/123",
  "head": "<full-current-head-sha>",
  "base": "<full-current-base-sha>",
  "state": "OPEN",
  "mergeable": true,
  "reviews_satisfied": true,
  "unresolved_threads": 0,
  "required_checks": [{"name": "<actual-check>", "status": "completed", "conclusion": "success"}],
  "observed_at": "<UTC-ISO-8601-time>",
  "source_ref": "<actual-GitHub-read-reference>"
}
```

Include every expected check from live policy. Missing/unknown expected checks
remain pending. For an intentionally skipped check, include nonempty
`skip_policy_ref` and `skip_scope_ref` on that check, citing the current policy
and the current-head scope decision that permits the skip. Preserve its actual
`skipped` conclusion. The helper accepts only completed successes or skips with
both references; neutral, cancelled, failed and pending checks remain blocked.
The helper cannot discover branch protection, authenticate the observation or
verify the references, scope decision, or completeness of the check list. The
parent must establish these from live evidence. Readiness also requires satisfied
reviews, zero unresolved threads, a mergeable open PR, matching current head/base
and a clean checkout.

```text
CP ready --observation <fresh-observation.json>
CP complete --observation <fresh-merged-or-closed-observation.json>
```

Observations expire after five minutes. Ready is repairable and monitored, not
terminal. Merged/closed observations require the tracked URL, full observed head,
timestamp and source reference but can complete a blocked/stale local checkout.
The helper does not merge or attach/detach watches.

## Block, resume and inspect

```text
CP block --reason <missing-prerequisite-or-decision> --evidence-ref <actual-evidence-ref>
CP resume
CP status
CP path
```

Resume retains the existing model selection and unchanged evidence. Reload bootstrap in a fresh context or when its inputs change. Refresh actual external state
and source requirements before continuing. Stop the old watch before an explicit
handoff; a receiving thread records its ownership and attaches its own watch.

These records improve freshness and traceability. Approval, model catalogs,
reviewer provenance, report verdicts and remote observations still rely on honest
host execution. Neither a checkpoint nor a report proves that arbitrary code is safe.

Before expensive checks, verify required tools, the checkout, module/POM, effective command and backend. Finish optional cleanup first and run cheap relevant compilation before integration checks. Cancel a confirmed mistaken job using its own backend. Record backend and job/request identity; recover a remote job with `sstack-maven status`, `wait`, or `resubmit` as appropriate, never local scheduler status or a fresh submission. Reuse an unchanged successful hook run only when its actual result proves the declared check.
