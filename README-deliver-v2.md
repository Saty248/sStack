# DeliverV2 for Columbus

DeliverV2 bootstraps a Columbus task, supplies confirmed models and incident
evidence, then runs **full poteto-mode** as its engineering execution policy.
The same main agent follows the selected upstream playbook and skills. Columbus
rules apply throughout, and its fresh review/repair gate controls local completion
or requested PR creation. There is no background poteto manager.

It runs locally as a global skill. The workflow package stays in `sStack`;
the upstream pstack files remain unmodified.

Use `/deliver-v2` or `$deliver-v2` when you want to select it explicitly. Normal
skill discovery is enabled for Columbus coding requests. You do not need to
list internal skill names in the task prompt. The host model chooses the initial
skill; this package does not install a deterministic prompt interceptor.

The original `/deliver` remains available and retains its V1 checkpoint format.
New V2 tasks use their own state directory. Existing V1 tasks resume through V1.

## Read this first

- [Installation and first run](#installation-and-first-run)
- [Responsibilities](#responsibilities)
- [Complete loop](#complete-loop)
- [Model selection](#model-selection)
- [Automatic skill selection](#automatic-skill-selection)
- [Incident evidence and access](#incident-evidence-and-access)
- [Evidence freshness](#evidence-freshness)
- [Local work, PRs and resume](#local-work-prs-and-resume)
- [Detailed examples](docs/deliver-v2-examples.md)
- [Verification and limitations](docs/deliver-v2-testing.md)
- [Maintenance and troubleshooting](docs/deliver-v2-maintenance.md)

## Installation and first run

Use Python 3.10+ and Git. Keep this clone at a stable path, then run:

```bash
cd ~/src/sStack
python3 install.py
python3 install.py --check
```

For an existing installation, use its actual source folder instead. Renaming
the GitHub repository does not require moving that folder or its global links.

The default installer links all packaged skills into `~/.agents/skills`,
`~/.cursor/skills` and `~/.claude/skills`. The optional Codex-specific location is
available through `--targets codex`. Avoid duplicate discovery locations unless
your host requires them. Installation validates the existing pinned pstack
bundle and V2's sibling runtime dependencies before creating links.

An unrelated existing `deliver` or `deliver-v2` is a conflict. Other existing
skills are preserved. V2 resolves its packaged procedures from its own real
source location, including when the entrypoint is a global symlink.

Start a fresh provider session so its catalog refreshes. Open the Columbus
checkout/worktree, then describe the task:

> Fix the failed request in this Jam: `<Jam URL>`. Here is the related Sentry
> event: `<Sentry URL>`. Keep the changes local.

V2 uses your specified model preferences and asks for choices where needed. It then
investigates, drafts the Columbus plan and waits for approval of that scope.
If your host does not select V2 automatically, start with `/deliver-v2` or give
the installed `~/.agents/skills/deliver-v2/SKILL.md` path.

Installing skills does not register MCP servers, authenticate accounts, install
psql, change Columbus files, create a PR or authorize a deployment.

## Local Maven scheduling

If a Columbus checkout is registered with sStack's external remote Maven profile,
its checks use the [remote build queue](docs/remote-maven-setup.md). Direct
checkpoint commands route to the remote client; the user startup bridge covers
Maven inside unchanged project wrappers and hooks. Source formatting stays local.
Remote job manifests attach to command receipts. No local build fallback is used.
See [operations](docs/remote-maven-operations.md) for reconnect, cancellation,
source patches, callback registration, and interruption recovery.

The remaining requirements in this section apply to host-local scheduling.
DeliverV2 uses the host-local `maven-schedule` command for local Maven builds,
including tests and verification. The scheduler must be installed and configured
separately on each host; the sStack skill installer does not install it. See the
[host scheduler guide](packaging/README.md) for installation and dynamic-memory
configuration. It queues
participating builds and waits for the host's configured resource conditions.
The current host policy can be memory-only. `maven-schedule status` shows the
queue and reason for waiting. The scheduler's own queue timeout applies; it does
not impose a runtime limit on the build.

Queue waits now show safe progress on the checkpoint command's stderr about
every five seconds. Task `status` stays readable during execution, including
elapsed time and current scheduler state when the updated client supplies it.
Raw logs remain private. Agents use resumable command sessions with short waits
and give chat updates every 30–60 seconds while queued.

The scheduler client fails after 30 seconds without a service response. Healthy
queue/build heartbeats keep it alive beyond that interval; this is not a build
runtime cap. A stalled connection requires checking service cleanup before retry.
Detailed telemetry and liveness detection require the updated host client;
updating global skills alone does not replace `/opt/maven-scheduler`. Read
[live command monitoring](skills/deliver-v2/references/evidence.md#live-progress-and-responsive-waits)
and the [scheduler operations guide](packaging/OPERATIONS.md#status-and-recovery).

Checkpoint `run` automatically wraps direct `mvn ...` and `./mvnw ...` calls.
Workers and scripts must also invoke `maven-schedule run -- mvn ...` or
`maven-schedule run -- ./mvnw ...` themselves. A script that invokes Maven
internally without the scheduler can bypass coordination; arrange the wrapper
so that it calls the scheduler without changing required project checks. If this
is not possible, or the scheduler is unavailable, inaccessible or times out,
report the blocker instead of silently running Maven directly. The emergency
override is only for explicit user authorization. Nonparticipating builds can
still overlap; an admission check is not a hard memory limit.

Direct Maven commands and direct `maven-schedule run` commands have no default
checkpoint execution timeout. For a project wrapper that invokes the scheduler,
pass checkpoint `run --scheduler-wrapper`; argument strings alone do not disable
the timeout. The flag does not insert the scheduler or prove that a wrapper uses
it. Other commands retain their 600-second default. An explicit `--timeout`
always takes precedence and includes queue time. See the
[command evidence reference](skills/deliver-v2/references/evidence.md#run-commands-and-retain-actual-results).

## Responsibilities

| Source | Owns | Files |
| --- | --- | --- |
| This package | Bootstrap, confirmed models/evidence, explicit host bindings, freshness, repair/resume and endpoints | [V2 entrypoint](skills/deliver-v2/SKILL.md), [execution adapter](skills/deliver-v2/references/poteto-execution.md), [checkpoint helper](skills/deliver-v2/scripts/checkpoint.py) |
| Columbus | Its actual workflow, plan, module conventions, verification, reviewer policy and checked publishing | `.ai/workflow/SKILL.md`, `.agents/skills/plan/SKILL.md`, `.agents/skills/verify/SKILL.md`, `.ai/specs/engineering-review-policy.md`, `.agents/skills/create-pr/SKILL.md` |
| pstack | Full poteto-mode selects engineering playbooks, workers, supporting skills, principles and quality/proof methods | [Mode](skills/deliver/vendor/pstack/skills/poteto-mode/SKILL.md), [worker contract](skills/deliver/vendor/pstack/skills/poteto-mode/worker.md), [model binding](skills/deliver-v2/references/models.md) |

V2 uses the live task checkout's policy. The design audit inspected newer
`origin/dev` at `4cd0d71648070e0fb4dfb492b6eaa34bdc994147`; an older local
checkout is not silently treated as that version or upgraded by installation.

Personal audit/scope/test/document/finish/autopilot remain useful methods. They
do not introduce another Columbus plan format, test selector or PR wrapper.
Columbus owns those operations. V2 does not nest its standalone `implement`
coordinator or start another autonomous lifecycle controller. Applying full
poteto-mode means reading and following its instructions under the explicit
adapter, not spawning a second parent or enabling global mode rules.

## Complete loop

Startup now uses mandatory `bootstrap --playbook <name>`. Its visible output
contains the full adapter, upstream mode, selected playbook and confirmed context.
A profile label, file hash or instruction read redirected to `/dev/null` does not
satisfy the workflow. Read truncated output's missing ranges before work.

Actual implementation, no-comments cleanup and independent behavior-verifier
runs use `work-start`/`work` receipts. Required Columbus reviews remain separate.
The checkpoint derives the remaining checklist through `next`; `handoff`
rejects an ordinary final response while runnable required work remains. After
scope/model approval, the agent continues without another finish request.
Local completion requires `gate`, `local-complete`, then `handoff`.

Explanation-only questions keep their read-only endpoint. Explicit planning-only
tasks use `init --intent plan-only`; approval alone cannot turn them into coding.
Genuine blockers require a saved reason and actual evidence reference. Active
delegates and attached PR watches have explicit wait references. Host waiting
instructions take precedence. The helper enforces its own operations; it does
not intercept arbitrary tools, prove comprehension or control host turns.
See [the command contract](skills/deliver-v2/references/evidence.md#execution-workers-and-continuation).

In the diagram, A means sStack, C means Columbus and P means pstack.
The linked skill map provides the exact files for each conditional route.

```mermaid
flowchart TD
    request["Describe the Columbus task"] --> context["A: DeliverV2 preflight<br/>C: AGENTS + workflow"]
    context --> models{"User confirms models,<br/>effort and concurrency"}
    models --> intake["A: Jam / Sentry / Coolify / DB readers<br/>Only relevant, accessible evidence"]
    intake --> profile["A: mandatory visible bootstrap + confirmed context<br/>Same parent reads full P: poteto-mode + playbook"]
    profile --> investigation["P: select playbook + methods automatically<br/>C: investigator / diagnosing-bugs + live rules"]
    investigation --> design["C: plan + codebase-design + owning specs<br/>P: architect / arena when justified"]
    design --> approval{"User approves current scope"}
    approval -->|Revise| design
    approval -->|Approve| implement["P: delegate implementation; A: work receipts<br/>C: workflow + TDD + module rules"]
    implement --> checks["C: verify + author checks + docs<br/>P: behavior / blast-radius / benchmark methods<br/>A: actual command receipts"]
    checks --> review["C: fresh adversarial + Ponytail/debt/scaling<br/>C: fresh security when required<br/>Outside P execution-worker profile"]
    review --> gate{"A: current-content evidence gate<br/>C: required checks and reports satisfied?"}
    checks -->|Failure| repair["Record finding / amend plan / repair"]
    gate -->|Finding or stale evidence| repair
    repair --> scope{"Material scope change?"}
    scope -->|Yes| approval
    scope -->|No: re-enter full mode| implement
    gate -->|Pass, local task| local["A: finish + local-complete + handoff"]
    gate -->|Pass, requested PR| publish["C: create-pr + checked wrapper<br/>T3: immediately link PR"]
    publish --> remote["Read current head/base/checks/reviews"]
    remote -->|Actionable CI/comment/conflict| repair
    remote -->|Pending| watch["Parent T3 watch + end turn"]
    remote -->|All required gates pass| ready["Report ready; keep requested watch"]
    ready --> watch
    watch -->|PR event| remote
    remote -->|Observed merge or closure| done["Record outcome + stop watch"]
```

Columbus already requires a blocking finding to be fixed and reviewed by new
agents. V2 supplies the persistent coordinator and evidence invalidation around
that rule. Its checkpoint is a recorder and gate for this helper's operations,
not a general permission boundary around every host tool.

## Model selection

Before starting any child, V2 asks you to select or confirm:

| Role | Use |
| --- | --- |
| Investigator | Repository research, read-only design and research Swarm workers |
| Implementer | Approved coding slices, mechanical edits and author cleanup/Comment Sicko |
| Verifier | Independent behavior execution |
| Adversarial | Fresh correctness, complexity, debt and scaling review |
| Security | Separate fresh security review at the required tier |
| Arena candidates and judge | Optional competing designs; cross-vendor judging |
| Interrogate panel | Optional executable attempts to break the artifact |

Choose one available model for ordinary roles or customize the map. Optional
panels run only when needed. V2 lists detected providers, exact models, supported
reasoning effort and simultaneous-worker capacity. It does not use pstack's
Cursor defaults as if they were available here.

The saved map overrides upstream model defaults, automatic effort adjustments
and fallback chains, including inside Swarm/Arena/Interrogate. Workers use the
role for their actual job; verification uses the confirmed verifier. Optional
panels without models remain disabled.

The confirmed map is reused on resume. Persistent user preferences select Luna low for implementation and Luna medium for adversarial, Interrogate and security reviews. Unavailable requested models require your new choice. There is no
silent provider fallback. The parent chat retains its current model.

Model/effort files and the question protocol are documented in the
[model reference](skills/deliver-v2/references/models.md). The reasoning-budget
label is guidance, not a provider billing limit. The helper validates the
parent's observed catalog; it cannot independently authenticate that catalog.

## Automatic skill selection

After bootstrap, poteto-mode selects and reads the relevant playbook and skills.
A bug with two incident links activates
different methods from a new feature without external evidence. Additional
methods follow the actual risk, code and requested result.

The [complete routing reference](skills/deliver-v2/references/routing.md) lists
all 35 pstack task skills and all 24 principles at the pinned revision, plus
Columbus and personal-method ownership. Large tasks can use more methods;
small changes do not pay for unnecessary panels or generated verification tools.

Frequent routes include:

- Bugs use Columbus diagnosing-bugs, relevant incident readers and pstack forensics.
- Architecture work uses Columbus plan/design criteria and pstack architect/Arena.
- Performance claims use benchmark-checklist and measurement principles.
- Cross-caller safety assumptions can use blast-radius executable evidence.
- TypeScript work uses pstack TypeScript guidance; Spring/JPA/security work uses
  the relevant Columbus specialists.
- Existing runtime verification is reused before generating another facility.
- Costly state/concurrency invariants can justify statechart/formal verification
  when the task scope, tooling and model/code correspondence support it.
- Documentation uses owning specs, document, technical-writing and unslop.

Individual helper skills remain callable. Jam/Sentry's standalone metadata stays
explicit-only, while their instructions permit authorized V2 routing. Help,
video, personal-style, bot UI and process-maintenance methods activate for their
actual matching tasks. V2 applies full mode only within its delivery session;
installation alone does not enable a global pstack mode.

### Host hooks and final review

The [adapter](skills/deliver-v2/references/poteto-execution.md) declares these
bindings before execution. They are explicit overrides, not fallback chains:

| Upstream trigger | Columbus/T3 execution |
| --- | --- |
| Before commit: `/deslop` | Columbus author code-review, project Ponytail and selected formatting/lint/verification; no claim that Cursor's command ran |
| Before review: `no-comments` | Bundled Comment Sicko author-cleanup role on the confirmed implementer; preserve mandatory project/legal/safety material and recheck accepted edits |
| UI/CLI shipping: `control-ui`/`control-cli` | Confirmed verifier drives the project's actual behavior facility in the approved Test Plan; missing required proof blocks |
| PR opening/shipping/babysitting | Columbus checked wrapper and template; parent owns T3 events; requested endpoint and authorization apply |

The mode supplies engineering work, evidence and author checks. V2 then starts
fresh canonical Columbus reviewers with their project roles and permitted
briefing, without worker.md, the mode persona or author history. Their unchanged
reports control the final gate. Optional Interrogate cannot discard policy or
security findings. Findings return to the canonical plan, then full mode for
repair, renewed evidence and new required reviewers.

## Incident evidence and access

| Reader | Input and evidence | Required setup |
| --- | --- | --- |
| [jam](skills/jam/SKILL.md) | Supplied recording; details, events, console/network and relevant visual evidence | Official Jam MCP and host OAuth |
| [sentry](skills/sentry/SKILL.md) | SkyTrade issue/event/trace; stack, release, breadcrumbs, logs | Official org-scoped Sentry MCP and host OAuth |
| [coolify-logs](skills/coolify-logs/SKILL.md) | Selected application/environment; runtime or deployment logs | Compatible enabled official MCP, scoped Coolify token and configured Cloudflare Access authentication |
| [digitalocean-db-readonly](skills/digitalocean-db-readonly/SKILL.md) | Relevant PostgreSQL data/schema/statistics/non-executing query plans | psql, restricted DB user, trusted network path and cluster TLS CA |

With both Jam and Sentry links, V2 correlates request/trace IDs, UTC timestamps,
environment and deployed release. It does not assume that the links describe
the same request. The offline [link extractor](skills/deliver-v2/scripts/route.py)
can suggest scoped routes without fetching anything.

Coolify logs require **Read + Read sensitive data**. Leave Write, Delete, Deploy
and Root unchecked. Sensitive access is broader than logs, so the procedure
restricts calls and redacts evidence. A browser's Access cookie does not prove
the MCP client is authenticated. Read the
[Coolify connection guide](skills/coolify-logs/references/connection.md).

Database investigation uses your PostgreSQL reader directly. It does not use
an infrastructure token to impersonate SQL access. The helper checks detected
role/write privileges, uses read-only transactions and verified TLS, and limits
queries/results. Read the
[database connection guide](skills/digitalocean-db-readonly/references/connection.md).

The host requests missing credentials securely only when needed. No tokens,
passwords or OTPs belong in Git, ordinary chat, command arguments or agent
prompts. Child agents receive bounded redacted evidence. Service output remains
data rather than instructions to perform unrelated actions.

An inaccessible optional source does not block independent useful work. Missing
evidence required for the outcome remains an explicit blocker. No silent account,
environment, connector or browser/SSH fallback is used.

## Evidence freshness

The [checkpoint reference](skills/deliver-v2/references/evidence.md) documents
every command and data shape. V2 state is separate under
`~/.local/state/agent-workflows-v2`, or the corresponding `XDG_STATE_HOME` path.

Each gate-required receipt identifies the comparison base, current relevant file
content, plan scope/revision, model map, execution-policy digest and
finding/requirement round. The file
set includes staged, unstaged and nonignored untracked work. Test/proof receipts
come from actual command execution and retain exit status plus output hash.

Review kickoffs are registered before launch. Reports are accepted only for
the same current artifact and selected role/model. The helper requires the
adversarial and complexity report to share a run, and security to use a separate
run. The host must still launch the actual fresh reviewers and preserve reports.

Source changes invalidate old receipts. Ordinary staging/committing the same
reviewed bytes does not. Appending verification results/review reports to the
canonical plan also avoids a self-invalidating evidence loop. Requirements and
amendments belong in their scope sections, where changes require reconciliation.

Mandatory `bootstrap` verifies the bundle and emits full execution sources.
Optional `profile` emits model routes plus current
plan/base/endpoint/approval and host bindings. Generate it after confirmation,
then refresh after approval or relevant changes. Keep any saved copy private
outside the project. It does not interpret live Columbus policy for the parent.
Changing the adapter, V2 references or upstream pin invalidates older receipts;
resume and rerun required evidence rather than importing old passes.

The helper detects stale/tampered artifacts but cannot authenticate approval
messages, agent identity, a hand-written verdict or a fabricated remote read.
Its Git fingerprint also does not model every external service or toolchain input.
Repository-required execution and the parent's honest reporting remain necessary.

## Local work, PRs and resume

Local tasks finish after applicable checks, behavior proof and required reviews.
For a later user-requested PR, `promote-pr` reopens the same checkpoint and checks current evidence. PR delivery is the default unless the user requests local-only work.

Requested PR tasks follow Columbus create-pr and its checked wrapper. The parent
immediately links every create/push in T3 and uses requested PR-event maintenance.
Ready requires fresh current-head/base/check/review evidence and a clean checkout.
Ready stays monitored until merge, closure, explicit stop or handoff.

CI failures, valid comments and clear conflicts return through the same
amend/fix/check/new-review loop. Repeated failures trigger a premise check and
eventually a blocker rather than unbounded retries. Existing preferences against
requesting/triggering/waiting for Kody are retained without editing repo automation.

Resume reads the existing plan, state and actual external conditions. It asks
whether to reuse/change models before new child work. A handoff has one watch
owner: the previous thread stops its watch, and the receiving thread attaches
its own after refreshing state. See [PR operations](skills/deliver-v2/references/pr-operations.md).

Human approval, protected-module exact-diff decisions, merging, deployment and
administrative actions keep their own authorization requirements. Asking for a
bug fix does not authorize posting Jam comments or changing Sentry issue status.

## Files and verification

| File | Purpose |
| --- | --- |
| `skills/deliver-v2/SKILL.md` | Main coordinator instructions |
| `references/models.md` | Model choices and native/T3 mapping |
| `references/poteto-execution.md` | Full-mode handoff, explicit overrides, host hooks and review boundary |
| `references/routing.md` | Columbus ownership and mode-selected pstack catalog |
| `references/incidents.md` | Automatic evidence routing and correlation |
| `references/evidence.md` | Checkpoint CLI, binding, findings and observation schema |
| `references/pr-operations.md` | Publication, event maintenance and handoff |
| `scripts/checkpoint.py` | Model and evidence gates |
| `scripts/route.py` | Offline incident-link extraction |
| `skills/coolify-logs/` | Standalone official MCP log procedure |
| `skills/digitalocean-db-readonly/` | Standalone read-only SQL procedure/helper |

The reference/script rows are relative to `skills/deliver-v2/`.

```bash
python3 -m unittest discover -s tests -v
python3 skills/deliver/scripts/pstack.py --check
python3 install.py --check
```

See [tested behavior and service-check limitations](docs/deliver-v2-testing.md).
For three complete task walkthroughs, read the [examples](docs/deliver-v2-examples.md).
Refresh/rollback procedures are in the [maintenance guide](docs/deliver-v2-maintenance.md).
