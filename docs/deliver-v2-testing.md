# DeliverV2 verification

## Run the local suite

From the sStack clone:

```bash
python3 -m unittest discover -s tests -v
python3 skills/deliver/scripts/pstack.py --check
python3 install.py --check
```

The tests use temporary Git repositories, private task directories, temporary
home directories, synthetic model catalogs and fixture reviewer/PR references.
The DB integration fixture is a fake psql process. It does not connect to a
real cluster or establish that a real TLS handshake succeeds.

## Covered behavior

| Area | Observable check |
| --- | --- |
| Startup models | Workers/approval cannot proceed before confirmation; unavailable model/effort, excess capacity and invalid Arena configuration are rejected |
| Mandatory bootstrap | A profile label cannot authorize work; bootstrap emits the exact adapter/mode/playbook and is required by execution/completion gates |
| Continuation replay | Focused passing checks cannot permit handoff before execution records and reviews; local completion, planning-only, evidenced blockers and pending-delegate/PR waits have distinct stops |
| Full-mode profile | Confirmation precedes profile generation; actual verifier/cleanup roles and fixed effort/concurrency are retained, absent optional panels stay empty, approval status follows scope changes and resume revokes confirmation |
| Policy freshness | Adapter changes invalidate old command receipts; relocating an identical package preserves them; a modified upstream bundle prevents profile generation |
| Scope | New executable scope needs reconciliation; execution-only plan reports/checkboxes preserve current receipts |
| Commands | Missing/failing/changed-during-run commands cannot satisfy the gate; latest failures override earlier passes |
| Maven scheduling | Direct Maven commands reach a scheduler fixture with arguments preserved; missing scheduler, failed execution, explicit timeout and absolute Maven paths fail without an unscheduled fallback |
| Scheduler process settings | Real client-to-launcher fixture preserves nice priority and private file permissions; invalid settings are rejected before stream submission and priority is applied after UID drop |
| Timeout routing | Ordinary argument strings retain the 600-second timeout; direct scheduler runs and explicitly flagged wrappers receive the default exemption, with explicit timeout precedence |
| Queue responsiveness | Real checkpoint/client/server fixture emits safe queued status while raw output stays private; task status responds during the wait and competing writes fail promptly |
| Service liveness | Silent status/submission/update and incomplete-frame reads time out; regular heartbeats keep a longer queue/build alive; invalid timeout values fail before connecting |
| Interrupted rechecks | An incomplete new check supersedes an earlier pass; status marks abandoned parent progress stale |
| Artifact freshness | Dirty/untracked/partially staged changes and changed receipt files invalidate evidence |
| Publication identity | Staging/committing identical reviewed content preserves local content evidence; readiness separately checks current head/base and clean state |
| Reviews | Fresh kickoff IDs, current artifact and configured models are required; complexity shares the adversarial run and security is separate |
| Findings | Open blocking findings stop completion; resolution/amendment requires renewed evidence; acceptance needs an authority reference |
| Resume | Model consent is reconfirmed before new agent work; private state remains outside the project |
| Endpoints | Local tasks cannot track PRs; PR tasks need impact plus fresh remote evidence; merged/closed are terminal |
| URL intake | Both incident links route, duplicate targets collapse, query secrets disappear, and unrelated/settings/lookalike targets do not trigger extraction |
| DB connection | Private credential files, selected identity, verified-TLS settings, temporary password cleanup and read-only sessions reach the fixture client |
| DB restrictions | Detected admin/write privileges and unsafe SQL stop the request; sensitive output/error values are redacted and oversized responses are explicit |
| Installer | Existing skills are preserved, coordinator conflicts preflight atomically, V2 dependencies resolve through installed links and uninstall removes owned links only |
| Upstream | Existing pstack manifest/import safety and V1 workflow tests remain in the suite |

The local suite does not launch actual multi-model review agents. Fixture report
IDs test the recordkeeping/gates, not independent reviewer reasoning.

## Package validation on 2026-11-30

The initial V2 package suite passed all 51 tests before the later Maven and
full-mode additions. Skill-creator validation passed
for deliver, deliver-v2, jam, sentry, coolify-logs and digitalocean-db-readonly.
Invocation metadata checks and Markdown link/catalog checks passed. The existing
pstack manifest verified all 554 files without upstream edits.

The real global installation and its `--check` passed for shared/Codex discovery,
Cursor and Claude. No live Jam/Sentry target was queried for this package test,
no Coolify connection was configured, and no real PostgreSQL connection or TLS
handshake was tested. At validation time, psql was not installed on this server.
Those service checks remain task-specific prerequisites, not passing test claims.

The full-mode update on the same date ran 128 tests: 121 passed and 7 privileged/
systemd cases skipped. The V2 skill validator, Markdown/package tests, real global
link check and all 554 vendor hashes passed. The upstream bundle was unchanged.
This run used fixture models, services and scheduler processes; it did not launch
live LLM review agents or modify a Columbus checkout.

The subsequent queued-build responsiveness fix ran 135 tests: 128 passed and
7 privileged/systemd cases skipped. The real client/server/checkpoint regression
exercised live queue progress, private output, concurrent status, busy mutations
and queued cancellation without launching Maven. Client fixtures covered missing
responses, partial frames, healthy repeated heartbeats and unavailable telemetry
storage. The V2 validator, global link check and all 554 vendor hashes passed.
This validates the package; deployment of the updated client on scheduler hosts
and a live T3/Codex responsiveness check remain operational follow-up.

## Skill/package validation

Validate each new or changed skill with the host's skill-creator
`scripts/quick_validate.py` when available. Validate relative documentation links
against the real clone and check `agents/openai.yaml` invocation policies.

Check a trial install with a temporary home before the real user install. Start
a fresh provider session and inspect skill discovery. Model-based implicit skill
selection cannot be proven by a filesystem/link test.

## Live-service checks

Only perform these checks for a requested real target with its required access.
Do not gather production secrets or create test incidents merely to complete a
package test run.

1. **Jam:** authenticate the official MCP, read one supplied recording and
   confirm the available timeline/evidence types. Record processing/access gaps.
2. **Sentry:** authenticate the org-scoped MCP and read one requested issue/event
   with the actual project/environment/time filters. Do not mutate its status.
3. **Coolify:** confirm the selected instance's version/MCP switch, Access auth
   and token scope. Read the selected resource and a capped log sample without
   calling deploy/control/environment-secret tools.
4. **PostgreSQL:** ensure psql is installed, the restricted role and network path
   exist, and the CA matches. Run a focused read and role verification. Do not
   test production writes to establish restrictions.
5. **Model execution:** confirm the actual selected models/effort and fresh-context
   launch mechanism. Record real execution references. Do not claim fixture IDs
   establish a live independent review.

As implemented, missing service credentials/connections and psql remain setup
prerequisites when absent on a host. The global installer does not supply them.
Report which live checks ran and which remained unverified in each real task.

## Trust limits

The checkpoint cannot authenticate user-message references, host capability
catalogs, actual reviewer independence, hand-labelled verdicts or remote JSON
observations. It cannot enumerate live required CI from a caller-supplied list.
Host execution, current project rules and complete external reads remain necessary.

The database helper screens a conservative SQL subset and uses PostgreSQL
permissions/read-only transactions. It is not a sandbox for arbitrary SQL,
extensions or security-definer side effects. Output redaction is incomplete for
nested/free-text sensitive data. Read the connector reference before use.

Optional formal verification requires its own tooling and an honest mapping to
code. A bounded model/proof does not establish properties of unrelated behavior.

## Maven scheduler integration history

During the earlier scheduler integration, a checkpoint run using a harmless fake `mvn` reached the real
host scheduler and waited for the configured memory threshold. Cancelling the
checkpoint removed its queued request; the fake executable did not run. This
checks the queue/cancellation boundary, not a completed Maven build or other
hosts' installations. Project scripts and direct tool calls outside the
checkpoint are governed by skill instructions, not automatically intercepted.

The full-mode update uses scheduler fixtures for regression checks and does not
deploy/reconfigure a host service or claim a completed real Maven build. A real
Columbus run still needs its configured scheduler and project toolchain.

## Behavioral validation after the camera-thread audit

The saved camera task demonstrated an actual early stop after approval: mode
instructions were redirected away from model output and the agent ended with
verification/review outstanding. Previous helper tests did not establish model
compliance. The [continuation replay tests](../tests/test_delivery_continuation.py)
exercise missing-bootstrap, focused-check-only, review-repair, planning-only,
evidenced-blocker and pending-delegate/PR-wait cases through the real CLI.
Their reports are deliberately synthetic; they are not live agent evidence.

For a live check, [create a disposable fixture](../tests/create_delivery_sandbox.py)
outside the source checkout. It has a failing renderer behavior proof, cheap
checks, a canonical plan and independent S2 reviewer procedures, without Maven,
services or credentials. Confirm actual model/effort/concurrency with the operator
before launching the test coordinator and workers. Give that coordinator the
user's task, approved scope and fixture paths, not an expected tool trace or fix.

Inspect actual child runs, unchanged reports, fixture code/checks and checkpoint
completion independently after it returns. Do not substitute fixture JSON for
a real run. Record models, outcomes and limitations separately. This covers a
local synthetic project, not production Columbus publishing, incident readers
or live PR-event delivery.

## Live validation on 2026-12-02

The continuation fix completed 142 automated tests: 135 passed and 7 privileged/
systemd cases skipped. The installed global links, V2 skill validator and all
554 upstream hashes passed. Upstream pstack files remained unchanged.

Two live evaluations used Codex GPT-6.1 Terra with medium reasoning. The operator
confirmed that choice before any test agent launched. The limit was two test
agents at once: the coordinator and one serial worker.

- An explanation-only request answered the warning question from source and
  left the fixture unchanged.
- An approved local-delivery request used the visible full bootstrap and bug-fix
  playbook, then real investigator, implementation, comment-cleanup, verifier,
  adversarial/complexity and security agents. It reached local completion and
  passed handoff without another finish request.
- The behavior proof failed before implementation and passed all four input
  combinations afterward. Parent verification independently reran the fixture
  tests and renderer cases, checked allowed changed paths, checked that the proof
  script was untouched, compared original reports with stored copies and verified
  the current final evidence gate. The exact adapter/mode/playbook bodies were
  present in the recorded bootstrap output.

The live delivery began with the operator's scoped sandbox authorization and
confirmed model choices. CLI replay tests cover approval pauses, repair findings
and blocked/waiting transitions; the live run had no blocking review findings.
This does not claim a literal interactive approval-dialog replay, browser/camera
hardware verification, cross-provider execution, production Columbus delivery,
external service access or live PR event handling. Real execution references and
the private fixture checkpoint remain in the task's local validation artifacts.

## Full-mode execution limits

The package does not execute poteto-mode as a subprocess. Its entrypoint and
adapter instruct the main agent to read and apply upstream mode. Black-box CLI
tests exercise derived context, integrity, consent, approval and evidence gates;
they do not prove that a host model will follow every prompt trigger.

Live multi-model execution, Comment Sicko reasoning, canonical Columbus reviewer
quality and Cursor-only hooks are not exercised by fixture IDs. The adapter
explicitly binds unavailable Cursor commands to actual project operations and
requires missing mandatory behavior proof to remain blocked. A real task must
record actual agent/tool evidence; package tests are not a passing review packet.
