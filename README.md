# sStack

An approval-gated coding workflow for T3 Code. Start with a problem, review a
concrete plan, and then let the agent implement, test, obtain independent
reviews, open a PR, and maintain it through feedback and conflicts until it is
merged or closed. Passing CI reports readiness and keeps monitoring active.

This repository is personal tooling. Install it in your home directory; it adds
no workflow files, dependencies, or configuration to an application repository.

For the newer Columbus-specific pipeline, read [DeliverV2](README-deliver-v2.md).
It runs full poteto-mode for engineering under confirmed per-run models and
Columbus policy, then requires the Columbus review/repair gate before completion
or PR creation. Automatic Jam/Sentry evidence, Coolify/read-only PostgreSQL
readers and content-bound receipts supply context and verification.
The original `/deliver` and its checkpoint format remain available.

## Local Maven builds in DeliverV2

Without a remote profile, DeliverV2 coordinates local Maven builds through the separately installed host
`maven-schedule` command. Direct Maven commands run through the V2 checkpoint
are wrapped automatically; workers and project scripts must also opt in. Missing
scheduler access blocks those builds rather than silently bypassing the queue.
See [DeliverV2 local Maven scheduling](README-deliver-v2.md#local-maven-scheduling)
for setup requirements, queue and timeout behavior, and interception limits.
The separate [host scheduler guide](packaging/README.md) covers installation,
including the opt-in dynamic-memory estimate and its limitations.

## Remote Maven builds from multiple servers

Install the client once per Linux account on each development or T3 server.
All clients send Columbus workspace snapshots, including uncommitted changes,
to the same build VPS at `159.195.4.223`. Its persistent queue runs one build at
a time across all connected servers. No Columbus repository changes are needed.

Start with the [multi-server remote Maven guide](README-remote-maven.md) for
client installation, per-server SSH keys, configuration, validation, and T3
callbacks. For build-server administration, follow the separate
[remote Maven setup](docs/remote-maven-setup.md) and
[operations guide](docs/remote-maven-operations.md). Registered Columbus checks
use immutable workspace snapshots and a persistent single-worker queue. The
global startup bridge covers both Maven and the existing wrapper inside hooks.
The optional [Build room dashboard](build_dashboard/README.md) shows the queue,
active checks, recent results and per-check durations through an authenticated
Cloudflare Tunnel, independently of the build services.
Remote Maven checks use two reactor threads by default inside each queued job;
clients can request sequential execution or opt into three threads. Formatting
stays local. Complete unattended setup requires T3 Connect, **Operate tasks**
permission, a working T3 webhook binding for the originating chat, and a verified
completion event that resumes that chat. A passing build or `doctor` alone does
not complete setup. Follow the [required continuation setup and acceptance
checklist](README-remote-maven.md#required-enable-and-verify-automatic-t3-continuation).
The skill installer does not install or activate VPS services.
The [implementation plan](docs/remote-maven-implementation-plan.md) records the
requirements, design, implementation phases, and acceptance tests.
The [deployment validation report](docs/remote-maven-validation.md) records live
VPS evidence, calibration, and the verified T3 callback round trip.

## Standalone development cleanup

The separate [dev-cleanup utility](dev-cleanup/README.md) provides guarded Docker
and merged-PR worktree cleanup through a daily T3 task. It has its own installer,
per-machine settings, and image-use tracker. Deletion stays disabled until the
first dry-run is reviewed; the main installer does not install this utility.

## What runs where

- `skills/deliver/SKILL.md` is the original coordinator; `skills/deliver-v2/SKILL.md`
  bootstraps full poteto-mode and controls Columbus completion/publication gates.
- `skills/deliver-stpm-v1/SKILL.md` coordinates WicketRun STPM work through
  project-specific planning, verification, plan/docs and branch sync, PR
  publication, and T3 monitoring. It asks for a model and reasoning effort at
  each work stage.
- Columbus-specific routing lives in deliver's project profile and reads the
  active checkout's workflow, plan, verify, and review policy.
- Bundled pstack supplies V1 coordination and V2's full engineering execution policy.
  Its source stays inside deliver; the installer creates no separate top-level
  pstack links. Some hosts also discover nested upstream skills.
- T3 runs the agent/tools and resumes the thread on PR events.
- Bundled personal skills supply general engineering stages.
- The target project's own instructions, skills, hooks, review gates, and
  publishing scripts remain authoritative.
- Local checkpoints store progress and approval evidence. This is agent
  orchestration, not a separate daemon or a hard tool-authorization boundary.

The package uses Python 3.10+ and the standard library. Real coding tasks also
need their project toolchain, Git, authenticated GitHub access, and the relevant
T3 host tools. No API keys or credentials are included.

## Install on Ubuntu

```bash
git clone git@github.com:Saty248/sStack.git ~/src/sStack
cd ~/src/sStack
python3 install.py
python3 install.py --check
```

The command examples use a new clone at `~/src/sStack`. Existing installations
can keep their source folder, including `~/src/agent-workflows`; the repository
rename does not require moving it or changing checkpoint directories. Keep that
folder in place so existing global skill links continue to work.

The installer links skills into:
- `~/.agents/skills` for shared/Codex discovery;
- `~/.cursor/skills` for Cursor;
- `~/.claude/skills` for Claude.

For a narrower installation, use `--targets shared`, or a comma-separated
combination of `shared,codex,cursor,claude`. The optional `codex` target is
`$CODEX_HOME/skills` (normally `~/.codex/skills`); avoid installing duplicate
Codex entries unless your setup needs that location.

An existing unrelated `deliver` or `deliver-v2` is a conflict and is never overwritten.
Existing personal dependency skills are preserved and reported. The coordinator
must read their actual installed instructions. New links point to this clone,
so keep it at a stable path. Start a fresh T3 provider session after installation
so its skill catalog refreshes. Run tasks in the application project, not here.

To update:

```bash
cd ~/src/sStack
git pull --ff-only
python3 install.py
python3 install.py --check
```

To uninstall this package's links:

```bash
python3 install.py --uninstall
```

Uninstall only removes links whose targets belong to this clone. Existing skills
and local task checkpoints remain.

## Use the global skill for Columbus

Keep this clone at its stable source path and run the installer above. Open a
conversation in your Columbus checkout or worktree and invoke `/deliver` (or
`$deliver`, depending on the provider). No Columbus PR or repository configuration
change is needed to install or use the global skill. A new session refreshes
the skill catalog; existing links already point at the updated source.

For local work, for example:

> Use deliver to plan a fix for duplicate notifications. After I approve the
> plan, implement and verify it locally. Do not create or update a PR.

Deliver follows Columbus's live project gates and stops at the requested local
endpoint. PR publication and monitoring happen only when requested. Existing
checkpoint state and the owner's installed personal skills are preserved.

## Use the global skill for WicketRun STPM

In a T3 conversation opened on the WicketRun monorepo checkout, invoke
`deliverStpmV1` with an issue or a description. It follows WicketRun's live
package and review rules, asks for the model and reasoning effort at each work
stage, and keeps the canonical plan, applicable specs, behavior docs,
verification evidence, and PR summary aligned. Plan approval gates code
changes; an approved delivery run can publish and monitor its PR through merge
or closure.

### Refresh pstack

The full, unmodified upstream `pstack/` subtree is bundled under
`skills/deliver/vendor/pstack`. The MIT license and pinned file manifest travel
with the global skill. Installation validates the bundle offline and does not
run upstream setup, scripts, hooks, or automations.

```bash
python3 skills/deliver/scripts/pstack.py --check
python3 skills/deliver/scripts/pstack.py --ref <full-upstream-commit-sha>
git diff -- skills/deliver/vendor
python3 -m unittest discover -s tests -v
python3 install.py --check
```

The refresh command downloads the selected commit from `cursor/plugins`; moving
branch names are rejected. It refuses to overwrite a modified bundle. Review
the upstream diff and any adapter assumptions before using the refreshed copy.
Update the recorded version in `DEPENDENCIES.md` when refreshing. Host mappings
and project policy stay outside upstream files, making future refreshes smaller.

## Start a task

In a T3 conversation opened on your application checkout:

> Use deliver to plan: Fix duplicate notifications after a retry. Wait for my
> approval before implementing.

Review the plan, then reply:

> Approve this plan. Implement it, open the PR, and keep watching and fixing
> in-scope findings until the PR is merged or closed.

Approval must identify the current plan/scope. Routine repairs within that scope
continue automatically; material design/scope changes return for your approval.

For a planning-only trial:

> Use deliver in planning-only mode: Investigate slow search and draft a plan.
> Do not implement or publish anything.

For resume:

> Use deliver to resume task retry-fix in this checkout. Read its checkpoint and
> plan, refresh the PR state, and continue from the first unmet gate.

Explicit skill syntax such as `$deliver` or a slash menu depends on the provider
and T3 version. The plain-language invocation above is the portable starting
point. If deliver is absent from the refreshed catalog, give the installed
`~/.agents/skills/deliver/SKILL.md` path explicitly and inspect discovery.

## Standalone Jam and Sentry skills

`/jam` and `/sentry` are separate, explicitly invoked skills. They are not part
of V1 deliver's pipeline. DeliverV2 can read their procedures automatically for
supplied targets within an authorized task. Their standalone Codex metadata
still disables implicit invocation. The installer links them globally alongside
both coordinators. No application-repository changes are needed.
The separate `sentry:sentry` plugin skill uses the REST API; this
repository's `sentry` skill uses MCP and does not require its API-token script.

Register the official remote servers in your global Codex configuration once:

```bash
codex mcp add jam --url https://mcp.jam.dev/mcp
codex mcp add sentry --url https://mcp.sentry.dev/mcp/skytrade-hq
```

Complete the browser sign-in prompted by the host for each connection. If the
configuration already exists, inspect it before changing it. To authenticate an
existing registration, use `codex mcp login jam` or `codex mcp login sentry`.
Credentials remain in the client's local authentication store, not this repo.
Start a fresh session to load the added tools. The installer manages skill
links only; it does not register servers or sign in on another machine.

Examples:

> /jam Inspect https://jam.dev/c/RECORDING_ID and explain the failure using the
> recording, console logs, and network evidence. Do not post comments.

> /sentry Show unresolved issues in skytrade-hq for the last 24 hours. Group by
> project and explain the most significant failures. Do not change issue status.

Jam documentation: <https://jam.dev/docs/jam-mcp>.
Sentry MCP documentation: <https://mcp.sentry.dev/>.

## Workflow and skill routing

### Main workflow

The normal path starts with a problem and stops for approval of a specific plan.
The later diagrams expand the review and PR loops. `deliver` coordinates every
stage; each node names its supporting skills or tools. Approval is a human
action. Checkpoint actions use the helper bundled with `deliver`.

```mermaid
flowchart TD
    problem["Describe the problem<br/>You + deliver"] --> context["Load project guidance<br/>workflow, ponytail, codeguard"]
    context --> analyze["Analyze and design<br/>audit, scope<br/>architect when needed"]
    analyze --> plan["Draft the task plan<br/>plan; spec-create when needed"]
    plan --> approval{"User approves this plan?<br/>Human action; deliver records it"}
    approval -->|Revise| plan
    approval -->|Yes| implement["Implement<br/>develop, tdd<br/>Relevant specialist skills"]
    implement --> validate["Test and validate locally<br/>test, verify"]
    validate --> docs["Docs and author checks<br/>document, code-review<br/>security-self-check when relevant"]
    docs --> simplify["Simplification pass<br/>ponytail-review"]
    simplify --> reviews["Independent reviews per policy<br/>adversarial-review, security-review<br/>e2e-impact-review"]
    reviews --> publish["Publish and link the PR<br/>create-pr + link_pull_request"]
    publish --> maintain["Maintain the PR<br/>autopilot + watch_pull_request"]
    maintain -->|Latest head satisfies all gates| ready["Report newly ready head<br/>finish; keep watching"]
    ready --> maintain
    maintain -->|PR merged or closed| finish["Record outcome and notify you<br/>deliver checkpoint + unwatch_pull_request"]
```

This overview shows the successful path. Failed checks, actionable findings,
scope changes, and external blockers follow the loops below. Planning-only mode
stops at the plan; it does not proceed to implementation or publication.
Project skills and review thresholds apply as described below. The functions
`link_pull_request`, `watch_pull_request`, and `unwatch_pull_request` are T3
tools, not separate skills.

1. Context and constraints: project `workflow`, `ponytail`, and `codeguard`.
2. Investigation and scope: `audit`, `scope`, and `architect` when needed.
3. Reviewable plan: project `plan`; `spec-create` for a new durable contract.
4. User approval: record the plan revision and actual approving user message.
5. Implementation: `develop`, project `tdd`, and relevant specialist guidance.
6. Behavior and local validation: `test` plus project `verify`.
7. Docs and author checks: `document`, project `code-review`, and
   `security-self-check` when relevant, followed by `ponytail-review` before
   independent review.
8. Independent review: project `adversarial-review`, `security-review`, and
   `e2e-impact-review` under its policy. In SkyTrade's current policy,
   adversarial review applies at S1+ and separate security review at S2+.
9. Publish: project `create-pr`, including its review packet and wrapper.
10. Maintain until merged/closed: `autopilot` for triage plus T3's PR watcher.
11. Report readiness: `finish`, based on the latest head; keep watching.
12. Final handoff: `deliver` records a confirmed merge/closure and stops the watch.

Use the project's documented equivalents when a named skill is unavailable.
General skills never bypass project gates. The package bundles only `audit`,
`scope`, `architect`, `develop`, `test`, `document`, `autopilot`, `finish`, and
`ponytail-review`. It does not vendor application-specific policies.

Specialists are selected by the actual change: Spring guidance for Java,
`jpa-patterns`/`database-migrations` for persistence, `plain-language` for copy,
`codebase-design` for boundaries, and relevant security/agent-writing guidance.
Read the coordinator's routing reference for the complete selection rules.

## Bugs, risks, and the repair loop

The same repair path handles findings before publication and problems discovered
by CI or reviewers after publication.

```mermaid
flowchart TD
    finding["Actionable finding or CI failure<br/>Reviewer or CI evidence"] --> diagnose["Diagnose and propose a correction<br/>diagnosing-bugs or build-fix"]
    diagnose --> scope{"Material scope/design change?<br/>deliver; scope/architect as needed"}
    scope -->|Yes| revise["Revise plan and revoke approval<br/>plan + deliver checkpoint"]
    revise --> approve{"User approves the revised plan?<br/>Human action; deliver records it"}
    approve -->|Needs changes| revise
    approve -->|Yes| implement["Implement fix and regression protection<br/>develop, tdd, test"]
    scope -->|No| amend["Record a scoped amendment<br/>plan + deliver checkpoint"]
    amend --> implement
    implement --> validate["Run tests and required local checks<br/>test, verify"]
    validate --> passed{"Validation passes?<br/>verify results"}
    passed -->|No| implement
    passed -->|Yes| docs["Docs and author checks<br/>document, code-review<br/>security-self-check when relevant"]
    docs --> simplify["Review the updated diff<br/>ponytail-review"]
    simplify -->|Apply accepted simplifications| implement
    simplify -->|Pass complete| reviews["Fresh independent reviews per policy<br/>adversarial-review, security-review<br/>e2e-impact-review"]
    reviews --> blockers{"Actionable findings remain?<br/>deliver checks review reports"}
    blockers -->|Yes| finding
    blockers -->|No| publish["Refresh packet and publish<br/>create-pr; then the PR loop below"]
```

The simplification pass records findings and their dispositions. Accepted changes
return through validation before independent review. It preserves required
behavior, security controls, tests, coverage, and project gates; it does not
replace any independent complexity/debt assessment.

Use project `diagnosing-bugs` or `build-fix` for the relevant failure. A scoped
amendment invalidates downstream evidence. A material scope/design change revokes
approval until you approve the revised plan. Residual risks require an explicit
disposition under the project's policy.

The agent reads actual CI logs, review threads, and conflicts. Project-selected
checks run before commits, including repair commits. It never weakens tests or
gates to manufacture a green result.

After three unsuccessful repairs of the same cause without resolution, it
reports the evidence and asks for direction before retrying that cause. Missing
tools/access, external outages, and decisions requiring you pause dependent
fixes. The open PR remains watched while awaiting a decision or new evidence.
If the watcher itself is unavailable, the agent reports that limitation and
preserves progress rather than claiming monitoring is active.

Reviewer suggestions are checked against the actual code and approved scope.
Valid fixes use the complete repair loop; invalid or already-addressed comments
receive an evidence-backed explanation. The agent replies with the fix commit
or rationale and resolves threads when authorized. It integrates the latest
remote PR branch and base before resolving conflicts, preserves both branches'
intent, verifies the resolution, and pushes without force. Conflicting intent
or material scope changes return to you for a decision.

## Watching and completion

T3's `watch_pull_request` resumes the parent on failed checks, required-check
completion, reviews/comments, or conflicts. The agent ends its turn while
waiting. It uses no polling daemon, shell wait loop, or recurring scheduled task.
Honor any host/project lifecycle rules that supersede this reference.

A wake alone is not success. Read the PR state first; a confirmed merge or
closure ends maintenance before further edits. For an open PR, re-read its
latest head, checks, reviews, unresolved threads, and mergeability. Project
AI-review holds may intentionally cancel CI until external reviews pass.

```mermaid
flowchart TD
    push["Create PR or push validated fixes<br/>create-pr"] --> link["Link PR to the T3 thread<br/>link_pull_request"]
    link --> refresh["Refresh head, checks, reviews, conflicts<br/>autopilot + GitHub tools"]
    refresh --> prstate{"PR state?<br/>deliver + GitHub tools"}
    prstate -->|Merged or closed| outcome["Record observed outcome and notify<br/>deliver checkpoint + unwatch_pull_request"]
    prstate -->|Open| state{"What remains?<br/>autopilot triage"}
    state -->|Fix needed| repair["Run the repair loop above<br/>deliver + the listed repair skills"]
    repair --> push
    state -->|Pending| watch["Wait on the watch; attach if needed<br/>watch_pull_request"]
    watch --> yield["End the turn while waiting<br/>deliver hands control to T3"]
    yield --> event["Resume on a PR event<br/>T3 host"]
    event --> refresh
    state -->|Ready| ready["Report newly ready head once<br/>finish; keep the watch"]
    ready --> watch
    state -->|Blocked| blocked["Record blocker and await a decision<br/>deliver checkpoint; keep the watch"]
    blocked --> watch
```

Triage conflicts first, then active review comments, then failing CI. The watch
persists across wakes and pushes, so the waiting loop reuses it. A wake about
green checks still returns through the live-state check; results for an older
commit do not complete the task.

Pending includes running checks, required reviews, and intentional AI-review
holds. Blocked includes a decision needed from you, missing access, or the repair
retry limit. Ready requires all readiness gates for the latest pushed head and
is still an active monitoring state.

The agent reports each newly ready head/state once, then keeps watching for
late suggestions, CI failures, and conflicts. It repeats verification and
required reviews after repairs and pushes the validated update. A green PR is
not the end of the task. Human approvals and merging remain human work.

Maintenance finishes only after a fresh read confirms merged or closed, or you
explicitly stop or hand off the task. Merged and closed-without-merge outcomes
are reported distinctly; closed PRs are not automatically reopened. The agent
records the outcome and stops its watch before terminal handoff. It does not
merge, enable auto-merge, deploy, or change draft status without a separate
explicit request.

The watcher depends on the T3 host remaining available. A laptop that is offline
cannot process events. Skill Git sync does not migrate sessions, credentials,
approvals, or watches. A live task needs an explicit single-owner handoff before
another laptop takes over.

## Checkpoints

State is under `$XDG_STATE_HOME/agent-workflows`, defaulting to
`~/.local/state/agent-workflows`. Each checkout and task have a separate record.
The record contains the plan path/hash, approval reference, phase, history, PR,
and last recorded head. An approved-plan snapshot preserves the reviewed text.

The helper rejects an unapproved implementation transition or an unrecorded plan
edit. It serializes local checkpoint writes and writes files atomically.
The model still owns scope judgement and the authenticity of cited approval.
A checkpoint is not proof that CI ran or an independent reviewer approved.
`ready` remains repairable and monitored. A `complete` command records a freshly
observed merged/closed outcome with the remote PR head and evidence. Terminal
checkpoints reject further mutations; they do not depend on the local checkout
having caught up with the PR.

Project-required plans still go in the project's mandated location and may be
part of a real task PR. The personal workflow definitions and runtime checkpoint
stay outside the application repository.

## Validation

```bash
python3 -m unittest discover -s tests -v
python3 install.py --check
```

Tests exercise approval invalidation, repair transitions, private checkpoint
storage, ready-to-repair transitions, merged/closed outcomes, installer conflicts,
idempotence, uninstall, shell-safe paths, pinned pstack integrity, and safe
upstream imports. Installed deliver links also retain access to bundled pstack
without creating separate top-level pstack skill links. Nested skill discovery
depends on the host.
The V2 suite also exercises model confirmation, content/review freshness,
incident-link routing, endpoint isolation and a fixture PostgreSQL client.
No live production services or Docker containers are started. See
[V2 verification and limitations](docs/deliver-v2-testing.md).
