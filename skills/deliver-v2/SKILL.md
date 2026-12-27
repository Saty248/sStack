---
name: deliver-v2
description: "Run Columbus features, fixes, refactors and performance work in poteto-mode under Columbus's plan, review and PR rules, through to a watched PR. Use for new Columbus coding tasks and to continue ones already started. Resume V1 deliver checkpoints with deliver."
---

# DeliverV2

Poteto-mode does the engineering. Columbus decides what must be true before code
is written, reviewed and published. Where they disagree, Columbus wins.

You, the main agent, own the task from start to finish. The plan file, git and
the PR hold all the state. There is no checkpoint, receipt or state directory.

## Endpoint

| Request | Stop after |
| --- | --- |
| A question or explanation | The answer. Change nothing. |
| A plan only | Step 1 |
| Local only, or no PR | Step 5 |
| Anything else that changes code | Step 7: the PR is merged or closed |

Keep going until the endpoint. Stop early only for plan approval, a decision only
the user can make, or a blocker you can name with evidence. A check, proof or
review you can still run is your next step, not a reason to stop. Waiting on a
watched PR or a running delegate is a normal end of turn.

## Before step 1

1. Work in the task's own checkout and keep changes that were already there.
   Fetch origin. New work branches from the base, `origin/dev` unless the user
   names another. An existing PR keeps its base.
2. From that checkout, read the `AGENTS.md` chain and `.ai/workflow/SKILL.md`.
   An old checkout has old rules, so read them again after you branch.
3. Read all of [poteto-mode](../deliver/vendor/pstack/skills/poteto-mode/SKILL.md),
   then the playbook it picks and each skill or principle you apply. Do not run
   Columbus's `implement` skill or a second autopilot on top of it.
4. If the task supplies a Jam, Sentry, Coolify or database target, read
   [incidents](references/incidents.md).

## Where Columbus overrides pstack

| Topic | pstack default | Do this |
| --- | --- | --- |
| External actions | Chat, tickets and any MCP tool, without asking | Reading is fine. Posting, messaging or changing a ticket needs the user's request. Replies on this PR's own review threads are part of the task. |
| Starting code | Proceed when reversible | Wait for the approved plan. `laanc/` edits also need the exact diff confirmed. |
| Lookups | `how`, swarm workers | Start with `repository-investigator`, as root `AGENTS.md` requires |
| Worker's bar | Only what the kickoff states | State the Columbus bar in the kickoff (step 2) |
| Review findings | Only run-proven ones count | Any `BLOCKING` from a Columbus reviewer counts. The run-proven rule applies only inside `interrogate`. |
| `/deslop`, `control-ui`, `control-cli` | Cursor plugins | Use Columbus `code-review`, `ponytail-review` and the plan's test surface. Never say the Cursor command ran. |
| `no-comments` | Deletes almost every comment | Keep `ponytail:` markers and comments a project rule requires |
| Heavy builds | Run directly | `scripts/build_slot.sh -- <command>`. Never wait for free RAM. |
| Updating a branch | Rebase, `--force-with-lease` | Merge the base. Force-push is blocked. |
| Commits | `wip:` on pause | The push hook rejects WIP, fixup and squash subjects |
| Opening a PR | `gh pr create`, early, own template | `create-pr` after review, with its wrapper and body |
| Watching and merging | Watch scripts; agent may merge | T3 watch. Never merge, enable auto-merge, change draft status or deploy unless asked. |
| Notes and logs | `/tmp`, `decisions.tsv` | The plan file |
| Models | pstack's list | The table under Models |

## Cursor to your tool

pstack is written for Cursor. Keep each skill's method and swap the tool:

| pstack says | Codex | Claude Code | T3, when needed |
| --- | --- | --- | --- |
| `Task`, `generalPurpose` | `spawn_agent`, without this chat's history | `Agent` | `delegate_task` for another provider, other settings or a separate checkout |
| `environment: "cloud"`, `run_in_background` | Native agent, then wait | Foreground `Agent` | `delegate_task`; `isolation: "worktree"` for its own checkout |
| `poteto-agent`, `comment-sicko` | Ordinary agent, told to read the role file | Same | Same |
| Todo list | `update_plan` | Its task list | |
| `AskQuestion` | Ask in chat | `AskUserQuestion` | |
| `/loop` | | | PR watch, or `schedule_task` if the user asked for one |
| `agent-transcripts` | `~/.codex/sessions` | `~/.claude/projects` | Thread search |

- The role files are [poteto-agent](../deliver/vendor/pstack/agents/poteto-agent.md)
  and [comment-sicko](../deliver/vendor/pstack/agents/comment-sicko.md). Ignore the
  model and background settings at the top of them.
- A pstack skill name means the copy in
  [pstack's skills folder](../deliver/vendor/pstack/skills/). A global skill can have
  the same name, as `architect` does. Do not use that one. A Columbus skill name
  means the checkout's `.agents/skills/`, for the same reason: `ponytail-review`
  also exists globally.
- Stay within the host's limit on parallel agents. Drop a panel seat you cannot
  fill and say so. Never call a single-vendor panel mixed.
- If a step has no equivalent here, say so. Never report it as done.

## Steps

### 1. Plan

Investigate, then write `.ai/specs/plan-<task>.md` with the Columbus `plan`
skill. Name the behavior proof you will run and the endpoint. Show the user the
plan and wait. Approval already given for this scope counts. When the endpoint is
step 7, say that approving the plan also approves opening the PR, so `create-pr`
does not need to ask again. Record it under the title as
`Approved: <date>, <scope>, <endpoint>`, so a later session can see it.

If scope, files or approach change later, add a dated `## Amendments` entry
before more code. Ask again only when the scope itself changes.

### 2. Build

Follow the playbook. It delegates code-writing to a worker; docs-only work needs
none. Start each worker's kickoff with:

```text
Read <absolute poteto-mode folder>/worker.md before anything else.
Full mode: <absolute path to poteto-mode SKILL.md>
Goal: <the user's goal>
Task: <files, data shape, what done looks like>
Bar: the approved plan at <path>, the AGENTS.md chain for these files, and <the
checks this worker must pass>. Do not push, open a PR or start a watch.
```

Read the diff yourself. The worker's summary is not evidence.

### 3. Prove

Run the behavior proof from the plan on the real surface, and the checks
Columbus `verify` selects for the risk. Compiling is not proof. For a bug, show
the reproduction failing before the fix and passing after it. Write the commands
and results in the plan's `## Verification Results`.

Builds can wait a long time for the build slot. Keep one resumable session, check
it now and then, and answer the user in between. Do not loop on the same status
command: Columbus blocks the eighth identical call in a row.

### 4. Clean up

Run the Columbus author checks and pstack `no-comments` over the diff. Update the
owning spec if behavior changed, and bring the plan in line with the final code.
Rerun the proof if the cleanup changed code.
Commit on the task's branch. The reviewers should see finished code.

### 5. Review

Classify with `scripts/review-gate.sh <base>` and follow
`.ai/specs/engineering-review-policy.md` for that tier. Start each required
reviewer fresh through the project's own launcher. Give it only the range, tier,
floor and top callers: no `worker.md`, no poteto-mode, no author notes. Copy the
reports unchanged into `## Review packet`, with the reviewed range and patch-id.

If your agent tool has no way to name a launcher, start a fresh agent without this
chat's history and tell it: "Follow `.agents/adversarial-reviewer.md`. Do not edit
files." Do the same with `.agents/security-reviewer.md`. A reviewer that fails or
never reports is not a pass: start another, or name the blocker.

Collect every report before you fix anything, then fix the blocking findings
together: amend the plan, repeat steps 2 to 4 for the fix, and get new
reviewers. When two fixes built on the same assumption fail, apply
`principle-attack-the-premise` before a third. If the third fails too, bring what
you know to the user. You cannot accept a blocking risk yourself.

`interrogate` is an optional extra for a contested or risky design. It never
replaces a required reviewer.

### 6. Publish

Follow Columbus `create-pr` through its wrapper, including the evidence its
approval policy asks for. Step 5's reports are its review step, so do not run the
reviewers twice. The push runs the hook checks, so do not rehearse them. Then read
[PR operations](references/pr-operations.md): link the PR as the next call, and
watch it.

### 7. Maintain

Handle each wake as PR operations describes. The task ends when a fresh read
shows the PR merged or closed, or the user stops it.

## When evidence goes stale

Evidence belongs to the change, not to the tip of the base branch. Commit, then
take the change's id. It leaves out the plan, which you edit to record results, and
three shared files that most PRs touch:

```bash
git diff origin/<base>...HEAD -- . ':(exclude).ai/specs/plan-*.md' \
  ':(exclude)docs/staging-release' ':(exclude)coverage-baseline.json' \
  ':(exclude)*/translate.properties' | git patch-id --verbatim
```

If you edit one of those shared files yourself after review, say so in the PR body.

| What happened | Redo |
| --- | --- |
| The base moved, or you merged it, and the id is the same | Nothing. If the base changed code this change calls, rerun the affected checks. |
| The id changed after you merged the base | See which files differ. Judge them by the rows below. |
| Code changed | The proof and checks it affects |
| Production code changed after review, or a `BLOCKING` finding was fixed | Also the required reviewers, on the new range |
| Tests, docs or formatting changed after review | Say so in the PR body |

The live policy wins when it asks for more. Above 50 changed paths, any range
change restarts the review.

## Models

These are the user's standing choices. A choice made for the task wins.

| Job | Model | Effort |
| --- | --- | --- |
| Implementation, comment cleanup | Luna | low |
| Adversarial, security, interrogate | Luna | medium |
| Repository lookups | The project launcher's | The launcher's |
| Anything else | This chat's model | This chat's |

- Find the exact model and provider with the host's own tools. If Luna is not
  available, say so and ask. Never swap it silently. If two providers offer it, use
  this chat's.
- If a project launcher fixes a reviewer's effort, use the launcher's and name it
  in the report. That is not a blocker. Without a launcher, use this table.
- Arena needs candidate models and a judge from another vendor. Ask before you
  run one.
- Follow the host's rules for native agents and `delegate_task`. A re-review is
  always a new agent. Check that it can see the change, including anything not
  committed. Children never publish or watch.

## Resume

Read the plan, `git log` and `git status` against the base, and the PR if there is
one. Continue from the first unfinished step. Do not redo finished work or ask
for an approval the plan already records. Ignore old files under
`~/.local/state/agent-workflows-v2`; nothing reads them now.
