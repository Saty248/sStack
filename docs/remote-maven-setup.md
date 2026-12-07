# Configure remote Maven execution

The remote runner sends registered Columbus workspace snapshots to a persistent
queue on a build VPS. It does not edit Columbus files or Git configuration.
Read the [implementation plan](remote-maven-implementation-plan.md) for the
architecture and the [operations guide](remote-maven-operations.md) for recovery.

## Requirements

The build server requires Linux 6.11 or newer (or a validated backport of
`memory.reclaim` with per-request swappiness), systemd, cgroup v2, Docker with the systemd
cgroup driver, Python 3.12 or newer, Git, and JDK 21. The installed Maven version
is 3.9.12, matching the inspected Columbus wrapper. The client needs Python 3.10
or newer, Git, OpenSSH, and an inspected Maven shell launcher.
Local Columbus formatting also needs its supported JDK. On a machine whose
default Java is newer, select JDK 21 with `JAVA_HOME` when running Spotless.

The initial deployment targets Debian 13 at `159.195.4.223`. Root access is for
administration. Normal submissions use a separate `sstack-submit` account with
a forced-command SSH key. Keep private keys in the user's secret store or SSH
directory. Never put them in this repository or a command argument containing
their contents.

## Prepare the server

Inventory running services, routes, free disk, actual RAM, cgroup visibility,
and existing scheduler installations before setup. Preserve unrelated workloads.
The supplied build bridge uses `172.29.0.1/24` and the address pool
`172.30.0.0/16`. Check for overlapping routes before activation.

On Debian 13, install JDK 21 through the configured package manager:

```bash
apt-get install -y --no-install-recommends openjdk-21-jdk-headless libharfbuzz0b libfontconfig1 fonts-dejavu-core
```

Copy a trusted root-owned source checkout to the VPS. From that checkout, install
the toolchain and stage the service files:

```bash
python3 packaging/remote-maven/bootstrap_maven.py
python3 packaging/remote-maven/install_server.py --with-dashboard
python3 packaging/remote-maven/configure_server.py
```

These installers refuse existing destinations. The configuration step creates
the `sstack-build`, `sstack-submit`, and `maven-build` accounts or groups. It does
not start services. For an existing deployment, follow the upgrade procedure
instead of deleting installed paths to make installation succeed.

The fresh-server installer always stages guarded cache maintenance and wires its
timer into scheduler startup. Starting the scheduler below starts that timer;
no separate cache-fix installation is needed on a new host. The healthy interval
and memory caps remain authoritative. See the
[cache-maintenance guide](remote-maven-cache-maintenance.md) for its guards and
kernel requirements.

`--with-dashboard` also stages the optional dashboard, its configuration helper
and its tunnel unit. Omit that flag for a queue-only server. Dashboard credentials,
Cloudflare tokens, DNS routes and web-service activation remain separate; they
must be unique to the new host. After server configuration, generate its private
login without printing a password:

```bash
python3 /opt/sstack-build-dashboard/configure.py --hostname builds.example.com
```

Use a hostname you own. The command prints the mode-0600 login file's location;
follow the [dashboard guide](../build_dashboard/README.md) to configure its
dedicated Cloudflare tunnel and activate only those web services.

The font libraries and DejaVu fonts are required by Java's font manager in
Columbus's Excel-export tests. A headless JDK alone does not supply them when
recommended packages are omitted.

Review `/etc/sstack/remote-maven.json` and `/etc/maven-scheduler/config.json`.
The remote configuration is root-readable only. It declares allowed repositories,
submission UIDs, the dedicated Docker socket, toolchain, queue deadline, and build
runtime limit. Queue records and results live in `/var/lib/sstack-remote-maven`.

The initial build slice sets a memory throttling threshold of 70% and a hard
limit of 75% of actual physical RAM, with swap disabled inside that slice.
The scheduler uses a provisional 8 GiB admission threshold and a five-second
healthy interval. That threshold is an admission policy, not a measured peak.
Measure representative builds and containers before claiming calibration.

The dedicated host now has an explicitly requested 28 GiB hard limit, 26 GiB
throttling threshold and 8 GiB swap allowance, with an active persistent host
swapfile. These are host-specific overrides; the installer still uses the
initial policy above. See the [verified budget update](remote-maven-validation.md#dedicated-host-budget-update).

### Columbus PMTiles prerequisite

Columbus's archive test requires the PMTiles CLI. An unavailable executable
skips that test, which can make a clean coverage ratchet fail despite a
successful Maven exit. Install the same pinned binary as the repository's CI
before measuring full coverage. These commands are for the documented x86_64
build host and run as its administrator:

```bash
pmtiles_stage=$(mktemp -d)
trap 'rm -f "$pmtiles_stage/pmtiles.tar.gz" "$pmtiles_stage/pmtiles"; rmdir "$pmtiles_stage"' EXIT
curl --fail --silent --show-error --location --retry 3 \
  https://github.com/protomaps/go-pmtiles/releases/download/v1.28.0/go-pmtiles_1.28.0_Linux_x86_64.tar.gz \
  --output "$pmtiles_stage/pmtiles.tar.gz"
printf '%s  %s\n' '35c33b3881fabf2669f85455bd38e8102d76acd58802d7f310164e2bab1a5e23' "$pmtiles_stage/pmtiles.tar.gz" \
  | sha256sum --check --strict
tar -xzf "$pmtiles_stage/pmtiles.tar.gz" -C "$pmtiles_stage" pmtiles
install -d -m 0755 /opt/sstack-pmtiles/1.28.0/bin
install -m 0755 "$pmtiles_stage/pmtiles" /opt/sstack-pmtiles/1.28.0/bin/pmtiles
```

Merge the following fields into the existing `toolchains.java21` object in
`/etc/sstack/remote-maven.json`, preserving its other settings. The profile
metadata records the pinned prerequisite in the result's toolchain fingerprint.

```json
{
  "path": "/opt/sstack-maven/bin:/opt/sstack-pmtiles/1.28.0/bin:/usr/bin:/bin",
  "pmtiles": {
    "version": "1.28.0",
    "path": "/opt/sstack-pmtiles/1.28.0/bin/pmtiles",
    "archive_sha256": "35c33b3881fabf2669f85455bd38e8102d76acd58802d7f310164e2bab1a5e23",
    "binary_sha256": "7d5bbaa5b8545897a5cb71e64ad5113eeeaef72b219c67c6ebb6b77f411d7af8"
  }
}
```

Verify the executable as the actual build user with that exact PATH:

```bash
runuser -u sstack-build -- env \
  PATH=/opt/sstack-maven/bin:/opt/sstack-pmtiles/1.28.0/bin:/usr/bin:/bin \
  pmtiles version
```

A fresh deployment starts services below. For an existing deployment, use the
[idle upgrade procedure](remote-maven-operations.md#upgrade-a-deployment),
back up the private configuration and restart `remote-maven.service` only after
all accepted builds finish and admission is paused. Preserve that idle gate
when changing a toolchain. Retain the test's actual XML to verify that it ran
rather than skipped; a version check alone does not establish archive behavior.

The dedicated Docker daemon uses a private socket and data directory. Its
default published ports bind to loopback for host-local tests. Its
minimum API version is set to 1.32 for the older Testcontainers client used by
Columbus. The ordinary host Docker daemon retains its configuration. The build
worker explicitly points Testcontainers and its resource reaper to the private
socket. [Docker's compatibility guidance](https://www.docker.com/blog/docker-engine-version-29/)
describes the minimum-API setting.

After verifying the host cgroup view, activate the services:

```bash
systemctl daemon-reload
systemctl start sstack-builds.slice remote-maven-docker.service
systemctl start maven-scheduler.service remote-maven.service
systemctl is-active remote-maven-docker.service maven-scheduler.service remote-maven.service
systemctl is-active sstack-cache-reclaim.timer
```

Enable the service units for boot only after a live execution and cleanup proof:

```bash
systemctl enable remote-maven-docker.service maven-scheduler.service remote-maven.service sstack-cache-reclaim.timer
```

## Configure SSH submission

Create a dedicated client key and add its public key to
`/var/lib/sstack-submit/.ssh/authorized_keys` on the VPS. Prefix the public key
with the following options:

```text
restrict,command="/usr/local/bin/sstack-maven-rpc" ssh-ed25519 <public-key> <label>
```

The account owns its SSH directory and authorized-key file. Use directory mode
700 and file mode 600. The fixed entry point forwards bounded requests to the
local control socket, which authorizes the connecting Unix UID.

Do not give this account general root SSH access or membership in the build
Docker group. Repository code runs as `sstack-build`, not as this submission
account and not as root.

## Configure the client

For additional development or T3 servers, follow the
[multi-server client guide](../README-remote-maven.md). Repeat enrollment for
each account that runs builds. All clients use the existing VPS queue.

Create `~/.config/sstack/remote-maven.json` with mode 600:

```json
{
  "version": 1,
  "repositories": ["https://github.com/SkyTradeLinks/drones_columbus"],
  "roots": ["/absolute/path/to/drones_columbus"],
  "common_dirs": ["/absolute/path/to/drones_columbus/.git"],
  "toolchain": "java21",
  "maven_version": "3.9.12",
  "reactor_threads": 2,
  "ssh": {
    "host": "159.195.4.223",
    "port": 22,
    "user": "sstack-submit",
    "identity_file": "/absolute/path/to/private/submission-key"
  },
  "observe_seconds": 5,
  "thread_callbacks": {}
}
```

Use Git to discover the actual common directory, including for worktrees. The
registered origin also recognizes other Columbus clones. Use `SSTACK_MAVEN_CONFIG`
to select another private client configuration.

The optional `reactor_threads` setting is the integer 1, 2 or 3, with 2 as the
default. Values 2 and 3 add `-T 2` and `-T 3` respectively, without changing
queue concurrency or local formatting. An explicit fixed count takes precedence;
three requires the explicit client opt-in of 3. Counts above 3, CPU-scaled counts,
and duplicate thread options are rejected. Read the
[module parallelism limits](../README-remote-maven.md#configure-bounded-module-parallelism)
for rollout and sequential opt-out instructions. Changing this setting
invalidates DeliverV2 evidence bound to the prior remote profile.

From the stable sStack checkout, install the user integration:

```bash
python3 packaging/remote-maven/install_client.py --maven-launcher /absolute/path/to/validated/maven/bin/mvn
```

The installer adds a managed block to `~/.mavenrc`, preserves prior content, and
installs `~/.local/bin/sstack-maven`. The optional launcher flag supplies a bare
`mvn` command when one is missing. Ensure `~/.local/bin` is on the shell's PATH.
The source checkout must stay at its stable path.

The source snapshot excludes Git metadata, SSH directories, standard `id_rsa`
and `id_ed25519` filenames, `.git-credentials`, `.netrc`, `.pypirc`, `.mavenrc`, and private dotenv
files. `.env.example` and `.env.template` remain eligible source files. Provision
build credentials through the VPS toolchain profile instead of source upload.

Each remote workspace gets fresh Git metadata for checkout-root discovery.
It has no copied history, remotes, hooks, or credentials, and no original commit
objects. Source provenance comes from the submission manifest and original HEAD
field. This preserves security checks that distinguish temporary fixtures from
files inside the checkout.

Local `MAVEN_ARGS` uses the inspected shell launcher's word splitting and
pathname expansion; quote characters inside that variable remain literal.
Its effective arguments are preserved. Project `.mvn` files
travel with source. Local JVM option variables require an explicit
`forward_environment` allowlist in the client config or an equivalent remote
toolchain profile. Supported forwarded names are `MAVEN_OPTS`,
`JAVA_TOOL_OPTIONS`, `JDK_JAVA_OPTIONS`, and `TZ`. Unapproved local JVM options
block submission instead of disappearing silently. Never include production
credentials in a forwarding rule.

The client also recognizes these task and observation variables:

| Variable | Use |
| --- | --- |
| `SSTACK_MAVEN_CONFIG` | Optional alternative private client-config path. |
| `SSTACK_MAVEN_TASK` | Explicit stable task identity. DeliverV2 supplies it automatically. |
| `T3CODE_THREAD_ID` | Host-provided originating thread identity, used for callback lookup and default task grouping. |
| `SSTACK_MAVEN_CALLBACK` | Explicit registered callback association when needed. |
| `SSTACK_MAVEN_PROGRESS_FILE` | Private structured progress destination supplied by the checkpoint. |
| `SSTACK_MAVEN_RECEIPTS_FILE` | Private companion result-manifest file supplied by the checkpoint. |
| `SSTACK_MAVEN_WORKER` | Internal worker recursion guard. Do not use it to bypass client routing. |

SSH control responses have a thirty-second client deadline by default. Streamed
uploads and artifact downloads allow three minutes. Client `response_timeout`
configures control requests; `transfer_timeout` configures those transfers.
Neither changes the build runtime limit. A transport failure leaves an accepted
job intact; reconnect to it instead of submitting Maven again.

Check connectivity and then run a disposable compilation and test before using
the integration for normal delivery:

```bash
sstack-maven doctor
```

In a registered Columbus checkout, existing commands such as `./mvnw test` and
`./mvnw verify` now execute remotely. `./mvnw spotless:apply` still edits source
locally. Unknown or mixed formatting/build goals stop with an explanation.
Other repositories retain local Maven behavior.

## T3 completion callback

This is a mandatory setup step for the complete unattended Deliver/DeliverV2
workflow on every T3 host. T3 Connect remote access and permission to run webhook
tasks are required for automatic chat resumption. The host agent creates a
webhook task bound to the originating chat. If creation returns no URL, callback activation is pending.
Do not declare unattended setup complete while activation is pending. SSH
submission, `doctor`, and a successful build verify remote execution only.
Deliver and DeliverV2 register each originating chat automatically when those capabilities
are available, unless the user explicitly defers callbacks. A binding for one
chat must not be reused by an unrelated chat.

On a remote T3 machine, run `t3 connect link --headless`, approve its sign-in URL
from your own browser, and restart the T3 background service with
`t3 service restart`. These commands run on the T3 host, not on the Maven build
VPS. Settings → Sharing & access shows T3 Connect and the connection's
**Operate tasks** permission.

Approve the callback URL's HTTPS hostname in the server's `callback_hosts` list.
Keep the bearer URL in a private file and bind it without putting its contents
in shell history:

```bash
sstack-maven bind --thread "$T3CODE_THREAD_ID" --url-file /private/path/to/webhook-url
```

The local thread-to-callback association is stored in the private client config.
The authenticated server stores the URL privately and retries notification
delivery independently of Maven execution. The resumed agent must fetch and
validate the job result, rather than trust the webhook payload.

The task's prompt must include `{{body}}` as untrusted webhook data. Bind it to
the originating chat, preserve its session, and deduplicate repeated payloads.
Reuse that binding for subsequent checks in the same chat. The notifier sends
`User-Agent: sStack-Remote-Maven/1`; the relay rejected the default Python
user-agent during live setup.

Before completing a new T3 host setup, submit a remote check, end the initiating
agent run, and verify that completion resumes the originating chat without a
manual prompt. The resumed agent must retrieve and validate the result and
cleanup. A missing URL, failed delivery, wrong chat, or explicit callback
deferral means unattended setup remains incomplete. See the
[client acceptance checklist](../README-remote-maven.md#required-enable-and-verify-automatic-t3-continuation).

The deployment's real round trip was verified on 2026-12-04: a 90-second
Testcontainers test completed after setup run 37 ended and its webhook resumed
run 40 without a manual prompt. See the [validation report](remote-maven-validation.md).

## Supported boundary

The startup bridge supports inspected Maven shell launchers. `MAVEN_SKIP_RC`, a
different home directory, direct Java, embedded Maven, or another launcher can
bypass it. Revalidate launcher changes. DeliverV2 uses its explicit remote client
route for direct Maven commands, in addition to the global startup integration.

This is tooling for trusted repository code. Docker access is privileged. The
resource budget is not a sandbox against code deliberately using Docker APIs
to escape the configured default cgroup parent.
