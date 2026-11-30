# DeliverV2 examples

These walkthroughs describe hypothetical tasks. They do not claim that a
particular production bug exists or that an external service was queried.
Model names come from each run's observed capabilities.

## A linked bug, kept local

Start in the Columbus checkout:

> Fix the failed submission in `<Jam URL>`. Here is the related Sentry event:
> `<Sentry URL>`. Keep the changes local.

V2 asks for models/effort/concurrency before starting children. You can confirm
one model across ordinary roles and leave optional panels unconfigured. A separate
fresh context still matters even when the same model fills several roles.

The parent reads Jam details and the relevant network/console/timeline evidence.
It reads the exact Sentry event, stack, release and request/trace identifiers.
It checks whether the links actually match. A different release or request is
reported, not silently combined into a root-cause story.

If runtime evidence is useful, V2 selects Coolify logs for the matching app and
environment. Missing credentials use secure input. If the reported condition
depends on database state, it requests the restricted DB connection and runs a
focused read. An unavailable optional source does not stop independent source
investigation. Required missing evidence remains a blocker.

Columbus repository investigation and diagnosing-bugs establish the actual
failure path. Swarm can split questions such as caller ownership and state
handling. The parent checks cited paths and reconciles the answers.

The canonical plan includes exact scope, files, regression evidence and risks.
You approve it. The implementer observes the regression fail, fixes the cause
and runs the selected `verify` checks plus the original behavior scenario.
Owning docs are updated when behavior changes.

The calculated Columbus tier chooses the independent reviews. The adversarial
agent also reports complexity/debt/scaling; a separate security agent joins when
required. Interrogate is additional executable challenge coverage if justified
and configured, not a replacement for either reviewer.

Suppose review finds an alternate input that still fails. The parent records
the finding, adds an amendment, fixes it, records the disposition, reruns checks
and launches new required reviewers. Old receipts cannot establish completion
for the changed code. The final local gate records `local-complete`.

You receive the local diff, test/proof results, review dispositions and limitations.
No PR, deployment, Jam comment or Sentry mutation follows from this prompt.

## A slow API and read-only database evidence

> This Columbus listing API is slow: `<Sentry trace URL>`. Investigate Coolify
> logs and the database using my read-only connection. Improve it locally.

After model confirmation, V2 correlates the trace's request, environment and
release with bounded runtime logs. It checks the real schema and permitted
statistics using the reader. A non-executing EXPLAIN describes the relevant
query plan. It does not establish elapsed execution time.

Pstack trace/runtime-forensics and measurement principles help identify the
limiter. The parent distinguishes database execution, payload size, repeated
queries and external waits using actual evidence. Missing statistics access is
reported instead of escalating the role.

A consequential tradeoff can use Columbus design criteria with Arena candidates
and a cross-vendor judge. If no such decision exists, the task can use the direct
cause/fix path. The approved plan defines the performance budget, correctness
cases, test workload and measurement environment.

The implementation follows module and persistence rules. A migration, if needed,
uses Columbus migration guidance and the corresponding review floor. The
read-only incident connector never executes that migration against production.

Verification preserves correctness and tests the original behavior. Pstack's
benchmark-checklist requires explaining the limiter, confirming completed work,
checking errors, comparing fairly and reporting repeatable measurements. Load
measurement runs in a suitable local/test environment, not automatically on prod.

Fresh reviewers assess the final change, scaling and relevant security risks.
The local result reports measured conditions and limits, not an unsupported
claim that every production request is now faster.

## Retry-safe feature and requested PR

> Add retry-safe background processing for this existing Columbus operation,
> support multiple replicas, and open a PR.

V2 confirms the role map before children. It investigates module ownership,
shared state and existing processing patterns. No Jam/Sentry/Coolify/DB read is
performed merely because those connectors exist.

Columbus owns the plan, scaling policy and module boundaries. Pstack architect
can propose the types/state transitions; Arena can compare meaningful designs
within that same design phase. If a costly invariant justifies formal work,
statechart or a verification skill can model it within approved scope and
available tooling. The result must state bounds and code correspondence.

After approval, independent slices can implement non-conflicting work. Shared
writers are separated or integrated by the parent. TDD and project checks prove
the happy path, edge cases and retry/failure behavior. Feature completion
includes the owning spec and the evidence required by the live workflow.

Suppose the adversarial reviewer identifies duplicate processing after a crash.
The blocking finding enters the same amendment/fix/check/new-review loop. A
security report, author self-check or clean Arena judge cannot override it.

Once final checks/reviews/E2E impact and the packet pass, Columbus create-pr's
checked wrapper publishes the branch. The parent immediately links the PR to
T3 and records its URL. It reads live expected checks, reviews, threads and head.

If the requested maintenance is waiting, T3's PR watch resumes the parent on
events. A valid CI/comment/conflict repair repeats the same verification and
fresh-review requirements before pushing. Ready remains monitored. Human
approvals, merging and deployment retain their separate authorization rules.

## Individual skills

You can still request one evidence reader without a pipeline:

> /jam Inspect `<Jam URL>` and explain the recorded failure. Do not change code.

> /sentry Inspect `<Sentry issue URL>` for the specified release and time window.

> /coolify-logs Read the relevant dev runtime logs for this resource and incident.

> /digitalocean-db-readonly Check the relevant state using my restricted connection.

Those requests do not create delivery tasks or authorize PRs/deployments. They
retain their own scope and credential prerequisites.
