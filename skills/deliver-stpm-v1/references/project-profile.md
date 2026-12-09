# WicketRun STPM project profile

Resolve every path from the task's actual checkout. Project instructions and
live repository state own the exact procedures.

## Load for every task

- Root `AGENTS.md` for package layout, branch rules, checks, and security notes.
- Relevant nested `AGENTS.md` files and package scripts.
- `.ai/specs/AGENTS.md` before substantial features, deployment changes, or
  migrations; it requires a short durable spec with scope, plan, verification,
  acceptance criteria, risks, and rollout where applicable.
- `docs/ARCHITECTURE.md` for market data, settlement, or shared interfaces.
- `.agents/security-reference.md` and applicable CodeGuard topics for
  security-sensitive work.
- `.agents/skills/verify/SKILL.md` before final verification and handoff.

## Project boundaries

- Develop against `dev`; releases merge `dev` into `prod`. Never target `prod`
  for feature work.
- Discover commands from root guidance and affected package scripts. The five
  packages have different test/build procedures; select checks by actual change
  surface. For contract bindings or GraphQL types, follow the documented
  `pnpm contracts:build` prerequisite.
- Trace callers, tests, fixtures, configs, exports, and package dependencies
  before editing. Keep changes inside affected packages and update owning docs
  when behavior or interfaces change.
- The repo currently documents no dedicated `sync` or `create-pr` skill. Treat
  Sync as the plan/spec/docs reconciliation and branch update defined in the
  entry skill. Use supported T3/GitHub host tools for PR operations; inspect
  their current schemas instead of inventing a wrapper.
- Root `AGENTS.md` requires a fresh adversarial reviewer for nontrivial changes
  and an additional security review for authorization, signing, settlement,
  proof, secrets, or tooling controls. Follow the canonical reviewer guidance
  in `.agents/` and preserve independent reports.
- The `dev` ruleset requires approval and the `test`, `test-packages`, `build`,
  and `landing-and-waitlist` checks before merging. Check current PR state and
  rules; do not assume a local green check is equivalent to remote CI.

## Documentation synchronization

Keep one canonical task plan. For work covered by the spec guide, that spec is
the project plan. Update the plan as decisions or implementation change. Update
the docs that own any changed behavior, interfaces, configuration, or rollout.
Before publication and after a repair, compare the plan, spec, docs, verification
evidence, PR body, and current diff. If syncing with `dev` changes code or docs,
rerun affected checks and required reviews before pushing.

## External actions

Creating and pushing a PR is part of an explicitly invoked delivery run after
plan approval and required local gates. Link the PR to the current T3 thread and
keep its watch active through merge or closure, following the linked T3
lifecycle. Merge, deployment, and changing draft state require a separate user
request.
