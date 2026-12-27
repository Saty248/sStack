# DeliverV2 for Columbus

DeliverV2 takes a Columbus task from request to a watched PR. pstack's
poteto-mode does the engineering. Columbus's own rules decide the plan, checks,
reviews and publishing, and they win when the two disagree.

It is instructions only: one [skill](skills/deliver-v2/SKILL.md) and two short
references. It has no scripts, checkpoint or state directory. The plan file, git
and the PR hold the state, so any session can resume a task from them.

## Use it

Install as described in the [main README](README.md#install-on-ubuntu), start a
fresh provider session in a Columbus checkout, then describe the task:

> Fix the failed request in this Jam: `<Jam URL>`. Here is the related Sentry
> event: `<Sentry URL>`.

Use `/deliver-v2` or `$deliver-v2` to select it by name. A code change ends in a PR
unless you ask for a plan only, local only, or just an answer.

## What happens

```mermaid
flowchart LR
    plan["1 Plan"] --> ok{"You approve"}
    ok --> build["2 Build"] --> prove["3 Prove"] --> clean["4 Clean up"] --> review["5 Review"]
    review -->|Blocking finding| build
    review -->|Clean| publish["6 Publish"] --> maintain["7 Maintain"]
    maintain -->|Conflict, comment or CI failure| build
    maintain -->|Merged or closed| done["Done"]
```

| Step | Method | Rules |
| --- | --- | --- |
| Plan | poteto playbook, architect when needed | Columbus `plan`, your approval |
| Build | poteto worker | `AGENTS.md` chain, module rules |
| Prove | The real behavior, not only a compile | Columbus `verify` |
| Clean up | `no-comments` | Columbus `code-review`, `ponytail-review` |
| Review | Fresh agents with no author history | Columbus review policy, by tier |
| Publish | | Columbus `create-pr` and its wrapper |
| Maintain | T3 link and watch | Live branch rules and CI |

You approve the plan once. The agent never approves or merges. Columbus's bot can
merge a PR into `dev` by itself once its checks and human approvals pass.

Evidence is tied to the change through its `git patch-id`. Other people merging to
`dev` does not make it stale unless the merge touches the same lines. Changing the
code does. The
[skill](skills/deliver-v2/SKILL.md#when-evidence-goes-stale) has the full table.

## Change its behavior

| To change | Edit |
| --- | --- |
| Your model and effort choices | [Models](skills/deliver-v2/SKILL.md#models) |
| Which side wins a conflict | [Overrides](skills/deliver-v2/SKILL.md#where-columbus-overrides-pstack) |
| How pstack's Cursor steps run in Codex, Claude or T3 | [Cursor to your tool](skills/deliver-v2/SKILL.md#cursor-to-your-tool) |
| PR watching, comments and Cursor's review | [PR operations](skills/deliver-v2/references/pr-operations.md) |
| Jam, Sentry, Coolify and database evidence | [Incidents](skills/deliver-v2/references/incidents.md) |

Checks, tiers and report formats belong to Columbus. Change them there.

The evidence readers need their own connections. See [jam](skills/jam/SKILL.md),
[sentry](skills/sentry/SKILL.md),
[Coolify](skills/coolify-logs/references/connection.md) and
[PostgreSQL](skills/digitalocean-db-readonly/references/connection.md).

## Limits

These are instructions, so a model can still skip a step. The gates that cannot be
skipped are Columbus's hooks, required CI checks and human approvals.

Older versions kept checkpoints in `~/.local/state/agent-workflows-v2`. Nothing
reads them now. The original [`/deliver`](skills/deliver/SKILL.md) keeps its own
checkpoints and is unchanged.
