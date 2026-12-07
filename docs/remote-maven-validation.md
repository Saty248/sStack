# Remote Maven deployment validation

Date: 2026-12-04. Installed runtime source: `b2498ef5a77c5ae83d6c3c87bfc347828fad3834`, following the approved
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
| Aggregate memory limit | 30,064,771,072 bytes, 28 GiB; updated 2026-12-05 |
| Memory throttling threshold | 27,917,287,424 bytes, 26 GiB |
| Build swap allowance | 8,589,934,592 bytes, 8 GiB |
| Host swap | Dedicated 8 GiB swapfile, active and persistent |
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
On December 7, an idle cache-accounting stall was resolved with the separately
installed [guarded cache-maintenance timer](remote-maven-cache-maintenance.md).
It recovers actual cold-cache headroom without changing this admission rule or
restarting the in-memory scheduler; the original accepted job then passed and
the next job started. The updated fresh remote-server installer stages this
component and starts its timer with the scheduler. Existing deployments use the
separate guarded add-on procedure; the skill installer does not activate VPS
services.

## Dedicated host budget update

On 2026-12-05 the user requested a 28 GiB build memory cap and 8 GiB swap
on this dedicated host. The update waited for the accepted clean coverage
build to finish, then paused new queue admission and verified that the queue,
scheduler and dedicated Docker endpoint were idle. No active build was cancelled
or had its resources changed. Admission resumed after the update.

The effective `sstack-builds.slice` limits were verified through both systemd
and cgroup v2: `MemoryHigh=26G`, `MemoryMax=28G`, `MemorySwapMax=8G`.
Persistent property files are under
`/etc/systemd/system.control/sstack-builds.slice.d/`. The root-owned,
mode-0600 `/swapfile-sstack` has a size of 8,589,934,592 bytes and one
`/etc/fstab` entry. The kernel reports 8,589,930,496 usable swap bytes,
with zero used immediately after activation. A reboot was not performed.

All three runtime/control services remained active. Original fstab and slice
configuration plus a verification receipt are retained on the build host under
`/var/lib/sstack-remote-maven/resource-update-28g-8g/`. Queue concurrency remains
one. This host-specific override does not change installer defaults or increase
other servers' memory budgets. The earlier measurements below retain their
original 23.5 GiB cap and no-swap conditions.

The [three-thread trial](#three-thread-reactor-trial) subsequently passed on
the same frozen source used for the serial and two-thread measurements.
It used an isolated candidate client; that exact candidate was subsequently
promoted with three threads available only through explicit client opt-in. The changed memory and swap budget prevents
attributing any timing difference solely to thread count.

## Automated checks

The final frozen-source run passed. The skipped cases are not claimed as
successful live tests.

| Check | Result |
| --- | --- |
| `python3 -m unittest discover -s tests` | 166 tests: 159 passed, 7 skipped; final code run 166.622 seconds |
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
| Queue-service restart during execution | `f9a95075e91541e389f7e772b7cb5bab` | Interrupted, with cleanup verified; no automatic retry |
| Waiting job after restart | `a27c33ce539747ce92b891ee69992a60` | Preserved and passed |
| Two-second active limit | `26f1ef6843294d8c9bcb0e2188552392` | Explicit runtime timeout and cleanup |
| Two-second queue limit | `374eb85db14742bdbcea056eff4ffc9b` | Explicit queue timeout and cleanup |
| Test modifies tracked source | `a6d99a01f86e4467b39ca659fbc63ad7` | Maven exit 0, but `source_changes_required`; patch returned |
| Confined memory pressure | Disposable 64 MiB child unit, 128 MiB allocation | Child OOM killed; all three control/runtime services remained active |
| Bare `mvn` global routing | `a876b7c097e444bd8ac5ba78bff4c23b` | Passed after the earlier long build finished |
| DeliverV2 checkpoint transport | `4e449d05ff3143dfa1b16f392bfc7757` | Real Testcontainers test, Git-root assertion, ignored generated file, cleanup, and remote receipt all passed |
| Full-result reconnect | `7f7d89c2652741f7a3b8589b491e6302` | Observer exit 0; source and complete log hashes verified; exactly one Maven execution |
| Disconnect during a large download | Same completed job | Server closed the connection without a traceback; services and result remained available |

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

Final job `7f7d89c2652741f7a3b8589b491e6302` **passed**. Every reactor module and
its coverage checks succeeded. No source changes were returned, and cleanup was
verified.

| Final measurement | Value |
| --- | --- |
| Reactor | Parent, common, LAANC, admin, user, and scheduler: all successful |
| Maven execution time | 49m03s |
| JUnit reports | 8,201 tests; zero failures; zero errors; 19 skips |
| Combined build-slice peak | 12,395,040,768 bytes, approximately 11.5 GiB |
| Combined hard limit | 25,244,524,544 bytes, approximately 23.5 GiB |
| Retained result artifacts | 1,386 hashed artifacts, including reports and the complete Maven log |
| Source changes | None |
| Cleanup | Verified |

The final observer initially exceeded its thirty-second deadline while receiving
the 14,773,369-byte log. The remote result remained passed. Streamed transfers
now have their own configurable three-minute deadline; control requests keep
their thirty-second deadline. A slow-transfer regression test proves both cases.
Disconnected readers close cleanly without server tracebacks, and completed
telemetry is not labelled stale while a log is downloaded.

The updated observer reconnected through DeliverV2's command transport and
returned zero. It verified the full log hash and the original source snapshot
before and after observation. The queue's event history records one execution
of Maven for this job. This was recovery of an accepted job, not another test run
or a cache that bypasses a required invocation.

Initial execution host checks found all three services active and enabled,
ordinary admission open, the queue idle, no remaining test containers, and no
registered callbacks. The callback was subsequently registered and verified as
recorded below.
All 25 installed runtime source hashes matched the checkout. Earlier failed
attempts are retained below as infrastructure repair evidence.

The first attempt, `5f0e20fbbcde4ea893418ca70da6044a`, ran 3,483 common tests
with zero failures, one error, and four skips. The error identified a missing
native Java font dependency in the Excel-export test. Installing `libharfbuzz0b`,
`libfontconfig1`, and DejaVu fonts fixed that infrastructure error. A targeted
`SecurityAuditServiceTest` rerun passed without changing application source.

The second attempt, `a856de57a0594924b1b4b620323bf92d`, ran for 50m45s.
Common, LAANC, and admin passed. User-app reported four errors because its
security fixture checks locate the checkout root by finding `.git`. Without
that marker, they reached `/` and rejected valid temporary fixtures as being
inside the repository. Scheduler-app was consequently skipped.

The worker now initializes fresh Git metadata without copying history, remotes,
hooks, credentials, or commit objects. The affected 17 test methods passed in
fresh remote job `3814f4b70bda4fc2942b3b99189b1277` in 3m14s of Maven execution.
The source archive and Columbus code were unchanged.

The second attempt also hit the old collector's size guard on ignored generated
files, so its structured result is an infrastructure failure and is not a passing
receipt. Its Maven failure remains visible in the retained log. Both defects
are fixed in the installed worker. Auditing that completed workspace with the
corrected collector found zero actual source changes.

Earlier validation receipts read the slice's lifetime peak and are conservative
upper bounds, rather than per-attempt measurements. The final worker retains
the reset peak descriptor. Its live checkpoint job recorded a peak of
3,123,519,488 bytes against the 25,244,524,544-byte limit.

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

## Verified T3 callback

After T3 Connect was enabled, the per-chat webhook was registered privately on
the VPS with `relay.t3.codes` approved as its HTTPS host. The relay rejected the
default Python user-agent with HTTP 403, so notifier requests now identify as
`sStack-Remote-Maven/1`. Fresh compile job
`eae5aa9b5bd64ce7b78dde6c8e0acd64` passed and its automatic notification was
accepted on its first attempt. The 166-test suite passed again with seven skips.

The final probe, `596a1c12641a4cf5a8e158722b7ce8ff`, ran a Testcontainers test
with a 90-second wait so it would finish after setup ended:

| Evidence | Observed value |
| --- | --- |
| Setup run | Ordinal 37; ended 2026-12-04 11:30:07.280 UTC |
| Probe completion | 2026-12-04 11:30:18.544 UTC |
| Webhook-triggered run | Ordinal 40; started 2026-12-04 11:31:02.071 UTC |
| Test result | One test; zero failures, errors, or skips |
| Result checks | Saved request, task, callback association, and current source digest matched |
| Cleanup and source changes | Cleanup verified; no source changes |
| Additional build or manual prompt | Neither was needed |

The resumed run fetched the authoritative result and hash-verified JUnit report,
then recorded a redacted `callback-roundtrip.json` proof in the thread's private
evidence directory. Earlier diagnostic callbacks were recognized as already
handled and did not approve or rerun the final probe. HTTP acceptance during the
setup run was not used as proof of resumption.

Deliver and DeliverV2 now instruct agents to register each chat's callback
automatically before its first remote check when T3 Connect is available. Each
binding belongs to its originating chat; explicit user deferrals remain supported.

## Bounded two-thread reactor trial

The user requested module parallelism inside one queued build. Trial
`ab633b209c2d46bf882f9668398b44f5` used the same source snapshot, remote toolchain,
test selection, and environment as serial hook job
`c157548c52624eb4b54e91dc4080649a`. Only `-T 2` was added to the Maven arguments.
Queue concurrency stayed at one and the aggregate memory cap did not change.

The selected reactor was common, LAANC, admin-app, user-app, and scheduler-app.
The source was commit `85a0a97e4884adf88154d17e8d0706c16f8c99bc`, snapshot
`73a6e76c80fe18b2c349e7e0bead7b47edfb7b2642bd8675a9adf024ad679ef1`.
Submitted from that Columbus checkout:

```bash
sstack-maven submit -- -T 2 verify \
	-pl common,admin-app,user-app,scheduler-app -am \
	'-Dtest=*Test,!*E2ETest' -DfailIfNoTests=false \
	-Dsurefire.failIfNoSpecifiedTests=false -B
```

| Evidence | Observed value |
| --- | --- |
| Maven execution | MultiThreadedBuilder, two reactor threads, BUILD SUCCESS |
| Test counts | 8,237 tests, zero failures/errors, 19 skips; identical to the serial reference |
| Coverage | Selected modules' JaCoCo checks passed; five report hashes verified |
| Serial build-slice peak | 20,115,079,168 bytes, approximately 18.7 GiB |
| Parallel build-slice peak | 22,767,345,664 bytes, approximately 21.2 GiB |
| Unchanged build-slice limit | 25,244,524,544 bytes, approximately 23.5 GiB |
| Parallel host minimum MemAvailable | 20,217,544,704 bytes, approximately 18.8 GiB |
| Cleanup and source changes | Cleanup verified; no source patch required |

The hash-verified Maven log confirms the user module began before the admin
module finished. It also reports Vaadin plugins without thread-safety declarations.
Charged filesystem cache is part of the build-slice peak. Host MemAvailable
includes reclaimable memory, so it is not obtained by subtracting that peak from
physical RAM.

This is one serial reference and one parallel trial, not a repeated performance
benchmark. No reproducible speedup or universal plugin thread-safety claim follows.
The parallel peak left approximately 2.3 GiB below the slice limit. At the time
of this trial the client retained its sequential default and two threads were
opt-in. The later [two-thread default rollout](#two-thread-default-rollout)
records the user's adoption request separately from these measurements.
Counts above two required a later explicit opt-in; CPU-scaled counts remain
unsupported.

This selected-reactor trial did not run the full aggregate/frontend coverage
ratchet or the separate browser suite. The result belongs to the frozen source
above. A later CI-repair plan amendment changed the current workspace digest;
this older result does not approve those later changes or establish PR readiness.
The separate clean full-reactor measurement for that repair is not replaced.

## Three-thread reactor trial

On 2026-12-05 job `e8aa24ca67ec49cb8720e4df83404e30`, request
`e42deb0430324c52a6d86c87b65b812a`, passed with three fixed Maven reactor
threads. The submission, actual result and downloaded log match the earlier
trials' source snapshot, head, selected tests and toolchain. The command was
the two-thread command above with `-T 3`; test forks were unchanged. The
isolated client candidate suite ran 168 tests: 161 passed and seven opt-in
cases were skipped.
The exact tested candidate was promoted afterward. Three threads require
`reactor_threads=3`; that trial did not change the then-current one-thread default.

| Single-run observation | Serial | Two threads | Three threads |
| --- | --- | --- | --- |
| Maven wall clock | 49m07s | 35m29s | 34m22s |
| Worker aggregate memory peak | 18.7 GiB | 21.2 GiB | 22.0 GiB |
| Memory hard limit | 23.5 GiB | 23.5 GiB | 28 GiB |
| Configured swap allowance | None | None | 8 GiB |
| Tests / failures / errors / skips | 8237 / 0 / 0 / 19 | 8237 / 0 / 0 / 19 | 8237 / 0 / 0 / 19 |

The three-thread run recorded a peak of 23,590,035,456 bytes, leaving about
6.0 GiB below its new hard limit. Cleanup passed and no source patch was
returned. Five downloaded module JaCoCo XML reports matched their result
manifest hashes, and all five normal coverage checks passed.

The read-only sampler recorded 200 samples, beginning about 86 seconds after
the job entered its running state and ending after completion. It observed
zero build swap use and no increases in memory-limit, OOM, or swap-failure
counters during that interval. Cumulative OOM counters already included the
old deliberate pressure test; those historical totals are not a new failure.
The worker's per-attempt peak, rather than the sampler's ten-second maximum,
is the reported RAM peak.

Three threads finished 1m07s earlier than the two-thread trial in these runs.
This is a combined-configuration comparison: the RAM cap increased and swap
became available. There was only one run per configuration, with no alternating
repeats or cache reset. It does not establish a repeatable three-thread speedup
or justify changing every client's default. The dependency chain still limits
parallelism: Common took 14m57s and LAANC 4m19s before the independent application
modules; Admin took 15m04s, User 14m48s and Scheduler 1m47s. Additional threads
cannot parallelize the prerequisite chain. Vaadin's existing thread-safety
warning remains applicable.

The selected-reactor result does not establish complete aggregate/frontend
ratchet or browser coverage, and does not approve newer PR-repair source.
The normal queue remained at one active job throughout the trial.

## Archive-test prerequisite parity

On 2026-12-05 the clean full-reactor Java measurement revealed that
`PMTilesWriterTest.convert_producesArchive` was skipped because the test process
could not run `pmtiles version`. The Common report lost 37 covered lines and
12 covered branches in that writer relative to CI. The same loss was present
in the earlier normal-profile run, so it was not introduced by the local
profile used to avoid an unrelated generated OpenUTM dependency rewrite.

The build host was idle when PMTiles 1.28.0 was installed from the same
checksum-pinned archive used by Columbus CI. The root-owned executable is
`/opt/sstack-pmtiles/1.28.0/bin/pmtiles`; its SHA-256 is
`7d5bbaa5b8545897a5cb71e64ad5113eeeaef72b219c67c6ebb6b77f411d7af8`.
The Java toolchain PATH now includes that directory and records the version,
archive hash and binary hash in profile metadata. The updated toolchain
fingerprint is
`939a9cd6dce47b10999e678ec7cdfbac6ff96163e1622f4651b69625fce913b8`.
The executable reported version 1.28.0 as `sstack-build` with the exact job PATH.

Admission was paused for the update and resumed afterward. Only
`remote-maven.service` restarted to load the new profile; all three services
were active afterward and no build was interrupted. The original private
configuration and installation receipt remain on the build host under
`/var/lib/sstack-remote-maven/pmtiles-ci-parity-1.28.0/`.

The version smoke establishes prerequisite availability, not an archive-test
or complete ratchet pass. The next authorized clean measurement must inspect
that test's actual XML and the full current reports before delivery. No Common
source, test, coverage floor, exclusion or baseline was changed for this repair.

## Process-disappearance containment repair

On 2026-12-05 a clean measurement aborted with worker `ProcessLookupError`,
verified cleanup and no completed Maven result. The result had no traceback,
so its original call site cannot be established from that event alone.

A controlled probe on the VPS opened an owned process's `/proc/PID/cgroup`,
terminated and reaped the process, then read the open descriptor. All three
attempts raised `ProcessLookupError` with `ESRCH`. The installed containment
reader handled only `FileNotFoundError` at that read. The narrow fix also
accepts `ProcessLookupError` there and continues inspecting other containers.
Permission errors, unrelated I/O errors and live processes outside the build
slice still fail closed. No general error swallowing or retry loop was added.

The focused regression failed before the edit with the same exception; after
the edit all four runtime tests passed. The full Python suite ran 170 tests,
with 163 passes and seven environment-dependent skips, in 165.873 seconds.
The regression verifies that another live uncontained container is still
rejected after one process disappears.

With admission paused and the queue drained, the reviewed runtime file was
backed up and replaced. Only the control service restarted; all three services
were active afterward, configuration was unchanged and no accepted build was
interrupted. The installed runtime SHA-256 is
`17b73827f7ac73004ecd35549e4d5be3f7a2e7267f642819f5b652108886d02d`.
The previous file and deployment receipt are retained on the VPS under
`/var/lib/sstack-remote-maven/runtime-proc-race-fix/`.

The live installed-reader probe tolerated an actual kernel `ESRCH` and rejected
a real live process outside the build slice. All probe processes were reaped.
The separate scheduler cgroup read remains fail-closed and was not changed or
identified as the historical worker failure.

Queued smoke `8069ef23afee41ebae659e7546acfe5e` then passed the existing real
Testcontainers fixture: one test, zero failures, errors or skips, verified
cleanup and no source changes. Its `dockerRunsInsideRemoteBuild` method's
JUnit XML and full Maven log matched their result-manifest hashes. The source,
request, callback and PMTiles-parity toolchain fingerprint were verified.
This proves ordinary queued Docker execution after deployment; the forced
kernel-race probe above establishes the specific process-exit handling. A new
complete coverage measurement remains required for the separate PR delivery.

## Two-thread default rollout

On 2026-12-06 the user requested adoption of two-thread execution. The client
now inserts `-T 2` when `reactor_threads` is omitted, and both setup examples
include `"reactor_threads": 2`. This is a default change for submitting clients;
the build VPS still accepts one queued job at a time. Three threads remain an
explicit opt-in. An explicit `-T 1` or `reactor_threads: 1` retains sequential
execution, and local formatting receives no reactor flag.

The client and DeliverV2's remote-profile fingerprint use the same shared
default. The focused routing and evidence suite passed eight tests, including
saved submission requests for the implicit default and explicit values 1, 2
and 3. The default-routing assertions failed against the previous one-thread
behavior and passed after the change. Existing callback-registration identity
and unsupported-count checks remain covered.

The complete Python regression suite passed 170 tests with seven
environment-dependent skips. `python3 install.py --check` verified all 45
installed skill locations and the 554-file pinned pstack bundle. No upstream
pstack skill files changed.

The originating server's private client configuration was updated separately
to pin two threads, with mode 0600 and every other field preserved. Its SSH
settings and callback bindings were not committed. Other submitting servers
adopt the new default after updating their sStack checkout when the field is
absent; explicit values are preserved. See the
[client rollout instructions](../README-remote-maven.md#configure-bounded-module-parallelism).

This activation reuses the earlier successful two-thread VPS trial. No new
Maven build or timing measurement was submitted for the default change. Old
DeliverV2 receipts retain their original policy and profile binding; they are
not relabelled as results of the new configuration.

## Explicit limits and pending work

- Successful-build automatic resumption is verified. Failure, timeout, and offline
  notification retry have unit coverage and server lifecycle tests; their full
  failure/repair T3 wake-up loop was not repeated as a separate live callback test.
- Initial setup did not publish a PR or rehearse the full publication hook.
  Subsequent issue #2366 delivery exercised the checked push hook and opened
  [PR #2572](https://github.com/SkyTradeLinks/drones_columbus/pull/2572).
  PR readiness remains a separate current-head CI and review decision.
  Existing coverage, precommit, hook, and PR-watch policy remains in place.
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
