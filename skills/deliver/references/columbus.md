# Columbus project profile

Use this profile for `SkyTradeLinks/drones_columbus`, resolving paths from the
actual task checkout. Do not assume a home-directory path or a particular branch
is current. This global package does not install files into Columbus.

Read the checkout's `AGENTS.md` chain and `.ai/workflow/SKILL.md` first, then the
applicable project skills. The repository's current instructions, not a copy in
this profile or an old task plan, own the exact commands, thresholds, and gates.

If external user configuration registers this repository for remote Maven,
apply the [remote execution procedure](remote-maven.md). It changes execution
location without changing Columbus files, check selection, or publication gates.

| Concern | Project source |
| --- | --- |
| Task sequencing and applicable rules | `.ai/workflow/SKILL.md`, `AGENTS.md` |
| Plan format, approval, amendments | `.agents/skills/plan/SKILL.md` |
| Investigation and canonical agent roles | `docs/ai-harness.md`, `.agents/repository-investigator.md` |
| Test selection and precommit checks | `.agents/skills/verify/SKILL.md` |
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
