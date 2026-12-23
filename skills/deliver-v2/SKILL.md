---
name: deliver-v2
description: "Run new Columbus features, fixes, refactors and performance tasks through full poteto-mode with confirmed models, automatic incident evidence and project approval/review/PR gates. Resume V1 deliver checkpoints with deliver."
---

# DeliverV2

Configure the run, let full poteto-mode drive engineering, then enforce the
Columbus completion/publication gate. The same main agent owns all phases, one
canonical project plan and one V2 checkpoint. Poteto-mode is an execution policy,
not another manager or a background service. Keep the workflow package outside
Columbus. Resolve this skill's real path before reading sibling resources.

## Request intent and continuation

An explanation or code-trace question is read-only unless the user requests a
change. Answer that question without inventing an implementation task. For a
change request, PR delivery is the default and includes the whole loop below; honor an explicit local-only or no-PR request.
Use `init --intent plan-only` only when planning alone was requested.

After the user confirms scope and models, continue through implementation,
author cleanup, behavior proof, selected checks, fresh project reviews, repairs
and the requested endpoint. A passing focused test is an intermediate result.
Do not end with "verification/review remains outstanding" when those phases can
run. Do not wait for another "finish" or a repeated slash command. Use `next`
after each phase and `handoff` before an ordinary final response. A rejected
handoff means perform its next action. Genuine human decisions and evidenced
blockers remain valid stops; do not weaken gates to avoid them.

Keep an existing V2 task on V2 when the user says "continue" or "finish". An
explicit request to switch coordinators is a new instruction, not an automatic
state migration. The checkpoint is a recorder/gate, not a host end-turn hook.

## Bootstrap the run

1. Identify the actual checkout, branch, existing changes and requested endpoint.
   Read applicable `AGENTS.md`, `.ai/workflow/SKILL.md` and the project sources in
   [routing](references/routing.md). Columbus policy applies throughout the task.
   Preserve user work. Missing mandatory project procedures are blockers.
2. **Before any child starts, resolve its models from the user’s explicit choices and available capabilities.**
   Follow [models](references/models.md). Confirm actual available providers,
   models, effort, panels and concurrency. Honor choices already supplied for
   this run. The user’s persistent model preferences count as choices; ask only for roles not specified or when a choice is unavailable. No silent substitution or
   effort adjustment outside the confirmed map.
3. Select plan-only, local, requested PR delivery, or resume. PR is the default
   endpoint. For a new PR, use the repository's current default branch unless
   the user specifies another base. Refresh origin's default-branch reference,
   pass that branch explicitly to the project PR wrapper, and bind the checkpoint
   to the same base. Preserve an existing PR's target unless retargeting is
   requested. Create/reuse the canonical Columbus draft plan; initialize/read the
   V2 checkpoint. Record the actual model-answer reference. Use the
   [checkpoint reference](references/evidence.md) for commands. The plan must
   include the complete delivery bar, not just editing and one focused test.
4. Run `bootstrap --playbook <name>` after model confirmation with enough tool
   output capacity to read it in full. This prints the adapter, complete upstream
   mode, selected playbook and confirmed task context. Consume that output in
   the agent context. `cat > file`, `> /dev/null` and a hash/profile alone do not
   load instructions. If output truncates, read the missing ranges before work.
   Refresh after scope/model/base changes with `--incremental` only when the
   full instructions remain in this same model context. Use full bootstrap for a
   fresh or compacted context or changed policy. Do not repeat it in unchanged
   context. `profile` is
   optional derived context, not an activation or completion receipt.
5. On resume, refresh live project/PR state and run `resume`; reuse the saved
   model map unless the user changes it or a choice is unavailable. A V1 checkpoint is not a V2 checkpoint. Existing
   V2 receipts from the old execution policy need renewed evidence; do not rewrite
   their history. Keep a single PR-watch owner.

Read [incident intake](references/incidents.md) for supplied Jam/Sentry targets
and relevant Coolify/DB evidence. Route the packaged readers automatically for
the authorized task. Correlate sources and retain access gaps. Credentials stay
with the parent; workers receive only needed redacted evidence.

## Execute full poteto-mode

Read [the execution adapter](references/poteto-execution.md) first to establish
the explicit overrides, then read the full upstream
[poteto-mode](../deliver/vendor/pstack/skills/poteto-mode/SKILL.md). Apply that
mode under the adapter for investigation, design, implementation and repairs.
Poteto-mode chooses its playbook and supporting skills; do not run a parallel
V2 leaf-skill dispatcher or invoke a second full autopilot.

The mandatory bootstrap displays these sources together; do not replace it
with silent file reads. Follow the selected playbook's delegation requirement,
including a code-writing owner when required. Do not silently implement in the
parent instead. Register `work-start` before the implementation, no-comments
cleanup and verifier agents, then record their unchanged reports with `work`.
Use the confirmed role/model and actual host execution reference. Read
[execution receipts](references/evidence.md#execution-workers-and-continuation).

Use its goal-first style, applicable principles, prototype/design triggers,
Swarm/Arena/Interrogate methods, author quality checks and actual behavior proof.
Read selected upstream procedures and role prompts rather than copying their
algorithms into V2. Translate their tools/models through the confirmed profile
and [host rules](references/models.md#host-execution).

The mode must produce the Columbus plan and obtain its actual approval before
code. Existing approval of this scope counts. Plan-only stops after the plan;
approval alone does not expand that endpoint. Preserve module/protected-edit
requirements, including exact-diff approval when applicable. Material changes
return to approval; in-scope changes require a dated plan amendment before code.

For a configured Columbus remote profile, follow the
[remote Maven procedure](../deliver/references/remote-maven.md). Checkpoint `run`
routes direct Maven checks to the VPS and records remote result manifests.
The global startup bridge also covers explicit `./mvnw` calls inside hooks and
workers. Source formatting stays local. Keep the originating T3 turn active on
one retained command session until the observer returns a terminal result. Do not
register a T3 Connect callback or start duplicate observers for build completion.
When Columbus frontend checks need missing Vaadin-generated routes, run the
project's documented package prerequisite through the remote bridge with
`SSTACK_MAVEN_RESTORE_VAADIN=1`. The successful result must restore its generated
frontend artifact to this unchanged checkout before the local hook runs. A
missing artifact or conflict is a failure; do not fabricate files or bypass hooks.

Without a registered remote profile, local Maven work uses the host
`maven-schedule`. Checkpoint `run` wraps direct `mvn`/`./mvnw`. For a real scheduler
wrapper, use `--scheduler-wrapper` only for the default timeout exemption;
explicit `--timeout` still applies. A missing/failed scheduler is a blocker, not
permission to bypass it or use emergency override. Project `verify` owns checks.

Use resumable command sessions with an initial yield of 1–10 seconds and one
short wait per tool call, at most 10 seconds. Return control to the main agent
between waits; do not await an entire queue/build inside one tool script. While
queued, give a brief update every 30–60 seconds and answer user steering before
waiting again. Keep the command monitored rather than detaching it. Checkpoint
`run` emits safe progress on stderr and keeps raw logs private; `status` stays
readable during execution. Read [command monitoring](references/evidence.md#live-progress-and-responsive-waits).

Record actual commands/proofs, task-type completion evidence and owning docs.
Apply the adapter's declared host hooks for Cursor-only commands. Do not claim
an unavailable `/deslop`, control tool, role type or model was used. An absent
required behavior-proof facility blocks that proof. The mode's engineering
handoff means ready for the project gate, not permission to publish.

## Columbus review and repair gate

Classify the final current scope using the checkout's review policy. Select local
checks by task and risk, run the author checks and obtain the independent review
packet. For the current Columbus policy, the actual wrapper push runs selected
non-Maven hook checks; do not rehearse the hook or make a verification push.
Record its actual output after the push, and keep applicable CI checks outstanding
until observed. Local Maven is risk-selected; do not run it merely to open a PR.
At the audited policy, S1+ requires a fresh adversarial reviewer with a separate
Ponytail/debt/scaling report; S2+ adds a separate fresh security reviewer. Read
the live policy for current tiers, exemptions, floors and exact report format.

Canonical reviewers run outside the poteto execution-worker profile. Start them
fresh without author history and pass only the briefing permitted by Columbus.
Register a new `review-start` kickoff before each launch, use the confirmed
review model, record the actual host execution reference and preserve reports
unchanged. Author checks, Arena judges, Comment Sicko and optional Interrogate
do not satisfy these independent roles. Keep valid policy/security findings even
when they have no executable reproduction. E2E impact is not an executed E2E test.

Launch all required reviewers on the same unchanged artifact where possible.
Collect and record every available report before recording findings or editing:
the first recorded blocking finding advances the review round. If one reviewer
is unavailable or cannot finish, record that limitation and handle actionable
findings without waiting indefinitely; never treat a missing report as a pass.
Fix the collected blocking findings together when in scope, then obtain the
fresh reviews required by current Columbus policy.

For actionable findings, record ID/severity/source and amend the canonical plan
before repair. Re-enter poteto-mode under the same adapter to fix the cause in
scope. Record dispositions, rerun affected proof/checks and obtain new required
Columbus reviewers for the final artifact. Changed code/policy invalidates old
receipts. Only the applicable authority can accept a blocking residual risk.

Apply attack-the-premise after repeated failures. After three unsuccessful
repairs of the same cause without new actionable evidence, record the blocker
and request direction. Never weaken checks or manufacture a clean packet.

## Finish at the requested endpoint

Run checkpoint `next`, satisfy its remaining items, then `gate` and the personal
finish assessment on current evidence. For local work, record `local-complete`,
run `handoff` and hand back results. No PR or watch. For a genuine blocker, use
`block --reason <specific-blocker> --evidence-ref <actual-tool-or-decision-ref>`
and report the uncompleted items. Merely not having run them is not a blocker.

For PR delivery, complete Columbus `create-pr`'s final classification,
fresh reviews, E2E impact and checked packet. Its wrapper and template own
publication, not upstream worker PR defaults or Shipping. Immediately link every
created/pushed PR to T3, then `track-pr`. Follow
[PR operations](references/pr-operations.md).

PR delivery includes T3 event maintenance by default unless the user explicitly
opts out. The parent owns the watch: after publication and actionable work,
call `watch_pull_request` and end the turn while waiting. Read actual PR state
first on every wake. Handle Cursor automation findings as described in PR
operations; a cancelled check alone is not a failure or cause for a code fix.
Actionable findings and conflicts return through poteto repair and the same
Columbus gate before another validated push. After a repair push, link the PR
as the next call; the existing T3 watch persists across pushes and wakes. Follow
the host watch instructions before waiting. Ready requires fresh current-head
evidence and stays monitored. No competing Poteto watcher,
polling loop or delegated watch. Do not request, trigger or wait for Kody. Do not
change repository automation to enforce that preference.

Only a fresh merge/closure observation completes PR maintenance. Stop the watch
then, or on explicit stop/handoff. Merge, draft-state changes, deployment,
incident comments and administrative actions retain their own authorization.
