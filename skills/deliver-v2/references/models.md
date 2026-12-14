# Model selection and host execution

## Confirm the run before starting agents

Read pstack's [setup-pstack](../../deliver/vendor/pstack/skills/setup-pstack/SKILL.md)
for its model-selection method. V2 adapts that method to the current host. It
does not execute upstream setup, copy Cursor model slugs or rewrite global rules.

Enumerate models and supported effort from the current host's capabilities. In
T3, call `orchestrator_capabilities` before the first `delegate_task` as required
by the host. The parent's native tool can supply native choices. The parent chat
model and a Codex CLI default are separate facts; do not infer one from the other.

Use the user’s persistent preferences: implementation and author cleanup use available Luna at low effort; adversarial, Interrogate and security reviews use available Luna at medium effort. Apply explicit per-task overrides. Discover the exact available model and provider; never silently substitute if unavailable. For unspecified roles, ask through a host question tool or a concise chat question. Offer:

- Reuse the displayed saved map, when present.
- One available model for all ordinary roles.
- A custom map, including optional panel entries.

Show investigator, implementer/author-cleanup, verifier, adversarial reviewer,
security reviewer, optional Arena candidates/cross-judge and Interrogate panel.
Include provider, exact model, supported effort, reasoning budget and concurrency.
The budget labels are `small`, `medium` and `large`; use medium/high/xhigh as
initial effort suggestions when available. Explicit per-role choices prevail.
The helper validates actual selected effort; the budget label is not a billing cap.
This adapter supports low, medium, high and xhigh. Offer the intersection with
the observed model's efforts. Report other requested levels as an adapter gap
instead of silently lowering them.

Wait for any necessary answer before starting the affected child. Explicit choices and persistent preferences satisfy the question. On resume reuse the confirmed map unless the user changes it or a model is unavailable. Do not ask for the same answered choice again.

## Files recorded by the parent

The parent writes an observed catalog and the user's selection outside Columbus.
The following values illustrate the schema. Replace them with observed models;
`example-provider` and `observed-model` are not deployable model identifiers.

```json
{
  "parent_provider": "example-provider",
  "max_parallel": 4,
  "models": [
    {"provider": "example-provider", "model": "observed-model", "efforts": ["medium", "high", "xhigh"]}
  ]
}
```

The selection repeats the chosen object for roles that share a model:

```json
{
  "budget": "medium",
  "max_parallel": 2,
  "roles": {
    "investigator": [{"provider": "example-provider", "model": "observed-model", "effort": "high"}],
    "implementer": [{"provider": "example-provider", "model": "observed-model", "effort": "high"}],
    "verifier": [{"provider": "example-provider", "model": "observed-model", "effort": "high"}],
    "adversarial": [{"provider": "example-provider", "model": "observed-model", "effort": "high"}],
    "security": [{"provider": "example-provider", "model": "observed-model", "effort": "high"}],
    "arena_candidates": [],
    "arena_judge": [],
    "interrogate": []
  }
}
```

Every ordinary role has one choice. Each Interrogate or Arena candidate entry
represents an agent when that method is actually needed. Arena candidates need
at least two entries and one judge from a provider other than the parent's.
Do not present models from one vendor as a multi-vendor panel. Configure optional
panels only when available and authorized. Their counts do not override the
maximum simultaneous workers; queue work to stay within observed capacity.

Record the answer with checkpoint `models`, then visibly read `bootstrap` for the
selected playbook. Before a child launch, run
`agent-ready` with its role, provider and model. An investigator or Arena design
candidate can run before implementation approval. Coding/verifying/review roles
also require the approved scope. If a selected model becomes unavailable, stop
that dependent work and ask for a new selection; do not substitute silently.

The helper validates the provided catalog, not the host's entitlement database.
The parent must obtain it from actual capabilities, not invent a permissive list.

## Full-mode role binding

Run full `bootstrap` after confirmation and whenever context or policy must be
reloaded. Use `bootstrap --incremental` for a scope/base/model refresh only
when full instructions remain in the current model context and policy is
unchanged. Optional `profile` is derived context, not a second configuration
store. The same parent reads the full mode and selects its playbook. These
bindings override upstream role defaults, automatic effort adjustments and
fallback chains, including those inside routed skills:

| Actual job | Confirmed role |
| --- | --- |
| Investigation, source reading, read-only design, judgment/prose research | `investigator` |
| Implementation, mechanical edits, author cleanup, Comment Sicko | `implementer` |
| Driving task behavior and independent verification | `verifier` |
| Arena design candidates and cross-vendor judge | `arena_candidates`, `arena_judge` |
| Interrogate executable challenge panel | `interrogate` |
| Canonical fresh adversarial and complexity/debt/scaling reports | `adversarial` |
| Separate canonical fresh security report | `security` |

Swarm is a coordination method, not a model role. Assign its workers by their
actual job. Do not send verification to the implementer because upstream calls
both “swarm workers”. Keep each selected effort fixed until the user changes it.
An unconfigured optional panel remains disabled; ask for its models if the task
later requires it. Do not rewrite global pstack model rules for this run.

Canonical reviewers receive their Columbus role and permitted minimal briefing,
without worker.md, poteto-mode or author history. They can use the same selected
model as another role while still being separate fresh executions. No execution
worker or Comment Sicko report substitutes for that project review.

Register actual implementation/cleanup/verifier kickoffs with `work-start` and
record their unchanged reports with `work`. The completion gate requires those
execution records as well as the independent project reports. Model confirmation
does not authorize skipping the selected playbook's delegation requirements.

## Host execution

Apply the [full-mode adapter](poteto-execution.md). V1's leaf-skill adapter is
retained for V1 tasks. Read Swarm/Arena/Interrogate when the mode selects them.

- Use native foreground agents for the same provider and inherited settings when
  the host supports them. Required fresh reviewers must start without author history.
- Use T3 `delegate_task` for another provider, user-selected settings, background
  work or host-managed worktree isolation. Discover its current schema. Put
  supported settings in `target.options`. Pass the actual task base for dependent work.
- Do not create a child's checkout in the shell or its task prompt. Verify an
  isolated reviewer sees the complete intended artifact, including uncommitted
  task changes. An isolated clean checkout without those changes is insufficient.
- Every new delegated review/recheck starts a new delegate. Do not send a follow-up
  message to reuse an old reviewer as a fresh review. Fix small findings in the parent.
- Follow a delegate's returned `next`; do not poll a running task. Cancel work
  the user reduces or the coordinator replaces. No top-level threads for subagents.

One parent writes the checkpoint, reconciles findings, integrates worker results,
publishes when requested and owns the PR watch. Pass only bounded redacted
evidence to workers. For investigators provide problem evidence and relevant
entry points; for implementers provide the approved scope, contracts and likely
files; for verifiers provide expected behavior, test plan and environment. These
are starting points, not limits on independent inspection. Specify the actual
checkout and immutable comparison base in each brief; verify both before review.
Canonical reviewers receive only the briefing allowed by current Columbus
policy, without author conclusions. Ask for concise findings with evidence and
reuse current reports while their artifact and policy remain unchanged. Read-only
review roles do not receive production credentials.
