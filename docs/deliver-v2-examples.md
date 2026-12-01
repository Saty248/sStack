# DeliverV2: three complete examples

These are hypothetical tasks, not claims about production incidents or completed
live agent runs. Models come from each host's observed capabilities. “P” means
the bundled upstream pstack, “C” the actual Columbus checkout and “V2” this
package. All P skill paths start at `skills/deliver/vendor/pstack/`.

The same parent bootstraps V2, applies full poteto-mode, then conducts the
Columbus gate. That mode selects the playbook and supporting skills automatically.
You describe the outcome and provide relevant links; you do not name internal
skills. Models are confirmed before any child. Columbus scope/protected-edit
approvals apply throughout, not just at the end.

## 1. Jam + Sentry bug, kept local

### Your prompt

> Fix the failed submission in <Jam URL>. Here is the related Sentry event:
> <Sentry URL>. Keep the changes local.

### Loop

```mermaid
flowchart TD
    prompt["Bug + Jam/Sentry links; local endpoint"] --> boot["V2: read live Columbus policy<br/>Ask models / effort / concurrency"]
    boot --> evidence["V2: Jam + Sentry readers<br/>Correlate request / UTC time / release"]
    evidence --> profile["V2: visible mandatory bootstrap<br/>Same parent reads full P: poteto-mode + playbook"]
    profile --> diagnose["P: bug-fix / runtime-forensics as relevant<br/>C: investigator + diagnosing-bugs"]
    diagnose --> plan["C: canonical plan + Test Plan"]
    plan --> approve{"User approves scope"}
    approve -->|Revise| plan
    approve -->|Approve| build["P: delegated bug-fix; V2: work receipts<br/>C: regression / module rules / verify"]
    build --> author["P: no-comments + proof<br/>C: author checks + real scenario"]
    author --> review["Fresh C reviewers outside mode workers<br/>Adversarial + complexity; security if required"]
    review --> gate{"V2 + C final gate"}
    gate -->|Finding / missing proof| repair["Record finding + plan amendment<br/>P: repair; new checks + new reviewers"]
    repair -->|Within scope| build
    repair -->|Material scope change| approve
    gate -->|Pass| done["Local complete + handoff<br/>Diff + evidence + limitations"]
```

### What runs and why

1. V2 reads the actual checkout policy and asks for the role map. You might use
   one available model across ordinary roles, keeping optional panels disabled.
   Fresh execution contexts still matter when models are shared.
2. `skills/jam/SKILL.md` reads the supplied recording's details, network,
   console and relevant timeline evidence. `skills/sentry/SKILL.md` reads the
   exact issue/event, stack and release. The parent checks request/trace IDs,
   time, environment and release before treating them as one incident.
3. `skills/deliver-v2/scripts/checkpoint.py bootstrap --playbook bug-fix` displays
   the execution sources and derives confirmed routes
   and task context. The parent reads the full mode through
   `references/poteto-execution.md`, then selects P's
   `skills/poteto-mode/playbooks/bug-fix.md` and relevant forensics.
4. C's `.agents/repository-investigator.md` and
   `.agents/skills/diagnosing-bugs/SKILL.md` supply project evidence and
   diagnosis. P's `skills/swarm/SKILL.md` can split caller/state questions;
   those source readers use the confirmed investigator.
5. C's `.agents/skills/plan/SKILL.md` owns the one plan and Test Plan.
   After approval, the implementer demonstrates the cheap regression where
   available, fixes the root cause and follows project TDD/module requirements.
   `.agents/skills/verify/SKILL.md` selects actual checks. Maven uses the
   host scheduler; its absence blocks Maven-dependent proof.
6. Full-mode triggers apply. P's `skills/no-comments/SKILL.md` runs scoped
   author cleanup on the implementer model, preserving mandatory material.
   The verifier drives the original request behavior. Author checks and any
   accepted cleanup finish before the canonical review artifact is frozen.
7. C's `.ai/specs/engineering-review-policy.md` selects fresh reviewers and
   the required tier. Their project reports are copied unchanged. Interrogate,
   if justified and configured, adds challenges without replacing them.

Suppose the fresh reviewer finds a second input that still fails. V2 records
the finding; the parent amends the plan and re-enters the mode for repair.
After resolving it, new command evidence and new required reviewers must pass.
Material new scope needs approval. V2 uses `next` throughout, then
`local-complete` and `handoff`. Outstanding runnable checks or reviews do not
require another finish prompt. A genuine blocker is recorded with its evidence.

A mismatched Jam/Sentry release is reported. Coolify/DB readers activate only if
their evidence is relevant and authorized. This prompt does not authorize
posting comments, changing issue status, opening a PR or deploying.

## 2. Retry-safe, multi-replica feature with a PR

### Your prompt

> Add retry-safe background processing for this existing Columbus operation,
> support multiple replicas, and open a PR.

### Loop

```mermaid
flowchart TD
    prompt["Feature + requested PR"] --> boot["V2: confirm model map<br/>Read C workflow + scope"]
    boot --> mode["Same parent: full P poteto-mode<br/>Feature + architect; Arena if warranted"]
    mode --> plan["C: plan + owning spec + design criteria<br/>Failure / retry / concurrency Test Plan"]
    plan --> approval{"User approves"}
    approval -->|Revise| plan
    approval -->|Approve| build["P: implement approved units<br/>C: TDD + verify + module / migration rules"]
    build --> proof["Verifier: real retry/crash behavior<br/>P: no-comments + justified extra proofs"]
    proof --> review["Fresh C adversarial / complexity<br/>Separate security at required tier"]
    review --> gate{"C packet + V2 evidence gate"}
    gate -->|Race found| repair["Amend plan; P: repair<br/>Resolve finding; renew checks + reviews"]
    repair -->|Within scope| build
    repair -->|Material change| approval
    gate -->|Pass + E2E impact| pr["C: create-pr checked wrapper<br/>Parent immediately links in T3"]
    pr --> remote{"Current CI / reviews / head / base"}
    remote -->|Valid feedback or conflict| repair
    remote -->|Pending| watch["Parent T3 PR events + end turn"]
    watch -->|Event| remote
    remote -->|Ready| ready["Report readiness<br/>No implicit merge or deployment"]
```

### What runs and why

1. V2 confirms models, effort and concurrency. P's
   `skills/poteto-mode/playbooks/feature.md` drives the work. No incident
   connectors are queried just because they are installed.
2. C's plan, codebase-design criteria and owning specs establish boundaries.
   P's `skills/architect/SKILL.md` shapes types, ownership and transitions.
   `skills/arena/SKILL.md` can compare meaningful designs within that same
   phase, with confirmed candidates and a cross-vendor judge. Without those
   choices it cannot silently invent a panel.
3. Once scope is approved, the mode implements verifiable units using C's
   workflow, TDD and module rules. P's shared-state/idempotency principles guide
   concurrency. Swarm workers use implementer for edits and verifier for behavior;
   the generic upstream worker default never erases the selected map.
4. Proof covers retry, crash recovery, duplicate effects and multiple replicas.
   `skills/blast-radius/SKILL.md` can test caller assumptions. A costly invariant
   may justify `skills/statechart/SKILL.md` or formal verification in approved
   scope. State bounds, tool availability and model/code correspondence remain
   explicit; a model is not proof of all implementation behavior.
5. After author checks and mode cleanup, fresh C reviewers inspect the actual
   final artifact. Suppose one finds duplicate processing after a crash.
   Neither a clean Arena judgment nor the author's security self-check overrides
   that finding. Amend, repair through the mode, resolve, rerun and re-review.
6. C's `.agents/skills/create-pr/SKILL.md`, its checked wrapper and live template
   own the final packet and publication. V2 also requires E2E impact for a PR
   endpoint. Upstream ready/draft/body defaults do not override Columbus.
7. The parent immediately links the created/pushed PR to T3, reads live expected
   checks/reviews and handles requested maintenance through T3 events. It does
   not start a second upstream watcher or ask for Kody.

CI or review feedback re-enters the same loop before another checked push.
Human approvals, merge and deployment keep their own authorization requirements.
Ready means the required current state passed, not that the PR was merged.

## 3. Slow API with runtime logs and a read-only database

### Your prompt

> This Columbus listing API is slow: <Sentry trace URL>. Investigate Coolify
> logs and the database using my read-only connection. Improve it locally.

### Loop

```mermaid
flowchart TD
    prompt["Slow API + trace; local improvement"] --> boot["V2: confirmed models + live C rules"]
    boot --> readers["V2: Sentry trace + bounded Coolify logs<br/>Read-only DB schema / stats / EXPLAIN"]
    readers --> mode["Same parent: full P poteto-mode<br/>Trace/runtime forensics + perf-issue"]
    mode --> limiter["Identify actual limiter<br/>C: diagnosis + persistence/design rules"]
    limiter --> plan["C: plan + correctness cases<br/>Approved workload / environment / claim"]
    plan --> approve{"User approves"}
    approve -->|Revise| plan
    approve -->|Approve| change["P: scoped optimization<br/>C: implementation + verify"]
    change --> measure["Verifier: original behavior + fair measurement<br/>P: benchmark-checklist"]
    measure --> supported{"Required evidence available?"}
    supported -->|No| blocked["Report missing proof / narrow claim<br/>No privilege escalation or production load test"]
    supported -->|Yes| review["Fresh C scaling / correctness review<br/>Security at required tier"]
    review --> gate{"Final gate"}
    gate -->|Finding| repair["Amend; P: repair<br/>New measurement / checks / reviewers"]
    repair --> change
    repair -->|Material scope change| approve
    gate -->|Pass| done["Local complete<br/>Measured conditions + limitations"]
```

### What runs and why

1. V2 confirms model choices before children. `skills/sentry/SKILL.md` reads
   the supplied trace. `skills/coolify-logs/SKILL.md` reads only relevant
   app/environment logs. Tokens go through secure host intake; the reader needs
   scoped Read + Read sensitive data plus any configured Access authentication,
   not deployment privileges.
2. `skills/digitalocean-db-readonly/SKILL.md` uses the supplied restricted
   PostgreSQL user, verified TLS, bounded reads and read-only transactions.
   Schema/statistics and non-executing EXPLAIN can inform a query hypothesis.
   EXPLAIN does not measure elapsed query time. Missing access is reported;
   the investigation does not grant itself more rights.
3. Through full mode, the parent selects
   `skills/poteto-mode/playbooks/trace-forensics.md`,
   `runtime-forensics.md` or `perf-issue.md` according to evidence. It separates
   query execution, repeated calls, serialization and external waits using
   actual evidence. P's `skills/how/SKILL.md` can clarify ownership.
4. C's canonical plan defines correctness cases, intended performance claim,
   test workload and environment. JPA, migration and module rules come from C.
   Any schema migration follows project review requirements; the read-only
   production connector never executes it.
5. The approved implementation runs C's selected checks and the real scenario.
   P's `skills/benchmark-checklist/SKILL.md` requires completed useful work,
   error counts, fair inputs, limiter explanation and repeatability. Measurements
   run in the approved local/test environment. There is no implied production
   benchmark authorization and no invented speedup.
6. Required missing statistics or a behavior harness blocks the dependent claim.
   If the existing evidence supports a narrower outcome, amend the plan and get
   any required approval rather than marking unavailable proof as passed.
7. Fresh C reviewers examine final correctness, scaling and security as required.
   Findings return through mode repair and renewed evidence. The local result
   states observed conditions and limitations, without promising every
   production request will be faster.

## Exact contracts and individual use

- [Full-mode adapter](../skills/deliver-v2/references/poteto-execution.md):
  precedence, worker kickoff, host hooks and canonical review boundary.
- [Model map](../skills/deliver-v2/references/models.md):
  each job's provider/model/effort and native/T3 execution.
- [Source catalog](../skills/deliver-v2/references/routing.md):
  all bundled task skills/principles and Columbus ownership.
- [Checkpoint CLI](../skills/deliver-v2/references/evidence.md):
  bootstrap, execution records, next/handoff, approval, command receipts,
  findings, review freshness and endpoints.

Individual readers remain callable, for example `/jam`, `/sentry`,
`/coolify-logs` or `/digitalocean-db-readonly`, with a target and bounded question.
Those calls do not create delivery tasks or authorize PRs/deployments.
