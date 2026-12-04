# Remote Maven deployment validation

Date: 2026-12-04. Source: sStack implementation following the approved
[plan](remote-maven-implementation-plan.md). See [setup](remote-maven-setup.md)
and [operations](remote-maven-operations.md) for commands and recovery.

## Deployment

The runner is installed on `159.195.4.223:22`. Administration uses root;
ordinary submissions use a forced-command SSH key for `sstack-submit`.
Repository code executes as `sstack-build`.

| Observed property | Value |
| --- | --- |
| Host | Debian 13.7, kernel 6.12.111, 16 CPUs |
| Physical RAM | 32,870,476 KiB, approximately 31.3 GiB |
| Toolchain | OpenJDK 21.0.13.1; Maven 3.9.12 with verified upstream SHA-512 |
| Build concurrency | One durable worker; FIFO queue and scheduler admission |
| Aggregate memory limit | 25,244,524,544 bytes, approximately 23.5 GiB |
| Initial deadlines | Six hours waiting; ninety minutes after actual execution starts |
| Installed package | `/opt/sstack-remote-maven` |
| Durable state | `/var/lib/sstack-remote-maven` |
| Client configuration | `~/.config/sstack/remote-maven.json`, private mode |
| Client integration | Managed `~/.mavenrc` block and `~/.local/bin` entries |
| Registered repository | `SkyTradeLinks/drones_columbus`, including recognized clones and worktrees |

The identified Coolify and Frigate containers were removed with the user's
explicit authorization. Existing application volumes were preserved. The
ordinary host Docker daemon retains its configuration; builds use a separate
daemon, private socket, data directory, bridge, and loopback port bindings.

The Docker, scheduler, and control service units are enabled for boot. The
kernel's aggregate memory cap covers Maven, the scheduler, the dedicated
daemon, and its test containers. The control service remains outside this cap.
The scheduler's 8 GiB free-memory admission threshold remains a conservative
starting policy, rather than a claimed measurement of a job's requirements.

## Automated checks

The final frozen-source run passed. The skipped cases are not claimed as
successful live tests.

| Check | Result |
| --- | --- |
| `python3 -m unittest discover -s tests` | 164 tests: 157 passed, 7 skipped; 166.091 seconds |
| `python3 install.py --check` | 45 skill locations valid |
| `python3 skills/deliver/scripts/pstack.py --check` | 554 vendored files verified; upstream files unchanged |
| `git diff --check` | Passed |
| Documentation link and fence check | Seven relevant documents checked; no broken relative links or unmatched fences |
| Staged server installer | 34 files staged, Python parsed, repeated installation refused without modifying files |
| Source review | No private-key blocks, credential files, generated artifacts, or Columbus edits included |

The remote tests cover FIFO and concurrent claims, duplicate requests,
same-task waiting supersession, restart recovery, owner isolation, source
capture and unsafe inputs, command routing, startup installation, source-bound
receipts, artifact tampering, notification retry, and Docker cleanup races.

## Live queue and recovery evidence

These jobs ran on the actual VPS with disposable inputs. Every listed terminal
execution with an owned workspace reported verified cleanup.

| Scenario | Job or evidence | Observed outcome |
| --- | --- | --- |
| Maven plus Testcontainers | `9f039d1735d44760940c83955c52453a` | Passed with containers inside the capped slice |
| Deliberate wrong answer | `703c061242b042c7843a6feab207dc5f` | Failed with Maven exit 1 |
| Another task during contention | `b8be7f20b1034466b8065454c60a46de` | Passed in queue order |
| Older waiting revision | `b54e76e0fcf6496a9bb572812013a53a` | Superseded; never ran |
| Replacement revision | `63d56d27b54c4cbda42a6f29826a2a4a` | Passed after earlier eligible work |
| Restart during execution | `f9a95075e91541e389f7e772b7cb5bab` | Interrupted, with cleanup verified; no automatic retry |
| Waiting job after restart | `a27c33ce539747ce92b891ee69992a60` | Preserved and passed |
| Two-second active limit | `26f1ef6843294d8c9bcb0e2188552392` | Explicit runtime timeout and cleanup |
| Two-second queue limit | `374eb85db14742bdbcea056eff4ffc9b` | Explicit queue timeout and cleanup |
| Test modifies tracked source | `a6d99a01f86e4467b39ca659fbc63ad7` | Maven exit 0, but `source_changes_required`; patch returned |
| Confined memory pressure | Disposable 64 MiB child unit, 128 MiB allocation | Child OOM killed; all three control/runtime services remained active |

The contention trace observed at most one active job. Submission processes
exited after acceptance and later observers retrieved the same durable results.
Short validation deadlines and admission restrictions were restored afterward;
new ordinary submissions are enabled.

The pressure test was confined to a disposable child inside the capped slice.
It did not attempt a host-wide out-of-memory condition.

## Columbus verification

The source export came from Columbus `dev` commit
`192cbb60b0e6f916abb45d1d608466c4787e694c`. The actual user checkout, its Git
configuration, its hooks, and its Maven wrapper were not edited.

The representative command was the current Java pre-push verification command:

```bash
./mvnw verify -pl common,admin-app,user-app,scheduler-app -am \
  -Dtest='*Test,!*E2ETest' -DfailIfNoTests=false \
  -Dsurefire.failIfNoSpecifiedTests=false -B -ntp
```

The first attempt, `5f0e20fbbcde4ea893418ca70da6044a`, ran 3,483 common tests
with zero failures, one error, and four skips. The error identified a missing
native Java font dependency in the Excel-export test. Installing `libharfbuzz0b`,
`libfontconfig1`, and DejaVu fonts fixed that infrastructure error. A targeted
`SecurityAuditServiceTest` rerun passed without changing application source.

The full rerun is job `a856de57a0594924b1b4b620323bf92d`; its final outcome and
resource measurements will be recorded after it finishes. Earlier validation
receipts read the slice's lifetime peak and are conservative upper bounds,
rather than per-attempt peak measurements. The final worker retains the reset
peak descriptor for accurate subsequent attempts.

The stock wrapper also ran a disposable Testcontainers 1.19.3 test through the
global bridge, matching Columbus's older client. The isolated Docker endpoint
accepts that API version; no Columbus dependency changes were needed.

The real Vaadin build also exposed newly generated, Git-ignored frontend files
outside `target`. The source-change collector now uses Git's ignore engine
against the immutable input's rules. It excludes those build outputs while
retaining checks for every captured input and new, nonignored source. A
regression test covers ignored output, a tracked ignored baseline, new source,
and an attempt to hide changes by rewriting `.gitignore` during the build.

Local `./mvnw spotless:apply` changed both Java files in a disposable fixture and
returned success without submitting a remote job. The initial formatter attempt
used this machine's default JDK 25 and hit an existing Google Java Format API
incompatibility. Selecting the already installed JDK 21 made the unchanged
formatter pass. No system-wide Java preference was changed.

## Explicit limits and pending work

- Automatic T3 chat resumption is **pending at the user's request**. T3 returned
  no webhook URL. The temporary task is disabled and no callback is registered.
  Outbox retry is unit tested; an actual callback round trip remains unverified.
- No PR, production push, or full publication-hook rehearsal was performed.
  The selected Maven command and stock launcher route were exercised directly.
  Existing review, coverage, precommit, hook, and PR-watch policy remains in place.
- Startup routing covers the inspected shell launcher. `MAVEN_SKIP_RC`, a
  different home, embedded Maven, or direct Java can bypass it; these are
  unsupported invocation paths, not automatic local fallbacks.
- The resource limit contains normal trusted build workloads. Privileged Docker
  access is not a security boundary against intentionally hostile repository code.
- Retention is available as an explicit maintenance command; no retention timer
  was installed automatically. Initial time limits remain configurable defaults.

Live proof logs and JSON were retained privately in the originating thread's
`output/remote-maven-live` directory. Job results and reports remain on the VPS
and are retrievable through `sstack-maven result` and `sstack-maven artifact`.
