# Columbus project profile

Use this profile for `SkyTradeLinks/drones_columbus`, resolving paths from the
actual task checkout. Do not assume a home-directory path or a particular branch
is current. This global package does not install files into Columbus.

Read the checkout's `AGENTS.md` chain and `.ai/workflow/SKILL.md` first, then the
applicable project skills. The repository's current instructions own the exact
commands, thresholds, and gates, with the user's standing verification override
below. Other repositories keep their own verification procedures.

| Concern | Project source |
| --- | --- |
| Task sequencing and applicable rules | `.ai/workflow/SKILL.md`, `AGENTS.md` |
| Plan format, approval, amendments | `.agents/skills/plan/SKILL.md` |
| Investigation and canonical agent roles | `docs/ai-harness.md`, `.agents/repository-investigator.md` |
| Local verification | The personal override below; actual `.husky/pre-push` checks |
| Independent correctness, security, E2E impact, complexity/debt/scaling | `.ai/specs/engineering-review-policy.md`, `.agents/skills/adversarial-review/SKILL.md`, `.agents/skills/security-review/SKILL.md`, `.agents/skills/e2e-impact-review/SKILL.md` |
| PR packet and publishing | `.agents/skills/create-pr/SKILL.md` and its documented wrapper |
| Changed contracts and guidance | `.agents/skills/sync/SKILL.md` when applicable |

Use [pstack](pstack.md) to coordinate the investigators, implementation workers,
and reviewers those procedures call for. Preserve the canonical project prompts
and unchanged independent reports. Required reviews are not replaced by the
author's self-check, an arena judge, or an optional interrogate pass.

Keep one project plan and local delivery checkpoint. Load specialists from the
checkout as the change needs them; do not copy Columbus skill definitions,
review policies, hooks, or harness launchers into this personal repository.
If a documented path has moved, find its live equivalent. A missing mandatory
capability is a blocker to report, not a gate to mark passed.

For a local-only task, complete the applicable project checks/reviews and report
the local outcome without publishing. For requested PR work, use the project's
wrapper and [T3 lifecycle](t3.md). Personal reviewer preferences in deliver's
entrypoint do not authorize changing Columbus CI, review policy, or protection.

## Personal verification override

The user explicitly chose the existing pre-push hook as the local Maven
verification gate for Deliver and DeliverV2. This standing preference overrides
the manual verification instructions in Columbus `AGENTS.md`, workflow,
`create-pr`, and skills that route to `.agents/skills/verify/SKILL.md`.
Do not invoke that skill or run a separate blanket `mvn test`, `mvn verify`,
or compile sequence before committing or publishing. Apply the same override
to execution workers, author checks, finish and repair phases.

Preserve focused behavior proof, non-Maven checks, formatting, independent
reviews, E2E impact, the checked PR packet and automatic CI. A focused test
needed to prove the requested behavior is distinct from another blanket build.
Keep the existing hooks enabled and let them select their checks, including
standalone app tests on a new branch. Never edit Columbus to implement this
preference, bypass hooks, lower coverage gates or manufacture a passing result.

### Requested PR delivery

1. Finish edits and formatting, commit the final artifact, and complete all
   other required proofs, author checks, fresh reviews, E2E impact and PR body
   validation. Apply the override when `create-pr` asks for manual `verify`.
   Keep hook verification explicitly pending until it actually runs.
2. Invoke the checked `PR_BODY_FILE=... scripts/create-pr.sh` wrapper once for
   the intended head. Its actual `git push` runs pre-push; on a new PR the hook
   must succeed before the wrapper opens it. Do not run the hook manually or
   perform a separate verification push first.
3. Inspect the actual hook output and pushed head. Record the selected checks
   and their results; an up-to-date push alone does not prove tests ran. Reuse
   current evidence for an already verified unchanged head rather than pushing
   again to obtain a second copy. Never describe skipped checks as executed.
4. After publication, link the PR immediately and finish checkpoint recording
   and remote CI maintenance. Report only observed results in the final packet.

One successful hook run per unchanged pushed head is the target. Failures,
formatter changes, fixes or later commits can require another real push and
hook run. This preference does not cache tests or suppress CI.

### DeliverV2 receipts

For a PR endpoint, declare `--check pre-push` instead of the default manual
`--check verify`, retaining other applicable checks and distinct behavior proof.
Choose requirements before collecting receipts. If `next` lists `check:pre-push`
early, complete every other prerequisite and the checked packet before acting
on that item; it does not authorize an early push.

Capture the real wrapper through the existing command recorder:

```text
PR_BODY_FILE=<checked-body-file> CP run --key check:pre-push --timeout 3600 -- ./scripts/create-pr.sh <branch> <base>
```

`CP` is the full checkpoint command prefix defined in V2's evidence reference.
Only the pre-push receipt and final full checkpoint gate are deferred through
this wrapper call. All other required evidence and the PR body gate must pass
before it. Immediately link the resulting PR, then run `gate`, the finish
assessment and `track-pr`. A failed hook/wrapper or stale receipt prevents
completion/readiness; repair the cause without claiming the gate passed.

Recording a wrapper does not schedule Maven hidden in Git hooks. Preserve the
host's Maven scheduler requirements and verify the actual routing; a missing
required route is a blocker. `--scheduler-wrapper` does not establish routing.

For local-only work, do not push to satisfy a checkpoint. Declare actual scoped
local checks and behavior proof instead of `pre-push` or blanket `verify`, and
report that push validation has not run. A later requested PR needs its actual
hook evidence. Do not invent a receipt or open a PR for a local-only endpoint.
