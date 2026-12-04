# Remote Maven execution implementation plan

Status: implementation deployed on `159.195.4.223` and user-level routing installed.
Live recovery and resource-containment tests passed. Full Columbus verification
passed with 8,201 tests, zero failures or errors, and 19 skips. Results are
recorded in the [deployment validation report](remote-maven-validation.md).
T3 Connect has now been enabled and the per-chat callback registered. Automatic
VPS delivery passed after adding an application user-agent accepted by the relay.
The real round trip is verified: a test finished after the setup turn ended and
its webhook resumed a new agent run without a manual prompt.

Created: 2026-12-02. Updated: 2026-12-04.

Audience: the developer implementing sStack changes, the VPS administrator, and the agents using Deliver or DeliverV2.

## Contents

- [Objective](#1-objective) and [confirmed decisions](#2-confirmed-decisions).
- [Current evidence](#3-current-repository-evidence) and [architecture](#4-architecture).
- [Global Maven routing](#5-external-maven-routing) and [snapshot identity](#6-snapshot-and-result-identity).
- [Queue lifecycle](#7-durable-queue-and-execution-lifecycle) and [VPS resource limits](#8-resource-containment-on-the-vps).
- [SSH and artifacts](#9-ssh-protocol-artifacts-and-access) and [T3 continuation](#10-observation-and-automatic-t3-continuation).
- [Delivery integration](#11-deliver-deliverv2-and-pstack-integration) and [proposed files](#12-proposed-file-changes-in-sstack).
- [Implementation phases](#13-dependency-ordered-implementation) and [acceptance tests](#14-test-and-acceptance-matrix).
- [Three examples](#15-examples), [rollout](#16-rollout-and-calibration), [recovery](#17-failure-handling-and-rollback), and [completion criteria](#18-completion-criteria-and-handoff).

## 1. Objective

Run Columbus Maven compilation, focused tests, full tests, and verification on a dedicated 32 GB VPS. Keep code editing, source formatting, review, and delivery coordination on the agent's T3 machine.

Multiple agents and manual terminal sessions submit immutable workspace snapshots to one persistent queue. The VPS runs one job at a time. Agents observe actual results and continue the repair or delivery loop automatically.

Keep the implementation in sStack and user-level or host-level configuration. Do not change Columbus files, its Maven wrapper, its Git hooks, its Git configuration, its CI, or its required review and coverage policy.

## 2. Confirmed decisions

These decisions came from the design interview.

| Decision | Agreed behavior |
| --- | --- |
| VPS role | Dedicated build VPS. No application, database, or agent workload shares its intended build capacity. |
| Build input | Current workspace snapshots, including relevant uncommitted and untracked files. A GitHub push is not required. |
| Build concurrency | One active job across all participating agents and users. |
| Queue order | FIFO by accepted submission. A newer revision replaces an older waiting revision of the same task and check. Running jobs finish. |
| Initial memory budget | Combined Maven and test-container hard cap of approximately 75% of actual guest RAM. Calibrate with a representative verification run. |
| T3 disconnect | Accepted jobs continue. Reconnect using the same job ID. |
| VPS restart | Waiting jobs survive. An interrupted active job requires an explicit retry after cleanup. |
| Columbus changes | None. Use sStack and external configuration. |
| Execution scope | Maven compile, test, verify, and focused test checks run remotely. Source-editing formatting stays local. Non-Maven checks retain existing behavior. |
| Agent continuation | Completion, failure, and timeout wake the originating T3 chat through its registered callback. Successful-build resumption has a verified live round trip; notification delivery never reruns Maven. |
| Source changes produced by tests | Return a patch. The agent reviews and applies it deliberately, then obtains fresh verification. |
| Queue timeout | Six hours, configurable. |
| Active build timeout | Ninety minutes, configurable and subject to calibration. Queue time is separate. |
| Routing scope | All registered Columbus checkouts and worktrees for the configured account, including manual terminal commands. |
| Remote failure | Return an explicit failure. Do not fall back to local Maven checks. |

Implementation choices below are recommendations, rather than separately approved product requirements. Validate them during implementation and record any material change to the agreed behavior.

## 3. Current repository evidence

The original investigation inspected sStack commit `5b4ecdee77bec17bbebe8f2fa825ddceff63642f`. This plan was refreshed against `b775745117943c1d1ea4cdb226d0610d2d2fc984` on 2026-12-04.

That newer commit retired the temporary pre-push-only verification override. Columbus's current `verify` skill owns check selection and precommit verification. The original Git hooks remain required. Remote execution changes where those commands run; it does not remove a required verification phase or introduce a passing-result cache.

The initial Columbus reference inspected was `03ef81cd38e4d8103c47d01d247e890b3e4e5db6` on `dev`. Implementation refreshed this to `192cbb60b0e6f916abb45d1d608466c4787e694c`. The user's Columbus checkout remained untouched. Live verification uses a disposable source export of the refreshed reference, outside that checkout.

| Existing component | Verified behavior | Implication |
| --- | --- | --- |
| [Admission queue](../maven_scheduler/queue.py) | In-memory FIFO and one ordinary active build. Emergency overrides can overlap builds. | Reuse ordinary admission. The remote service must not expose overrides. Add durable remote job storage separately. |
| [Socket server](../maven_scheduler/server.py) | Unix socket with authenticated local peers. Disconnect cancels a waiting build or terminates an active build. | An agent's SSH connection cannot own the scheduler connection. A persistent VPS worker must own it. |
| [Coordinator](../maven_scheduler/coordinator.py) | Admission remains held until the build cgroup is verified empty. Uncertain cleanup blocks admission. | Preserve this rule and extend cleanup checks to owned test containers. |
| [Scheduler client](../maven_scheduler/client.py) | Forwards working directory, argv, environment, nice value, umask, and standard streams. Publishes bounded progress when requested. | Reuse its contained execution, but build a separate remote submission and observation interface. |
| [Scheduler installer](../packaging/install_scheduler.py) | Copies trusted files. Refuses replacement. Does not start or enable the service. | Remote installation needs its own reviewed upgrade and activation procedure. A Git pull does not update installed services. |
| [Shell integration](../packaging/shell-integration.sh) | Shell functions wrap `mvn` and the helper `mvnw`. Explicit `./mvnw` bypasses the functions. | Shell functions alone do not cover Columbus hooks. |
| [DeliverV2 checkpoint](../skills/deliver-v2/scripts/checkpoint.py) | Tracks source-bound evidence, runs commands, and exposes safe progress. | Add remote provenance and reconnectable job state without weakening existing evidence or review gates. |
| [Columbus delivery profile](../skills/deliver/references/columbus.md) | The current project's `verify` skill owns check selection and precommit checks. Publication follows its checked wrapper and actual hooks. | Route required Maven commands from both verification and hooks remotely. Preserve every current project gate. |

The current Columbus pre-push hook selects checks from actual pushed ref ranges. Its Maven calls include:

- Standalone `dronescout-app` tests through `mvn -B -Dsentry.skip=true test`.
- Root reactor compilation through `./mvnw compile` with its existing module selection.
- Root reactor verification through `./mvnw verify` with its existing selectors and failure flags.

The hook also runs applicable non-Maven checks. Preserve all those branches and their exit behavior.

Columbus's wrapper starts the downloaded Maven launcher directly. The inspected Maven 3.9.12 shell launcher reads `~/.mavenrc` before it starts Java. This provides the external interception point for both launch forms.

Relevant primary sources:

- [Columbus pre-push hook at the inspected revision](https://github.com/SkyTradeLinks/drones_columbus/blob/03ef81cd38e4d8103c47d01d247e890b3e4e5db6/.husky/pre-push).
- [Apache Maven 3.9.12 launcher](https://github.com/apache/maven/blob/maven-3.9.12/apache-maven/src/bin/mvn).
- [Apache Maven Wrapper behavior](https://maven.apache.org/tools/wrapper/).
- [Maven lifecycle](https://maven.apache.org/guides/introduction/introduction-to-the-lifecycle.html).
- [systemd resource controls](https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html).
- [Testcontainers configuration and cleanup](https://java.testcontainers.org/features/configuration/).

## 4. Architecture

Use a small Python remote runner around the existing scheduler. Use SQLite for the durable queue and an SSH transport for authenticated submission and artifact access. Do not add Redis, Celery, Kubernetes, or a separate CI platform for this single-worker deployment.

```mermaid
flowchart TD
    A[Agent or manual terminal] --> B[Existing Columbus Maven command or Git hook]
    B --> C[User-level .mavenrc bridge]
    C --> D{Command classification}
    D -->|Source formatting| E[Run original local formatter]
    D -->|Supported check| F[Capture immutable snapshot and command]
    D -->|Unsupported combination| U[Explain blocker and stop]
    F --> G[Authenticated SSH submission]
    G --> H[(SQLite queue and snapshot store)]
    H --> I[One persistent VPS worker]
    I --> J[Existing scheduler: ordinary admission]
    J --> K[Remote Maven and owned test containers]
    K --> L[Collect reports and source changes]
    L --> M[Verify process and container cleanup]
    M --> N[(Durable result and notification outbox)]
    N --> O[Reconnectable local observer]
    N --> P[T3 completion callback]
    O --> Q[Original hook receives actual result]
    P --> R[Agent fetches result and checks source identity]
    R -->|Failure| S[Fix code and submit a new snapshot]
    S --> F
    R -->|Source patch| T[Review and apply patch, then recheck]
    T --> F
    R -->|Current source passes| V[Continue existing delivery gates]
```

### 4.1 T3 machine responsibilities

The local machine owns the editable workspace, original Git process, formatting, review, and publication. Its bridge captures source and submits jobs. Its observer retrieves logs and results without owning the remote build lifecycle.

The bridge must support both a synchronous interface for existing shell commands and a detached interface for managed T3 work. A synchronous observer can reconnect after transport failure. An accepted build continues when that observer disappears.

### 4.2 VPS responsibilities

The VPS owns accepted jobs, the single worker, execution, time limits, cleanup, reports, and durable result storage. A client connection is never the source of truth for whether a job exists or passed.

Keep one queue in the new remote service. Submit only the selected active job to the existing local scheduler. This avoids two independent backlogs with different timeout and supersession policies.

The worker's scheduler connection stays on the VPS. A T3 disconnect does not close it. If the worker dies, the existing scheduler's disconnect behavior terminates its build. Recovery then records the job as interrupted and verifies cleanup.

### 4.3 Supported deployment

Support one build VPS, one durable database, one active worker, and multiple authenticated clients. Enforce the single worker with an operating-system lock in addition to service configuration.

This is a development build service. It does not change Columbus's application scaling design or replace GitHub required checks.

## 5. External Maven routing

### 5.1 User-level installation

Install a small managed block in `~/.mavenrc`. The block sources a sStack-owned bridge file outside every Columbus checkout. Preserve existing user content and maintain an exact rollback record.

Proposed local locations:

| Path | Purpose |
| --- | --- |
| `~/.config/sstack/remote-maven.json` | Registered repository identity, SSH destination, toolchain profile, and local defaults. |
| `~/.local/share/sstack/remote-maven/mavenrc.sh` | Managed POSIX shell bridge. |
| `~/.local/bin/sstack-maven` | Proposed client and diagnostic entry point. |
| `~/.local/state/sstack/remote-maven/` | Private job associations, progress, and downloaded result manifests. |

Do not change Columbus's `.git/config`, `core.hooksPath`, tracked files, wrapper, or `.husky` files. Do not install a Git-hook proxy or modify cached Maven distributions.

The current tool shell did not have bare `mvn` on its PATH. Setup must provide or discover a supported external Maven launcher so the unchanged scout hook can resolve `mvn`.

### 5.2 Repository and worktree recognition

Recognize the registered Columbus repository through canonical Git repository identity and its registered common directory. Discover linked worktrees through Git. Handle ordinary clones through the normalized allowed origin URL and explicit registration.

Do not activate solely because a directory is named `drones_columbus`. Do not follow an arbitrary symlink outside the registered source root. Cover nested module working directories and paths containing spaces.

Keep other repositories on their existing Maven behavior. Use a separate worker execution identity to prevent the bridge from forwarding a remote build back to itself.

### 5.3 Command rules

| Invocation | Required behavior |
| --- | --- |
| `mvn test`, `./mvnw test`, focused test selectors | Execute remotely with the original effective arguments. |
| `mvn compile`, `./mvnw compile`, `./mvnw verify` | Execute remotely with the original module selection, profiles, properties, and failure flags. |
| `./mvnw spotless:apply` | Execute locally because it edits source. |
| A supported read-only formatting check | Classify explicitly in the command policy. Do not guess whether it edits source. |
| Mixed source-editing and verification goals | Reject with instructions to run formatting separately. Do not split a Maven invocation silently. |
| Unknown goals or external path requirements | Return a capability blocker until supported explicitly. |
| Maven outside registered Columbus repositories | Preserve existing behavior. |
| Remote service unavailable | Fail the check with the job ID if one was accepted. Do not execute the check locally. |

Preserve argv boundaries without shell evaluation. Preserve the relative working directory, supported launcher version, effective `MAVEN_ARGS`, `.mvn/maven.config`, `.mvn/jvm.config`, and applicable test configuration.

Do not forward the entire local environment. Map approved build variables and path-valued options deliberately. Provision Maven repository credentials and test credentials on the VPS through named profiles. Reject unmapped local settings files or absolute paths that the remote build cannot access.

Retain existing nice and umask behavior where applicable. Do not copy the local `JAVA_HOME`, `HOME`, or Maven cache path into the VPS environment.

### 5.4 Launcher limitations

This bridge supports inspected standard Maven shell launchers. `MAVEN_SKIP_RC`, a different home directory, embedded Maven, direct Java startup, `mvnd`, or another launcher can bypass it.

Setup must prove that bare `mvn`, explicit `./mvnw`, and the actual hook path enter the bridge before local build Java starts. Record the launcher version and checksum. Revalidate after a wrapper or launcher change.

Deliver and DeliverV2 must reject check receipts without remote provenance when this profile is active. The bridge is an integration mechanism, not a security boundary against a user deliberately bypassing it.

## 6. Snapshot and result identity

### 6.1 Snapshot contents

Capture tracked files and relevant unignored untracked files, including deletions, executable modes, `.mvn` configuration, and approved internal symlinks. Exclude generated outputs, dependency directories, private environment files, credentials, sockets, and local runtime state.

Do not upload the local `.git` directory or user Maven settings wholesale. During discovery, identify any Maven plugin that requires Git metadata. Add only the required sanitized metadata through an explicit contract. Do not invent commit history or mislabel a synthetic snapshot as a real commit.

Reject unresolved index conflicts, unsupported submodules, escaping symlinks, device files, path traversal, and unsupported external build inputs. Preserve existing Columbus symlinks that remain inside the captured source root.

Materialize and hash the actual uploaded bytes. Compare the captured manifest with the local source after capture. If source changed, retry capture a bounded number of times or report that the workspace is still changing.

### 6.2 Manifest

Record these fields in a versioned manifest:

- Repository identity, workspace identity, originating task ID, and client request ID.
- Original HEAD and base references as provenance, with a clear dirty-workspace indicator.
- File paths, modes, file hashes, deletions, and an aggregate snapshot digest.
- Working directory relative to the source root.
- Original launcher identity, argv, approved environment profile, and toolchain profile.
- Command digest and configuration digest.
- Optional T3 environment, project, thread, and checkpoint associations.

Keep private arguments and environment data out of public queue summaries. Store only the data needed to reproduce and diagnose the job, with owner-restricted permissions.

### 6.3 Evidence validity

A successful result applies to the tested snapshot, command, toolchain, and configuration. It does not approve later code edits or a different test selection.

The existing V2 identity also tracks plan and review policy. Keep source identity and delivery-policy identity distinct. An update to the plan's execution notes must not pretend the remote build tested new source.

A partially staged workspace is not the same as its staged tree. Report exactly which worktree snapshot ran. Publication evidence must match the committed source being delivered. Require a clean tracked source state or an explicit source comparison before accepting that evidence for publication.

### 6.4 Changes produced during execution

Extract the snapshot into a private per-job workspace. Record a second source manifest after Maven finishes. Collect a reviewable patch for tracked source changes and a separate manifest for generated artifacts.

If Maven exits successfully but changes source, report `source_changes_required`. Keep the actual exit code and reports, but do not satisfy the final delivery check.

The agent reviews the patch, checks whether the local source still matches its base, applies accepted changes, and submits a fresh snapshot. A conflicting or stale patch requires reconciliation. Never overwrite local files automatically.

## 7. Durable queue and execution lifecycle

### 7.1 Persistence model

Use SQLite on a local VPS filesystem with transactions, foreign keys, and tested durability settings. Avoid a network-mounted database file.

Proposed records:

| Record | Required data |
| --- | --- |
| `jobs` | Job ID, authenticated owner, request ID, task/check identity, snapshot digest, state, FIFO sequence, timestamps, queue deadline, runtime limit, and outcome. |
| `snapshots` | Digest, manifest, durable storage path, size, and reference count. |
| `attempts` | Attempt ID, scheduler request ID, worker identity, containment identity, start time, end time, and cleanup status. |
| `artifacts` | Job ID, safe artifact name, content hash, byte size, and storage location. |
| `events` | Monotonic per-job event sequence and bounded state changes. |
| `notifications` | Completion event ID, callback association, delivery state, and retry metadata. |

Use a unique authenticated-owner and client-request-ID constraint. A retry after a lost submission response returns the original job. It must not start a duplicate build.

Distinct command invocations receive distinct request IDs, even when their source and arguments match. Request idempotency handles transport retries. It does not authorize skipping a required verification phase or substituting an earlier pass for an actual hook run.

### 7.2 State machine

```mermaid
stateDiagram-v2
    [*] --> Uploading
    Uploading --> Queued: Complete snapshot verified and acceptance committed
    Uploading --> Rejected: Invalid or incomplete input
    Queued --> Preparing: Atomic claim by single worker
    Queued --> Superseded: Newer waiting revision replaces it
    Queued --> Cancelled: Explicit cancellation
    Queued --> QueueTimedOut: Six-hour deadline expires
    Preparing --> Running: Scheduler admits and starts the job
    Preparing --> Cleaning: Launch failure or cancellation
    Running --> Cleaning: Exit, explicit cancellation, or runtime timeout
    Preparing --> Interrupted: Worker or host interruption
    Running --> Interrupted: Worker or host interruption
    Cleaning --> Passed: Exit zero, unchanged source, complete result, verified cleanup
    Cleaning --> SourceChangesRequired: Successful execution changed source
    Cleaning --> Failed: Maven or infrastructure failure
    Cleaning --> Cancelled: Explicit cancellation completed
    Cleaning --> RuntimeTimedOut: Runtime deadline reached
    Cleaning --> CleanupBlocked: Cleanup cannot be verified
    Interrupted --> CleanupBlocked: Recovery cannot establish cleanup
```

`Uploading` is not an accepted queue job. Acknowledge acceptance only after the snapshot and queue transaction are durable. Incomplete uploads can be removed after a bounded expiry.

Keep the execution outcome and cleanup outcome separately. A test failure does not become a pass because cleanup succeeded. An exit-zero process does not become a completed pass if result collection or cleanup is uncertain.

### 7.3 FIFO and supersession

Assign the queue sequence in the acceptance transaction. Claim one eligible job atomically.

Supersession requires the same owner, repository, durable task identity, and check identity. Replace only a waiting older revision. Mark it `superseded`, preserve its audit record, and notify any observer.

Put the replacement at its new acceptance position. Do not let repeated revisions move ahead of other waiting jobs. Do not replace a focused test with a full verification request or delete a separate required check.

Managed T3 jobs use their task identity automatically. A manual invocation without a stable task association remains a distinct job. Do not guess task identity from a branch name and accidentally discard another command.

### 7.4 Time limits and cancellation

Start the six-hour queue deadline at durable acceptance. Apply the ninety-minute runtime limit to the active execution phase. Bound preparation and cleanup separately so a hung upload, image pull, or cleanup cannot hold the queue indefinitely without a visible state.

Use persisted UTC deadlines across restarts and monotonic clocks for active elapsed-time measurement. Clock changes must not extend deadlines indefinitely.

Cancel waiting jobs transactionally. For an active cancellation or runtime timeout, request graceful termination, escalate after a configured grace period, and verify the process subtree and owned containers are gone.

A local observer's Ctrl-C detaches from an accepted job and prints its identity. Cancellation is an explicit job action. Document this difference from the existing host-local scheduler client.

### 7.5 Recovery

On worker or service restart:

1. Obtain the single-worker lock and close new admissions during reconciliation.
2. Load accepted queue records and reconcile active attempts with actual cgroups and owned Docker resources.
3. Stop or account for any surviving resources from interrupted attempts.
4. Mark interrupted active attempts explicitly. Do not retry them automatically.
5. Resume queued work only after cleanup is proven.
6. Resume pending completion notifications independently of build execution.

Never infer cleanup from a missing PID. If containment ownership is uncertain, keep the queue blocked and expose the exact recovery state.

## 8. Resource containment on the VPS

### 8.1 Initial policy

Read actual guest `MemTotal` and effective ancestor limits. Do not assume the provider's marketed 32 GB equals 32 GiB of usable memory.

Set an initial combined build hard limit near 75% of actual RAM. Set a lower throttling threshold, initially around 70%, then calibrate. Keep the queue API, SQLite, SSH, and notification control process outside the constrained build subtree.

Use fixed observed memory for the initial deployment. Do not carry over the existing dynamic-memory estimate or its old assumed 8 GiB build demand as a measured fact.

### 8.2 Combined Maven and Docker limit

The target topology is:

```text
Host
  Control services
    SSH
    remote-maven.service: queue, status, results, notification outbox
  Capped build slice
    maven-scheduler.service: existing coordinator and Maven descendants
    Dedicated Docker daemon for this build service
    All test-container scopes created by that daemon
```

Use a dedicated Docker endpoint for the build service. Configure its default container cgroup parent under the capped build slice. Keep its daemon and actual container processes inside that aggregate budget.

Do not assume that placing `dockerd` under a slice also places its containers there. Inspect the actual cgroup membership and effective limits for Maven, PostgreSQL or PostGIS, Redis, and the resource reaper during a real test.

Preserve Testcontainers' existing lifecycle and resource reaper. Do not start an extra Compose database for tests that already own their containers. After execution, account for all resources owned by the job and block admission if ownership or cleanup is uncertain.

Do not prune the host globally or stop unrelated services. A dedicated build host reduces interference but does not justify deleting resources without ownership evidence.

### 8.3 Scheduler compatibility

Keep ordinary scheduler admission and its fail-closed cleanup behavior. Do not expose `--override` through the remote protocol or add participants that can bypass the intended single-worker route.

Configure the scheduler's queue wait so it cannot expire before the remote job's remaining wait allowance. Report both remote queue state and local resource-admission state.

The current scheduler's optional CPU checks reject finite CPU quotas. Do not combine those checks with a new finite quota without implementing and testing that compatibility. Start with memory admission, preserved nice values, and the dedicated-host topology. Measure CPU and I/O during calibration.

Bound process counts, disk usage, uploads, and stored artifacts through explicit configuration. Keep Maven cache and reusable Docker images, but do not reuse a previous job's `target` directory or mutable test database.

## 9. SSH protocol, artifacts, and access

Use a dedicated submission identity. Send structured requests through SSH standard input to a fixed server entry point. Do not interpolate argv, paths, or JSON into remote shell command strings.

Expose only versioned operations such as submit, status, events, logs, result, and cancel. Authorize each operation against the authenticated principal and job owner. Validate all paths and enforce bounded request, upload, and response sizes.

The queue service and build execution account have separate responsibilities. Run repository code as the build account, never as the privileged scheduler or queue administrator. Treat Docker access according to its actual privileges. Do not claim that a Docker-enabled build account is a security sandbox for hostile code.

Collect artifacts by safe relative names. Include full private Maven logs, Surefire and Failsafe XML, JaCoCo results, a source patch when needed, a toolchain manifest, and resource measurements.

A missing artifact contract is an infrastructure failure or an explicitly reported omission. Missing expected test reports or zero selected tests must not silently satisfy an expected behavior proof. Preserve legitimate repository flags such as `failIfNoTests=false` without claiming those flags prove tests ran.

Snapshot exclusions and private configuration must keep SSH keys, T3 callback URLs, user environment files, Maven credentials, and production credentials out of submitted source and public status.

Proposed operational defaults need configuration and tests. Start with fourteen-day result retention and explicit disk limits after checking the VPS disk capacity. Never remove active snapshots, referenced evidence, or callback-undelivered records during routine expiry.

## 10. Observation and automatic T3 continuation

### 10.1 Live status

Publish bounded status containing job ID, state, queue position, wait reason, elapsed time, runtime allowance, last heartbeat, and artifact availability.

Keep status reads independent of long-running execution locks. A queued or silent Maven process must not prevent status responses.

Use a local private progress file or equivalent structured channel for DeliverV2. The original hook tails verification output, so ordinary stdout and stderr cannot be the only progress channel. Emit direct terminal progress when a controlling terminal is available, without mixing status into test reports.

Distinguish a responsive queue with a waiting job, a running job with no new Maven output, an unavailable observer connection, and a failed or unresponsive service. Never report all four as a generic hang.

### 10.2 Callback contract

For managed T3 jobs, register a webhook task bound to the originating chat through T3's supported scheduling interface. Use per-task authentication and deduplication. Store callback credentials outside snapshots and logs.

Persist a completion event in the same transaction as the final job result. Deliver callbacks through a durable outbox. Retry notification delivery with bounded backoff without rerunning Maven.

The callback carries job and event identifiers. Treat its payload as untrusted data. The resumed agent fetches the result over the authenticated remote channel and validates the current source and checkpoint association before acting.

Duplicate events must be harmless. Events for obsolete snapshots can update the audit record but cannot approve the current source. A superseded waiting job must not trigger an unnecessary repair loop.

If T3 is offline, keep the result and pending notification. T3 Connect remote access and a successful callback round trip are prerequisites for claiming automatic continuation is configured.

Manual terminal jobs without a T3 association still run remotely and expose the same job interface. They do not wake an unrelated chat.

### 10.3 Existing push processes

Preserve the original hook and Git push process while its remote observer waits. Record whether that local command remains active.

On a completion callback, first check the existing local process and receipt. Do not start a second push or PR creation because the first command is still waiting or its result has not been collected.

If the local process was lost, reuse the remote result only when source and command identity still match. Resume publication through the existing checked wrapper. Do not fabricate a successful pre-push result.

## 11. Deliver, DeliverV2, and pstack integration

Keep poteto-mode as the agent orchestration layer. The remote runner changes execution location and observation, not reviewer ownership or model selection.

Preserve the confirmed-model prompt, agent concurrency budget, approved scope, full mode and playbook bootstrap, work receipts, behavior proof, independent Columbus reviews, finish gate, checked PR wrapper, and T3 PR watch.

Update both Deliver versions to select the configured remote execution profile automatically for Columbus checks. Do not require the user to mention a remote-runner skill in every prompt.

Keep the current Columbus `verify` skill responsible for selecting checks and follow its precommit requirements. Route its supported Maven invocations remotely, including checks run before publication. Do not restore the retired personal pre-push-only override through this plan, a result-reuse rule, or a checkpoint key.

For DeliverV2:

1. Record the remote job association before waiting.
2. Keep a pending receipt while a job is queued or running.
3. Record the source, command, toolchain, result, and artifact identities when it finishes.
4. Reject stale results, infrastructure failures, source-changing results, and missing required artifacts.
5. Keep other required work moving while waiting when it is independent of the build result.
6. Resume the normal repair or delivery phase after an authenticated completion event.

Keep `check:verify` for the required current verification evidence when initializing a normal V2 run. Link the underlying remote jobs and artifacts to the applicable command receipts. Pass the required local gate before publication, then use the existing checked wrapper and actual hooks. Record the observed wrapper and hook outcome separately where the current procedure requires it. Neither a generic remote `verify` pass nor a hook receipt substitutes for another mandatory gate.

Keep GitHub CI, coverage gates, reviewer independence, PR linking, and PR watch behavior unchanged. Do not edit the vendored pstack skill files to implement remote builds.

## 12. Proposed file changes in sStack

The following new paths are proposed. They do not exist as implemented components at the time of this plan.

| Path | Change |
| --- | --- |
| `remote_maven/config.py` | Typed configuration validation, project registration, path mapping, and toolchain profiles. |
| `remote_maven/snapshot.py` | Source capture, manifest identity, safe extraction, and post-build source comparison. |
| `remote_maven/protocol.py` | Bounded versioned request and result schemas. |
| `remote_maven/store.py` | SQLite transactions, idempotency, FIFO sequence, supersession, events, and recovery records. |
| `remote_maven/service.py` | Submission, authorization, status, artifacts, and cancellation control. |
| `remote_maven/worker.py` | Single-worker claim, existing scheduler invocation, time limits, and result finalization. |
| `remote_maven/runtime.py` | Build slice and dedicated Docker endpoint checks, resource accounting, and cleanup verification. |
| `remote_maven/client.py` | SSH client, reconnectable observation, terminal result mapping, and diagnostics. |
| `remote_maven/notify.py` | Durable notification outbox and delivery retry. |
| `remote_maven/bridge.py` | Goal classification, effective invocation capture, and launcher support checks. |
| `packaging/remote-maven/mavenrc.sh` | Thin POSIX bridge sourced by the managed user startup block. |
| `packaging/remote-maven/sstack-maven` | Client executable entry point. |
| `packaging/remote-maven/remote-maven.service` | Queue and control service outside the build memory cap. |
| `packaging/remote-maven/sstack-builds.slice` | Aggregate Maven and container resource budget. |
| `packaging/remote-maven/remote-maven-docker.service` | Dedicated build Docker endpoint and container-parent configuration. |
| `packaging/remote-maven/install_client.py` | Idempotent user installation, startup-block backup, diagnostics, and rollback. |
| `packaging/remote-maven/install_server.py` | Staging, trusted host installation, configuration validation, upgrade, and removal. |
| `packaging/remote-maven/client.template.json` | External user configuration example. |
| `packaging/remote-maven/server.template.json` | External VPS configuration example. |
| `tests/test_remote_maven_*.py` | Behavior tests for the contracts in this plan. Split by component and integration level. |
| `docs/remote-maven-setup.md` | Client and VPS setup procedure. |
| `docs/remote-maven-operations.md` | Observation, recovery, upgrades, retention, and rollback. |
| `docs/remote-maven-examples.md` | Agent, terminal, queue, and publication examples. |

Modify these existing paths only as needed:

| Existing path | Intended update |
| --- | --- |
| `maven_scheduler/client.py` and related scheduler components | Minimal compatibility needed for durable worker observation and verified runtime integration. Preserve existing local semantics. |
| `skills/deliver-v2/scripts/checkpoint.py` | Remote job associations, structured progress, result provenance, and source validation. Extract supporting code if needed rather than enlarging the command module indefinitely. |
| `skills/deliver-v2/SKILL.md` and relevant references | Automatic remote routing, pending-work continuation, and failure handling. |
| `skills/deliver/SKILL.md` and relevant references | The same execution policy and real pre-push evidence for V1. |
| `skills/deliver/references/columbus.md` | Explain the external bridge while preserving current project verification, precommit, and publication rules. |
| `README.md` and `README-deliver-v2.md` | Link setup and operational behavior. |
| `DEPENDENCIES.md` and installer checks | Document SSH, Python, systemd, Docker, supported Maven, and optional T3 callback requirements. Keep global skill installation separate from privileged host setup. |

Do not add a new generic skill unless implementation demonstrates that a separate command interface needs one. The runner is a reusable tool. Deliver can invoke it automatically.

## 13. Dependency-ordered implementation

Each phase must leave a reviewable result and passing focused checks. Do not declare the pipeline complete until the live acceptance gates pass.

| Phase | Objective and implementation | Dependencies | Required proof |
| --- | --- | --- | --- |
| 0. Refresh evidence | Inspect current sStack, current Columbus verification policy, hook and wrapper through read-only source access, target VPS OS, actual RAM, CPU, disk, systemd, cgroup v2, Docker, JDK, SSH, and T3 callback capabilities. Record supported versions. | None | Written inventory distinguishes observed facts, assumptions, and unavailable access. Columbus files and Git configuration remain untouched. |
| 1. Define contracts | Implement versioned configuration, request, snapshot, result, state, and error schemas. Define supported Maven goals and file policies. | Phase 0 | Invalid requests and incompatible versions fail explicitly. Original argv and profiles survive serialization. |
| 2. Implement durable queue | Add SQLite storage, request idempotency, FIFO claims, task/check supersession, cancellation, deadlines, and recovery metadata. | Phase 1 | Concurrent producers cannot create two active claims. Lost acknowledgments do not duplicate jobs. Queued records survive restart. |
| 3. Implement snapshots | Capture actual workspace bytes, safe upload/extraction, source digests, dirty-state provenance, and post-build patches. | Phase 1 | Dirty and untracked code reaches the intended workspace. Mutating files, traversal, escaping links, and stale patches are handled correctly. |
| 4. Add SSH service and client | Implement authenticated operations, bounded transfers, job observation, artifact retrieval, and reconnect behavior. | Phases 2 and 3 | Disconnect after acceptance preserves one job. Another connection retrieves its status, logs, and result. |
| 5. Add contained worker | Connect the persistent VPS worker to ordinary scheduler admission. Add runtime limits, aggregate resource containment, dedicated Docker configuration, and cleanup checks. | Phases 2 through 4 | Real Maven and test containers run inside the aggregate cap. The next job cannot start before verified cleanup. |
| 6. Add global bridge | Install the managed startup block and project registry. Capture both launcher forms. Keep formatting local and reject unsupported mixed invocations. | Phases 1 and 4 through 5 | Unchanged copied Columbus hooks route all three Maven call sites remotely. Other repositories and local formatting retain their behavior. |
| 7. Integrate delivery and progress | Add pending remote receipts, safe status, current-source checks, artifact associations, and preservation of current verification and hook evidence in both Deliver versions. | Phases 4 through 6 | A stale or unrelated remote pass cannot satisfy the gate. Required verification cannot be replaced by hook-only evidence. Queued status remains visible while hook output is tailed. |
| 8. Add T3 completion | Configure supported task webhooks, authentication, outbox delivery, deduplication, original-chat binding, and resume instructions. | Phases 2, 4, and 7 | A finished build wakes the original chat once for effective processing. The agent fetches the actual result and continues without another user prompt. |
| 9. Finish packaging and docs | Add staged installers, diagnostics, upgrades, rollback, operator guides, and examples. | Phases 5 through 8 | Temporary-home installation preserves existing startup content. Removal deletes only owned files. Global skill links and upstream pstack checks still pass. |
| 10. Run live acceptance | Rehearse multiple clients and a real Columbus snapshot on the dedicated VPS. Calibrate the memory and time policy. Test a real failure/repair/resubmission loop. | Phases 0 through 9 | All acceptance criteria below have actual evidence. No skipped privileged test is described as a passed deployment test. |

Do not silently substitute a different model when live agent testing needs user-selected roles. Record or reconfirm the applicable model and concurrency choice at that point.

### 13.1 Implementation checklist

Deployment evidence and qualifications are recorded in the [validation report](remote-maven-validation.md).

- [x] Phase 0: Refresh repository and VPS evidence, including current verification policy.
- [x] Phase 1: Define versioned configuration, invocation, snapshot, and result contracts.
- [x] Phase 2: Implement the persistent queue and recovery transitions.
- [x] Phase 3: Implement immutable snapshots and source-change patches.
- [x] Phase 4: Implement authenticated SSH submission and reconnectable observation.
- [x] Phase 5: Prove the worker, scheduler, and test containers share the intended resource limits.
- [x] Phase 6: Prove global routing for both launcher forms and preserve local formatting.
- [x] Phase 7: Integrate Deliver and DeliverV2 without weakening verification or hook gates.
- [x] Phase 8: Prove automatic continuation in the originating T3 chat.
- [x] Phase 9: Finish staged installation, diagnostics, upgrade and rollback procedures, and documentation. User-startup install/uninstall tested; full VPS rollback was not performed.
- [x] Phase 10: Pass live contention, failure/repair, calibration, and recovery tests, including the Phase 8 callback round trip.

Phase 8 was initially deferred when T3 returned no webhook URL. After the user
enabled T3 Connect, a private callback was registered for the originating chat.
A fresh compile notification was accepted from the automatic dispatcher on its
first attempt. Final probe `596a1c12641a4cf5a8e158722b7ce8ff` then finished after
setup run 37 ended and its webhook resumed run 40. The result, saved task/callback
association, current source, test report, and cleanup were verified in that new
run. No manual prompt or Maven rerun was needed.

## 14. Test and acceptance matrix

### 14.1 Local behavior tests

Use cheap fixtures for queue, protocol, source capture, and launcher routing. These tests must observe behavior rather than match implementation text.

| Area | Cases to prove |
| --- | --- |
| Queue | Concurrent submissions, strict single claim, FIFO, owner/task/check isolation, waiting supersession, running-job preservation, queue expiration. |
| Idempotency | Lost response before and after acceptance, duplicate request ID, conflicting payload under the same request ID. |
| Snapshots | Uncommitted edits, deletions, untracked inputs, executable bits, internal symlinks, paths with spaces, capture races, source exclusions, unsafe archives. |
| Commands | `mvn`, explicit `./mvnw`, nested scout cwd, effective `MAVEN_ARGS`, profiles, module selectors, test selectors, Maven configuration, and unsupported paths. |
| Formatting | Original local `spotless:apply` edits the local source. Mixed format-and-build goals fail with a useful explanation. |
| Results | Maven failure, signal, missing required report, source patch, complete unchanged pass, stale source, invalid artifact hash. |
| Observation | Read-only status during a long build, log cursors, quiet tests, disconnect/reconnect, explicit cancel, and progress independent of `tail`. |
| Recovery | Service crash at claim, launch, execution, result commit, and callback delivery boundaries. |
| Notifications | Offline T3, duplicate delivery, stale task association, forged payload, superseded results, and retry without build replay. |
| Installation | Existing startup content, missing launchers, repeated install, incompatible launchers, partial installation, dry-run paths, and exact rollback. |

### 14.2 Privileged VPS tests

Run these on the actual dedicated host or an equivalent controlled staging host:

1. Start three clients concurrently and trace execution intervals. Confirm the active count never exceeds one.
2. Confirm Java and every owned test container share the intended aggregate memory limit.
3. Apply controlled memory pressure inside a disposable fixture. Confirm the build fails within its boundary and SSH and status remain usable.
4. Kill a local observer. Confirm the accepted build continues and can be observed again.
5. Kill the VPS worker. Confirm active work is interrupted, cleanup is checked, waiting jobs survive, and no build is retried automatically.
6. Interrupt a build with a detached descendant and test containers. Confirm the next job waits for all owned resources to stop.
7. Exercise short test-only queue and runtime limits. Confirm correct timeout classification and callback behavior.
8. Restart the service during the notification phase. Confirm the result remains available and only notification delivery resumes.

Never run a host-wide OOM experiment. Scope pressure fixtures under the configured build budget.

### 14.3 Real Columbus proof

Use a disposable snapshot or fixture checkout outside the user's Columbus repository for destructive test changes. Preserve the source checkout and its Git configuration.

- Run representative focused tests, current `verify`-selected Maven checks, and the hook's actual selected Maven verification command.
- Prove the original selectors, module scope, coverage gates, and result semantics remain intact.
- Introduce a known failing test in the disposable input. Confirm the unchanged hook returns failure.
- Repair the test input, submit a new snapshot, and obtain fresh evidence.
- Confirm a real T3 callback resumes the originating task and the agent reacts to the failure and later pass.
- Confirm source-changing test output produces a patch and requires rechecking.
- Confirm remote routing adds no extra blanket build beyond the current project procedure and does not omit required precommit verification or actual hook checks. A transport retry must not execute an accepted job twice.

Do not push a deliberate failing fixture to a production branch or open a PR solely to obtain a test result. Any actual publication rehearsal must have its own explicit endpoint and use the existing checked wrapper.

### 14.4 Existing checks to retain

These commands exist today. Run the checks appropriate to the implementation changes from the sStack repository:

```bash
python3 -m unittest discover -s tests
python3 skills/deliver/scripts/pstack.py --check
python3 install.py --check
```

Run staged installer tests in temporary directories before touching either machine's installed configuration. The existing scheduler's cgroup tests require their documented opt-in environment and host privileges. Report skipped privileged cases separately.

## 15. Examples

The CLI and callback round trip are implemented and verified. The callback arrows
apply to a chat with its own registered binding; synchronous observation and
explicit `wait` retrieve the same durable results.

### 15.1 A focused fix before committing

An agent edits a Java service and its test. It runs local formatting, then invokes its normal focused Maven test command. The global bridge submits the current dirty workspace.

```mermaid
sequenceDiagram
    participant Agent as T3 agent
    participant Bridge as Global bridge
    participant VPS as Build VPS
    Agent->>Bridge: Existing focused Maven test invocation
    Bridge->>VPS: Snapshot A and effective command
    VPS-->>Agent: Accepted job ID and queued/running status
    VPS->>VPS: Execute test and verify cleanup
    VPS-->>Agent: Completion callback and result identity
    Agent->>VPS: Fetch test report and failure evidence
    Agent->>Agent: Fix code and format locally
    Agent->>Bridge: Rerun test for snapshot B
    Bridge->>VPS: New snapshot and new request ID
    VPS-->>Agent: Passing result for B
    Agent->>Agent: Record current proof and continue reviews
```

The pass for A cannot approve B. The agent does not need to push either snapshot to GitHub.

### 15.2 Several agents and a newer queued revision

Task X is running. Task Y and task Z are waiting. Task Z submits a newer revision of the same check.

```mermaid
flowchart LR
    X[Task X: running] --> Y[Task Y: waiting]
    Y --> Z1[Task Z revision 1: superseded]
    Y --> Z2[Task Z revision 2: waiting at new acceptance position]
    Z2 --> Next[Only starts after earlier work and cleanup]
```

The queue retains an audit record for revision 1. Task X continues even if its T3 observer disconnects. A status query remains responsive throughout.

If task Z submits a different check, preserve both required checks. Do not confuse a focused test result with full verification.

### 15.3 The unchanged pre-push hook

The agent completes its source changes, current project verification, reviews, local gate, and PR packet. Required Maven verification runs remotely before publication. The existing checked wrapper then starts its actual `git push`.

The existing hook chooses its checks. For Java work, its compile and verify commands enter the global startup bridge. Each command returns only its own actual remote outcome. Selected scout tests use the same bridge through bare `mvn`.

```mermaid
sequenceDiagram
    participant Wrapper as Existing PR wrapper
    participant Hook as Unchanged pre-push hook
    participant Bridge as Global bridge
    participant VPS as Build VPS
    Wrapper->>Hook: Actual Git push and original ref input
    Hook->>Hook: Protected-target checks and scope selection
    Hook->>Bridge: Original selected Maven command
    Bridge->>VPS: Exact snapshot, cwd, toolchain, and arguments
    VPS-->>Bridge: Logs, reports, cleanup, and real result
    Bridge-->>Hook: Original output and appropriate nonzero or zero status
    alt A required check failed
        Hook-->>Wrapper: Push blocked
    else All selected checks passed
        Hook-->>Wrapper: Push permitted
    end
```

A callback must not start a second wrapper while the first remains active. After a failed check, the agent repairs the cause and repeats the existing publication procedure for the new source.

## 16. Rollout and calibration

1. Implement and validate the service in temporary directories with fixtures.
2. Install the server components in staging paths. Validate trusted ownership and service dependencies before activation.
3. Activate the capped build environment and dedicated Docker endpoint. Verify actual process placement before running Columbus tests.
4. Run one representative snapshot and measure combined host/container memory, execution duration, disk growth, and cleanup.
5. Update the documented memory and runtime settings using that evidence.
6. Install the client and startup bridge for the intended account. Verify both Maven launch forms and local formatting.
7. Prove the T3 callback through an actual round trip to the originating chat.
8. Exercise queue contention, interruption, timeout, and recovery scenarios.
9. Enable normal use only when the evidence supports the complete advertised workflow.

Use separate install, configure, activate, and verify steps. Do not hide privileged service replacement inside the user-level skill installer.

Do not switch an active scheduler's code beneath running builds. Drain or account for active work, preserve durable state, perform the reviewed upgrade, reconcile cleanup, and resume.

## 17. Failure handling and rollback

| Failure | Agent-visible result | Operator or agent response |
| --- | --- | --- |
| SSH fails before acceptance | Submission unavailable, no accepted job | Repair connectivity and retry with the same request ID. |
| Submission response lost | Acceptance unknown | Look up or resubmit the same request ID. Never create a fresh build blindly. |
| Local observer disconnects | Connection unavailable, job ID retained | Reconnect to the same job. Do not rerun Maven. |
| Maven test or coverage fails | Test or verification failure with reports | Fix source and submit a new snapshot. |
| Source changes during tests | Patch required | Review, reconcile, apply, and obtain a fresh result. |
| Queue deadline expires | Queue timeout | Inspect contention or resource admission before an explicit resubmission. |
| Runtime deadline expires | Runtime timeout | Inspect logs and resource measurements. Retry or adjust the limit deliberately. |
| Worker or VPS restarts | Interrupted attempt | Verify cleanup and explicitly retry if needed. Waiting jobs remain queued. |
| Cleanup cannot be proven | Queue blocked with owned-resource evidence | Investigate. Keep new admissions stopped. |
| Callback delivery fails | Completed result with notification pending | Retry notification delivery. Do not rerun the build. |
| Launcher becomes unsupported | Routing capability blocker | Revalidate the launcher or update the bridge. Do not run checks locally automatically. |
| Disk quota reached | Upload or execution infrastructure failure | Apply retention to eligible owned data or increase capacity. Preserve active and referenced evidence. |

Rollback must be deliberate:

1. Stop new submissions and account for active jobs.
2. Drain or explicitly terminate active work and verify owned process/container cleanup.
3. Preserve the database, results, configuration, and pending notifications needed for recovery.
4. Remove only the managed `~/.mavenrc` block and installed files owned by this package.
5. Restore the exact prior startup configuration and disable the remote execution profile explicitly.
6. Disable or remove only the package's VPS units and dedicated runtime resources after verification.

Removing the bridge restores ordinary local Maven behavior. Make that consequence explicit during rollback. An accidental connection failure must never perform this rollback automatically.

## 18. Completion criteria and handoff

The implementation is complete only when:

- All registered Columbus worktrees route supported Maven checks remotely without changing Columbus files or Git configuration.
- Local formatting and non-Maven checks retain their intended behavior.
- Current project verification and precommit requirements remain enforced alongside the actual Git hooks. Remote result reuse cannot restore the retired pre-push-only policy.
- Multiple clients share one durable FIFO queue with correct supersession and one active job.
- Actual Java and test-container resources stay under the measured aggregate budget.
- Accepted jobs survive observer disconnection, and waiting jobs survive service restart.
- Interrupted execution, source patches, timeouts, stale results, and cleanup failures cannot produce a passing delivery receipt.
- The unchanged pre-push hook blocks a known failing remote check and permits a current passing result.
- The originating T3 chat resumes automatically and completes the failure/repair/recheck loop without another prompt.
- Existing project reviews, coverage gates, CI, publication policy, model confirmation, and PR watching remain intact.
- Operators can diagnose, upgrade, drain, recover, and roll back the service using tested documentation.

The handoff should include the source commit, installed package versions, supported launchers, VPS inventory, configuration with secrets removed, test results, callback proof, calibration measurements, and any limitations still requiring an explicit decision.
