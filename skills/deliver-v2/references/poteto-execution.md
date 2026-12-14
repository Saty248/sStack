# Full poteto-mode under the Columbus/T3 profile

Read this adapter before the full upstream
[mode](../../deliver/vendor/pstack/skills/poteto-mode/SKILL.md). Apply that mode
in full except for these explicit overrides. Keep its vendor files unchanged.
V1 deliver retains its existing leaf-skill adapter.

## One owner and execution contract

The same main agent bootstraps V2, follows poteto-mode for engineering, then
conducts the Columbus gate. Do not delegate the whole mode to another manager.
The mode chooses the playbook and supporting methods; V2 supplies the task and
project context, records evidence and controls completion/publication.

Mandatory `bootstrap --playbook <name>` displays this adapter, the full mode and
the selected playbook. Read its entire visible output, with missing ranges read
if truncated. Redirected-to-file or discarded reads do not provide instructions
to a model. Follow the playbook's actual delegation requirements. Record the
implementation, author-cleanup and verification runs with `work-start`/`work`;
canonical reviewers continue to use separate `review-start`/`review` records.

Use `next` to follow the persisted checklist and `handoff` before an ordinary
final response. After scope/model approval, continue without another finish
request until the requested endpoint or a real decision/blocker. Outstanding
runnable verification/review is a next action. The helper does not intercept
arbitrary host tools or prevent a model from bypassing its instructions.

Checkpoint `profile` emits current plan/base/endpoint, confirmed model routes,
approval state, upstream pin and execution-policy identity. Generate it when a
file copy is needed. Bootstrap is required after confirmation and resume, and
after scope/model/policy changes. Keep a file copy private and outside the project. Share needed context
only, never credentials or author conversation history with fresh reviewers.

The engineering output is the current artifact, real check/behavior evidence,
owning docs, author-check results, finding dispositions and limitations. A mode
handoff means ready for the project gate; it grants no publication permission.

## Explicit overrides

| Upstream default or trigger | V2 binding |
| --- | --- |
| Model defaults, automatic effort changes and fallback chain | Confirmed per-run model/effort choices win. Missing choices block dependent work. No silent substitution or global setup-rule rewrite. |
| Cursor Task types, cloud settings and all-background defaults | Translate to the native/T3 mechanisms in the model reference. Keep the actual upstream role prompt and coordination procedure. |
| Reversible-work autonomy and worker stop conditions | Approved scope and Columbus plan/protected-edit approvals apply. Required policy/security/capability blockers count even without a failing runtime example. |
| Worker never asks a person | Workers report blockers to the parent. The parent asks required model/approval/scope questions and uses secure secret intake. |
| Worker bar defaults to own tests and no regression | The bar explicitly includes applicable Columbus checks, task behavior proof and the later independent project gate. Do not invent extra review rounds beyond that bar. |
| Worker PR-ready/draft/body defaults, Opening a PR and Shipping | Honor the requested endpoint. Columbus create-pr, its wrapper and template own publication. No worker publication, implicit merge, auto-merge, force-push or deployment. |
| Babysit/Shipping watchers and stack operations | The parent uses T3 PR events and the same repair gate. No upstream watch script or second lifecycle controller. Resolve clear authorized conflicts under project rules without force-push. |
| Only run-proven findings survive | Keep that criterion inside the selected executable-challenge method. Canonical Columbus policy/security/scaling findings retain their authority. |
| Direct Maven | A registered remote profile uses the [external bridge and remote client](../../deliver/references/remote-maven.md); its scheduler runs on the VPS. Otherwise, participating local calls use the configured host scheduler. Preserve required wrappers. Remote failure never permits local fallback. |
| Long queue/build waits | Use resumable command sessions, short initial yields and one wait of at most 10 seconds per tool call. Return control between waits, report queue status every 30–60 seconds and handle user steering. Do not detach the command or occupy the parent with one long blocking tool script. |
| Broad MCP/external-action autonomy | Readers stay within the requested investigation. Comments, issue changes, messages, deploys and administration need corresponding user authorization. |

Higher-priority host/user instructions apply. These are declared bindings, not
fallback chains. Other mode triggers apply, including goal-first writing,
applicable principles, prototypes, architecture, Swarm/Arena/Interrogate,
author quality checks and proof. Read each selected upstream procedure.

## Workers and models

Use [models](models.md) for the exact job-to-confirmed-role mapping. A Swarm
source reader uses investigator, an editor uses implementer, and a behavior
runner uses verifier. The generic upstream swarm-worker default must not erase
those user choices. Read the bundled role definition when translating a named
type to a supported host agent. The concrete definitions are
[poteto-agent](../../deliver/vendor/pstack/agents/poteto-agent.md) and
[comment-sicko](../../deliver/vendor/pstack/agents/comment-sicko.md).

Execution-worker kickoff:

```text
Read <absolute-upstream-poteto-mode-folder>/worker.md before anything else.
For this task, override worker blocking/completion/publication defaults with
<absolute-V2-adapter-path> and the confirmed profile at <private-profile-path>.
Read the full upstream poteto-mode instructions at <absolute-mode-SKILL.md>.
Goal: <the user's goal>
Role: <confirmed V2 role and model/effort>
Task and artifact: <bounded assignment, scope/base, files and expected output>
The completion bar includes applicable Columbus policy and the approved plan.
Return the artifact/evidence/blockers to the parent. Do not publish or own a watch.
```

Keep each worker's task-specific context bounded: investigators get symptoms,
evidence and entry points; implementers get approved requirements, contracts
and likely files; verifiers get observable behavior, test plan and environment.
Workers may inspect additional source and must independently verify assumptions.
Pass references and concise evidence rather than full transcripts or duplicated
repository dumps. Required role and repository instructions still apply.

The profile may initially report approval_current=false for read-only research.
Refresh it after actual approval before coding. Check agent-ready for the assigned
role. Do not pass a stale draft profile as implementation approval.

Canonical Columbus adversarial/security reviewers are outside this execution-
worker profile. Start them fresh with the project role and only the permitted
briefing. Do not inject worker.md, the mode persona or the author's narrative.
Copy their reports unchanged. A missing upstream role definition or mandatory
project reviewer is a blocker, not a reason to invent a replacement.

## Declared host hooks

These replace Cursor-specific entry points up front. They do not claim that
an external Cursor command ran or was reproduced identically.

| Mode trigger | Columbus/T3 binding |
| --- | --- |
| Before commit: cursor-team-kit /deslop | Columbus author code-review, project ponytail-review and actual formatting/lint/verification checks selected by policy. This profile does not invoke /deslop. |
| Before review: no-comments | Read the bundled skill and Comment Sicko role. Use the confirmed implementer model for scoped author-side edits. Preserve mandatory project/legal/safety material where project constraints conflict with deletion instructions. Integrate accepted fixes, then rerun affected evidence. This is not an independent Columbus review. |
| UI/CLI shipping: control-ui/control-cli | The confirmed verifier drives the actual project behavior facility named in the approved Test Plan. Use existing UI/API/CLI tests or authorized control tooling. Compilation alone is not behavior proof. Do not claim the Cursor control skills ran. |
| Required behavior facility missing | Record that proof as blocked. Create/repair verification only within approved scope using the relevant upstream method. No unrelated substitute check. |
| Long-work trail | Use show-me-your-work when warranted and link to the canonical plan/checkpoint; do not create competing progress owners. |

Comment cleanup stays inside the assigned scope. Structural fixes and constraint
encodings obey plan/module approval. The task's actual base overrides upstream
main defaults. Unavailable mandatory hooks/roles remain reported, not passed.

## Handoff and repair

Reconcile final tier/checks and current behavior proof before the independent
gate. It uses fresh Columbus adversarial/Ponytail/debt/scaling and required
security reports, plus E2E impact and the checked packet. Interrogate cannot
filter that packet; author checks cannot satisfy its independent roles.

Collect all available required reviewer reports on the unchanged artifact before
recording blocking findings or editing, unless waiting would block useful work.
Batch compatible fixes, amend the canonical plan and re-enter this same mode to repair.
Record dispositions without rerunning unchanged valid checks or reviews recorded after the finding. Changed code, models,
requirements or execution policy makes old receipts stale. After a blocking finding or changed artifact obtain new required
reviewers; an old agent is not a fresh pass. Material scope changes return to
approval. Missing proof and repeated unproductive repairs remain blockers.

After the gate, V2 records local completion or uses Columbus publication. PR
feedback repeats this loop. Human approvals and live repository rules still apply.
