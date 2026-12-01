# Columbus and pstack routing

Resolve project paths against the task's actual checkout and package paths
against this skill's real location. Read the selected skill before applying it.
Do not load this entire catalog's contents into every task.

This is a source/ownership map, not another dispatcher. After V2 bootstrap,
the full [poteto-mode adapter](poteto-execution.md) governs execution. The mode
selects the playbook and reads applicable supporting skills automatically.
Columbus procedures below are bindings throughout that work and at its final gate.

## Policy ownership

| Phase | Columbus source | Personal support |
| --- | --- | --- |
| Context and sequencing | `AGENTS.md`, `.ai/workflow/SKILL.md`, module rules/specs/lessons | [audit](../../audit/SKILL.md), [scope](../../scope/SKILL.md) |
| Research | `.agents/repository-investigator.md`, `docs/ai-harness.md` | pstack Swarm coordination |
| Bugs | `.agents/skills/diagnosing-bugs/SKILL.md` | Bounded incident readers and forensics |
| Plan and design | `.agents/skills/plan/SKILL.md`, `codebase-design`, applicable `spec-create` | Pstack architect/Arena within this same design phase |
| Implementation | Canonical workflow's Implement step, module rules, `tdd`, `springboot-tdd` | Separate independent workers when useful |
| Topic guidance | `springboot-patterns`, `springboot-security`, `jpa-patterns`, `database-migrations`, `codeguard`, `sharp-edges` | Pstack types, boundaries and domain principles |
| Checks | [Personal pre-push override](../../deliver/references/columbus.md#personal-verification-override), actual Git hooks; `build-fix` for actual build failures | [test](../../test/SKILL.md) for focused behavior proof; no duplicate blanket verification |
| Author checks | `code-review`, `security-self-check`, project `ponytail-review` | Simplicity principles |
| Independent review | `engineering-review-policy.md`, canonical adversarial/security agents and their skills; E2E impact; Ponytail/debt/scaling | Swarm for launches; Interrogate as additional challenges |
| Similar bug families | `variant-analysis`, `fp-check`, `semgrep-rule-creator` for their defined tasks | Proven recurring errors can use pstack correct |
| Docs/contracts | Current spec, `spec-create`, `plain-language`, `writing-for-agents` | [document](../../document/SKILL.md), technical-writing, unslop |
| PR and readiness | `create-pr`, checked wrapper, actual protections | [finish](../../finish/SKILL.md), [autopilot](../../autopilot/SKILL.md), T3 lifecycle |

`implement` is a standalone Columbus spec/ticket coordinator. Do not nest it in
V2; apply canonical workflow's implementation procedure. Personal architect/develop
remain individually usable but do not create alternative Columbus phase owners.
There is no generic check/debug fallback chain.

`aihero-code-review` can supply a supplemental standards/spec split when it
answers a real question. It does not replace the required fresh reviewers.
Do not duplicate codebase-design's competing designs and Arena as two separate
contests. Use the project's criteria with Arena's execution/comparison method.

`sync`, `retro`, `update-codemaps`, `task-status` and `to-tickets` apply when that
maintenance/planning work is requested or in approved scope. `task-status` is
project/spec status, not a PR monitor. The Ponytail audit/debt/help/gain commands
remain available individually; repository-wide audits and benchmark claims are
not automatic consequences of reviewing a small diff.

If an expected procedure moved, locate the canonical path through current
instructions. If a required capability is absent, report the blocker; do not
replace it with a same-named global skill.

## All pstack task skills

The bundle is at [pstack](../../deliver/vendor/pstack/). Each name below resolves
to `skills/<name>/SKILL.md` inside that bundle. Its source manifest is
`skills/deliver/vendor/pstack-source.json` from the package root. The catalog has
35 task skills and 24 principles at the packaged revision.

| Skill | V2 selection condition |
| --- | --- |
| `setup-pstack` | Startup selection method, adapted to per-task host configuration; no automatic global rule write |
| `swarm` | Independent bounded investigations, implementation slices or reviewer launches |
| `arena` | Consequential competing solutions; confirmed candidates and available cross-vendor judge |
| `architect` | Contracts, types, module boundaries or state design need a concrete shape before coding |
| `interrogate` | Additional executable challenges to a consequential change; parent reruns accepted proofs |
| `figure-it-out` | Irregular multi-part work needs a tailored auditable playbook, under V2's existing gates |
| `how` | Runtime flow, module ownership or placement is unclear |
| `why` | A design rationale or data-backed threshold needs source evidence |
| `teach` | User asks to understand a subsystem or body of work |
| `in-your-own-words` | Restating an ambiguous objective would resolve a material uncertainty |
| `sharpen` | A vague task needs a deeper, precise acceptance target |
| `reframe` | Domain vocabulary would make a design decision clearer |
| `recall` | Resume needs reconstruction from live state and actual records |
| `bro` | User requests a plain-language restatement |
| `tdd` | Complement Columbus's test-first procedure; its narrower activation rule never reduces a project requirement |
| `blast-radius` | A cross-caller safety assumption needs executable proof beyond the diff |
| `benchmark-checklist` | Any measured speedup/regression claim; explain limiter, work, errors, fairness and repeatability |
| `typescript-best-practices` | Read/edit TS or TSX files |
| `create-verification-skill` | An actual gap prevents exercising behavior; reuse an existing project facility first |
| `maintain-verification-skill` | Existing behavior verification/feature map drifted from the code |
| `create-formal-verification-skill` | A costly concurrency/state/parser invariant justifies formal verification within approved scope |
| `maintain-formal-verification-skill` | Code changed under an existing verified model/proof |
| `statechart` | A relevant state model and shortest failing paths answer the task; report bounds and code correspondence |
| `show-me-your-work` | Long/unattended work needs a decision trail; avoid duplicating the canonical plan/checkpoint |
| `technical-writing` | Write documentation, RFCs, PR descriptions or commit text |
| `unslop` | Edit the prose produced for the task |
| `correct` | A recurring demonstrated mistake can be prevented by architecture, types, lint or a meaningful test |
| `no-comments` | Full-mode before-review trigger; scoped author cleanup under the confirmed implementer, preserving mandatory project/legal/safety material |
| `reflect` | User requests durable skill lessons; do not rewrite global skills from an ordinary repair |
| `automate-me` | User requests a personal working-style skill or updates it |
| `ketchup` | User requests catch-up or waiting decisions need a self-contained explanation |
| `ketchup-video` | User requests video catch-up; generation is not an ordinary delivery gate |
| `poteto-help` | User asks for pstack setup or method guidance |
| `poteto-mode` | Default full engineering execution policy for V2, under its explicit host/model/Columbus adapter |
| `make-bot-ui` | Actual requested bot/webhook UI work; provisioning and credentials need their own authorized scope |

Formal tools and verification generators are conditional capabilities. Missing
tooling does not justify claiming proof or adding an unrelated framework. A model
checker proves properties of the described model within its stated bounds; show
why that model represents the actual code.

## All pstack principles

Each name resolves to the corresponding bundled `skills/<name>/SKILL.md`.

| Condition | Principles |
| --- | --- |
| Core design and data | `principle-foundational-thinking`, `principle-model-the-domain`, `principle-type-system-discipline`, `principle-boundary-discipline` |
| New requirements and UX/design choices | `principle-redesign-from-first-principles`, `principle-exhaust-the-design-space`, `principle-experience-first` |
| Repeated work, concurrency and retries | `principle-build-the-lever`, `principle-make-operations-idempotent`, `principle-separate-before-serializing-shared-state` |
| Planned multi-step work | `principle-sequence-verifiable-units`, `principle-outcome-oriented-execution`, `principle-guard-the-context-window` |
| Simplification and migration | `principle-subtract-before-you-add`, `principle-laziness-protocol`, `principle-minimize-reader-load`, `principle-migrate-callers-then-delete-legacy-apis` |
| Recurring lessons | `principle-encode-lessons-in-structure` |
| Bugs and verification | `principle-fix-root-causes`, `principle-test-behavior-not-implementation`, `principle-prove-it-works`, `principle-explain-the-number`, `principle-attack-the-premise` |
| Authorized autonomy | `principle-never-block-on-the-human`; mandatory model, plan, credential and protected-edit gates still apply |

## Playbooks and authority

Relevant methods also live under bundled
`skills/poteto-mode/playbooks/`: investigation, bug-fix, runtime-forensics,
trace-forensics, feature, refactoring, perf-issue, hillclimb, multi-phase-plan,
session-pickup and pause-safely. Read only the selected procedure and dependencies.

The same parent follows the selected playbook. Before commit and behavior-control
triggers use the declared host hooks; before review uses no-comments. Opening a
PR, Babysit and Shipping use Columbus publication and parent-owned T3 events.
Their external-action defaults cannot authorize merges, force-pushes, deployments
or missing-review workarounds. Do not start a second autonomous lifecycle manager,
bot automation or dormant Benny controller. Keep upstream files unmodified and
put host/project adaptations in V2 references.
