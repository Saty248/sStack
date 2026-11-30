# pstack integration

Read this before starting agents. The unmodified upstream pack is at
`../vendor/pstack/` relative to this reference. Resolve the loaded deliver skill's
real path first, so global symlinks, another clone, and another machine work.
The source commit and file hashes are in `../vendor/pstack-source.json`.

## Choose the upstream procedure

- Independent investigations, implementation slices, or required reviewer
  launches: [swarm](../vendor/pstack/skills/swarm/SKILL.md).
- Competing solutions worth comparing before selecting a design:
  [arena](../vendor/pstack/skills/arena/SKILL.md).
- Additional executable attempts to break a change or design:
  [interrogate](../vendor/pstack/skills/interrogate/SKILL.md).

Read the selected skill and follow its phases, selection rules, and aggregation.
Resolve its named skills inside the same vendored pack, not a same-named global
skill. Follow its references only as needed. References to poteto-mode's model
or reasoning rules are configuration guidance, not an invocation of its whole
mode or its playbooks. A small task may need only its required investigator or
reviewers; do not manufacture parallel implementation work.

## Translate the host, preserve the procedure

Upstream speaks Cursor. Apply these translations when running through deliver:

| Upstream | This installation |
| --- | --- |
| `Task`, `generalPurpose`, or `poteto-agent` | Available native agent or T3 delegate; use the current host's schema and the delegation section of [T3 lifecycle](t3.md). |
| Todo list | Current host's plan tool, or a written phase list if absent. |
| `environment: cloud`, per-candidate worktree | Host-managed isolated checkout via `delegate_task` with `isolation: worktree`; pass the task's actual base. Do not create child worktrees in the shell. |
| `cloud_base_branch` | The equivalent supported checkout/base setting. Include the reviewed head and working-tree changes in the artifact the worker inspects. |
| `run_in_background` | The current host's supported execution and completion mechanism. A background task uses T3 delegation. Follow returned `next`; do not poll a running delegate. |
| Cursor model slug or `~/.cursor/rules/pstack-models.mdc` | Honor explicit user settings and an applicable host model configuration. With no configured choice, inherit the parent for ordinary workers. Discover supported providers/options before T3 delegation; do not send Cursor slugs blindly. |

An unavailable requested model/provider is a limitation to report, not permission
to substitute a vendor. For an optional cross-vendor panel, report unavailable
seats and apply the upstream minimum; never present same-vendor reviewers as a
diverse panel. A missing mandatory project reviewer blocks the gate even when
an optional upstream step would allow proceeding with fewer workers.

## Columbus review and ownership boundaries

Columbus policy determines which reviews are mandatory and their canonical agent
prompts. Swarm supplies coordination, not a replacement reviewer brief. Start
required reviewers fresh without the author's conversation history; pass only
the range, tier, floor, and callers allowed by current project policy. Put the
canonical project role and this adapter in launch instructions, not an author
narrative. Verify that their isolated artifact includes the exact code reviewed,
including uncommitted changes when the project review range requires them.

Copy required reviewers' reports unchanged into the project packet. Aggregation
may add a separate summary, but cannot filter policy, security, complexity, debt,
or scaling findings using interrogate's executable-finding criterion. An optional
interrogate pass does not replace those reviews. Follow project repair and
re-review requirements for the final scope.

Do not load upstream poteto-mode, worker.md, PR-opening, babysitting, shipping,
or automation playbooks as a second task coordinator. If an explicitly selected
upstream helper requires worker.md, its kickoff must explicitly override the
conflicting defaults: project approval gates, mandatory-rule blockers, reviewer
context/report contracts, PR template and wrapper, draft/merge authorization,
and host tool rules remain authoritative. Do not load worker.md for a mandatory
Columbus reviewer in place of its canonical project role.

The parent owns scope approval, checkpoint updates, validated integration,
publication, and the T3 PR watch. Ordinary workers return their assigned artifact
and evidence; they do not independently publish or watch PRs. Project and host
rules override upstream autonomy, model fallback, and external-action defaults.

## Refresh

From the agent-workflows clone, check the current bundle with:

```bash
python3 skills/deliver/scripts/pstack.py --check
```

To import an explicitly selected full upstream commit:

```bash
python3 skills/deliver/scripts/pstack.py --ref <full-commit-sha>
```

The importer preserves upstream file contents and executable bits, refreshes the
manifest, and refuses to replace a locally modified bundle. It stages a download
before replacement. Inspect the resulting diff, especially changes in the three
entry skills, their dependencies, worker defaults, scripts, and model rules.
Run the repository tests and `python3 install.py --check` afterward. Importing
does not run upstream scripts, hooks, setup, or automations. Existing global
links see the refreshed bundle; new sessions load the revised instructions.
