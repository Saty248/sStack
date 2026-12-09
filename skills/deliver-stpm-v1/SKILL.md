---
name: deliver-stpm-v1
description: "Take a WicketRun STPM issue or description from scoped plan through implementation, verification, PR publication, and PR watch, with a user-selected model and reasoning effort at each stage."
---

# deliverStpmV1

Run a complete coding task in the WicketRun STPM monorepo. The project checkout
owns its architecture, package commands, review requirements, and release
policy. This skill owns the sequence, stage selections, durable task plan, and
handoff.

## Start

1. Locate the requested WicketRun checkout. Read its root and relevant nested
   `AGENTS.md` files, `.ai/specs/AGENTS.md`, and its architecture guide when the
   change touches market data, settlement, or shared interfaces. Read the
   applicable project skills before acting. Follow [the project profile](references/project-profile.md).
2. Inspect branch and working tree state. Preserve existing work and identify
   the task's issue or description, requested endpoint, and any existing plan.
3. At the start of each model-running stage—Scope, Audit, Architect when used,
   Develop, Test, Verify, Sync, and Watch PR—ask the user to choose that
   stage's model and reasoning effort from options the current host supports.
   Record both beside the stage's evidence in the canonical plan. Approval and
   host operations are gates, not model-running stages. Apply the selection
   through the host. If the host cannot switch the active model or effort, tell
   the user what selection is needed and wait for them to make it; never claim a
   selection that was not applied. A model or effort named earlier counts only
   for the stages the user explicitly mapped it to.
4. Choose the plan location from project policy. For substantial work, write
   the required `.ai/specs/` plan. For other work, use the local checkpoint
   plan location provided by
   `../deliver/scripts/checkpoint.py --project <checkout> --task <slug> path`.
   Keep exactly one canonical task plan and initialize the deliver checkpoint
   against it in `awaiting_approval`.

## Stages

Run these work stages in order, asking for that stage's model and reasoning
effort before starting it. Use the named sStack skill for its stage and record
the actual result in the canonical plan.

1. **Scope** — use `scope` to turn the request into an objective, requirements,
   assumptions, boundaries, risks, acceptance criteria, and ordered plan.
2. **Audit** — use `audit` to inspect the affected paths, callers, tests,
   configuration, and dependency flow. Incorporate evidence and unknowns into
   the plan.
3. **Architect** — use `architect` when the change affects interfaces,
   boundaries, state, migrations, or rollout. Record decisions and alternatives
   that matter. For a small change, record why this stage is unnecessary.
4. **Plan approval** — present the current plan, acceptance criteria, risks,
   and validation. Wait for approval before editing code. Planning-only requests
   stop here. Material changes after approval require an amended plan and new
   approval; record the actual user message as the approval reference. No model
   choice is needed for this user decision.
5. **Develop** — use `develop` to implement only the approved scope. Keep the
   project plan current as implementation reveals decisions or changes.
6. **Test** — use `test` to add or update behavior-focused coverage and run the
   affected package checks selected from the repository's documented commands.
   Record exact commands and outcomes.
7. **Verify** — read and follow the repository's `verify` skill and review
   policy. Complete required independent reviews and repair actionable findings
   through Develop, Test, and Verify again. Do not publish with a failed,
   missing, or stale required gate.
8. **Sync** — reconcile the canonical plan, any required `.ai/specs/` spec, the
   docs that own changed behavior, and the PR summary with the final code and
   verification evidence. Then sync the task branch with the repository's
   development target (`dev`), resolve conflicts without discarding either
   branch's intent, and inspect the resulting diff. Any sync repair that changes
   code or docs invalidates affected evidence; rerun the corresponding Test and
   Verify stages with fresh stage selections.
9. **Publish** — create and push the PR against `dev` using the available host
   integration after the gates pass. Link it to the current T3 thread
   immediately. Use the project profile and current host tools; do not invent a
   wrapper or bypass repository rules.
10. **Watch PR** — ask for a model and reasoning effort when starting PR
   monitoring. Follow [deliver's T3 PR lifecycle](../deliver/references/t3.md):
   refresh live state on each wake and route failures, conflicts, and actionable
   comments through fresh Sync, Test, and Verify stages before another push.
   Keep watching through green checks and reviews. Record completion only after
   freshly observing merge or closure. Do not merge, deploy, or change draft
   state unless separately requested.

## Plan and documentation sync

The canonical plan is the task's source of truth. Update it as scope, design,
implementation, tests, risks, or decisions change. Keep project specs, behavior
docs, verification notes, and the PR description consistent with the approved
scope and actual diff. Before publication and after each repair, check that:

- the plan's acceptance criteria match observable behavior;
- docs that describe changed behavior match the implementation;
- verification records name the exact checks run and any gaps;
- the PR title and body describe the final diff and known limitations.

Use project documentation guidance and existing conventions. Do not create a
second plan to mirror the canonical one. If a material design or scope change
affects approval, stop for plan approval before continuing.

## Checkpoint and completion

Use the checkpoint helper in `../deliver/scripts/checkpoint.py` for approval,
implementation, validation, documentation, review, publishing, watching, and
terminal PR outcome. Its checkpoint is progress evidence, not independent proof
of user approval or GitHub state. Keep detailed stage selections and evidence in
the canonical plan. On resume, re-read the project rules, plan, working tree,
checkpoint, and live PR state before continuing; old verification is stale when
its code or docs changed.

Finish only when the requested endpoint is reached. For a PR task, this means a
freshly observed merged or closed outcome, with the T3 watch stopped and the
checkpoint completed. If the task is blocked by missing access, an unavailable
required capability, or a user decision, record the exact blocker and preserve
the resumable plan and checkpoint.
