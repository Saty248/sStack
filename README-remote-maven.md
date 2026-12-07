# Send Maven builds from multiple servers to one VPS

Use this guide to connect another Linux development or T3 server to the existing
build VPS at `159.195.4.223`. Repeat client setup for each Linux account that
runs agents, terminal commands, or Git hooks.

For the complete unattended Deliver/DeliverV2 workflow, T3 Connect and a verified
completion callback are mandatory on every T3 host. Setup is incomplete until a
remote build completion resumes its originating chat after the setup run ends.
SSH access and a passing build alone do not satisfy this requirement.

All clients share the VPS's persistent queue. The queue runs one build at a time
and retains accepted work when a client disconnects. Each submission captures
the current workspace, including eligible uncommitted files.
The optional [Build room dashboard](build_dashboard/README.md) displays the
shared queue and build progress in a browser through Cloudflare Tunnel.
The dedicated VPS also has [guarded cache maintenance](docs/remote-maven-cache-maintenance.md)
to recover idle queues blocked by retained file cache without restarting builds.
Fresh remote-server installations now include it and start its timer with the
scheduler. The dashboard can be staged with `install_server.py --with-dashboard`;
each new VPS needs its own private login and Cloudflare connector credentials.

## Check the prerequisites

Each client needs Python 3.10 or newer, Git, OpenSSH, and access to this repository.
Use the inspected Columbus Maven wrapper or a supported Maven 3.9.12 shell
launcher. Local source formatting needs the project's supported JDK, currently
Java 21.

The build VPS is already configured. Client machines do not need the build
queue service or Docker for remote Maven execution. Other local checks can have
their own Docker requirements. For a new build VPS, use the
[server setup procedure](docs/remote-maven-setup.md#prepare-the-server).

## Install the source on each client

Run these commands as the account that runs builds:

```bash
mkdir -p "$HOME/src"
git clone https://github.com/Saty248/sStack.git "$HOME/src/sStack"
cd "$HOME/src/sStack"
git rev-parse HEAD
```

Record the commit used for the rollout. Install the same reviewed revision on
each client. Keep the source directory at a permanent path because the client
entry point imports code from it. Existing installations can retain their
`~/src/agent-workflows` path.

On a T3 agent host, also install the global skills if they are not already present:

```bash
python3 install.py
python3 install.py --check
```

Skill installation and remote Maven installation are separate steps. A terminal
client does not need the global skills.

## Authorize a separate SSH key for each client

On the client, create a dedicated key. Choose a different filename if this one
already exists:

```bash
install -d -m 700 "$HOME/.ssh"
ssh-keygen -t ed25519 -f "$HOME/.ssh/sstack-build-submit" -C "sstack-client-$(hostname)"
```

The build process must be able to use the key without an interactive prompt.
For an encrypted key, load it into an SSH agent available to the T3 service or
other process that runs builds. Keep the private key on that client.

On the build VPS, an administrator appends the client's public key to
`/var/lib/sstack-submit/.ssh/authorized_keys`. Preserve existing entries and use
this prefix for every submission key:

```text
restrict,command="/usr/local/bin/sstack-maven-rpc" ssh-ed25519 <public-key-material> <client-label>
```

The `sstack-submit` account must own that directory and file. Set the directory
mode to 700 and the file mode to 600. Use a distinct label for each client so an
administrator can revoke its key independently. Builds authenticate as
`sstack-submit`, not root. Separate keys on this shared account do not create
separate Unix authorization boundaries.

Verify the build VPS's host key before the first connection. On the build VPS,
read the fingerprint through an already trusted administrative connection:

```bash
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

On the client, collect the public host key and display its fingerprint:

```bash
SSTACK_HOSTKEY_FILE=$(mktemp)
ssh-keyscan -t ed25519 159.195.4.223 > "$SSTACK_HOSTKEY_FILE"
ssh-keygen -lf "$SSTACK_HOSTKEY_FILE"
```

Compare the fingerprints. After they match, enroll the key:

```bash
cat "$SSTACK_HOSTKEY_FILE" >> "$HOME/.ssh/known_hosts"
chmod 600 "$HOME/.ssh/known_hosts"
rm -- "$SSTACK_HOSTKEY_FILE"
```

Do not disable host-key checking. The client uses noninteractive SSH, so an
unknown host key or inaccessible submission key blocks the connection.

## Configure the client

Create the configuration directory if needed:

```bash
install -d -m 700 "$HOME/.config/sstack"
```

Create `~/.config/sstack/remote-maven.json` with the following content. If the
file already exists, merge the settings and preserve its callback bindings.

```json
{
	"version": 1,
	"repositories": ["https://github.com/SkyTradeLinks/drones_columbus"],
	"toolchain": "java21",
	"maven_version": "3.9.12",
	"reactor_threads": 2,
	"ssh": {
		"host": "159.195.4.223",
		"port": 22,
		"user": "sstack-submit",
		"identity_file": "~/.ssh/sstack-build-submit"
	},
	"observe_seconds": 5,
	"thread_callbacks": {}
}
```

Set private permissions:

```bash
chmod 700 "$HOME/.config/sstack"
chmod 600 "$HOME/.config/sstack/remote-maven.json"
```

The registered Git origin recognizes Columbus clones and worktrees across the
client account. Optional `roots` and `common_dirs` settings can register explicit
local paths. Use paths from the new machine, not another client's home directory.
See the [full client configuration](docs/remote-maven-setup.md#configure-the-client)
for these settings and approved environment forwarding.

Do not copy another machine's private keys or chat callback bindings. Keep
credentials out of source snapshots and provision required build credentials on
the build VPS.

## Install the Maven startup bridge

From the permanent sStack source directory, run:

```bash
python3 packaging/remote-maven/install_client.py
export PATH="$HOME/.local/bin:$PATH"
sstack-maven doctor
```

The installer adds a managed block to `~/.mavenrc` and creates
`~/.local/bin/sstack-maven`. It preserves unrelated Maven startup content and
does not edit Columbus hooks or Git configuration.

Make `~/.local/bin` available in future shells and the T3 service environment.
`doctor` checks SSH access to the queue. It does not execute a build.

If the account also needs a bare `mvn` command, provide its validated launcher:

```bash
python3 packaging/remote-maven/install_client.py \
	--maven-launcher /absolute/path/to/apache-maven-3.9.12/bin/mvn
```

Do not set `MAVEN_SKIP_RC`. Unsupported launchers and incompatible wrapper
versions need validation before use.

## Verify routing and results

From a Columbus checkout, run a compilation:

```bash
./mvnw -B -ntp -pl user-app -am -DskipTests compile
```

The command must print a remote job ID and return the VPS outcome. Then run an
existing focused test from the project's verification procedure. Inspect the
actual result and cleanup outcome:

```bash
sstack-maven list
sstack-maven status <job-id>
sstack-maven result <job-id>
```

When two clients have required checks to run, submit those checks from their
own workspaces. Confirm that one job runs while the other waits in the same
queue. A new client does not add another worker or increase the VPS memory cap.

Record each client's source revision, submission key label, successful job ID,
and cleanup outcome before using it for unattended delivery. A result for an
older source snapshot cannot approve later changes.

## Configure bounded module parallelism

Queue concurrency and Maven reactor concurrency are separate. Keep one active
queued job. Maven can run independent modules inside that job with a fixed thread count;
dependent modules still wait for their prerequisites.

The client defaults to two Maven reactor threads. Remote checks automatically
receive `-T 2`, including calls from Git hooks and DeliverV2. The configuration
example pins `"reactor_threads": 2` explicitly; omitting the field also uses two.
Set `"reactor_threads": 1` for sequential execution. Formatting is local and
receives no added flag.

Update the sStack checkout on every submitting server with `git pull --ff-only`.
Existing managed entry points import that checkout, so this default change needs
no reinstall or build-VPS restart. Clients that omit the setting adopt two
threads after updating; an existing explicit value of 1 or 3 is preserved.
To change one of those clients, edit its existing
`~/.config/sstack/remote-maven.json`, or the file selected by
`SSTACK_MAVEN_CONFIG`. Preserve its SSH settings and callback bindings. Private
client configurations stay outside Git.

An explicit `-T 1` overrides the configured default for an individual remote
check. The client accepts explicit fixed counts of 1 or 2. Three threads require the
explicit opt-in `"reactor_threads": 3`; this adds `-T 3` by default for that client
and permits an explicit fixed count of 3. Counts above 3, CPU-scaled counts, and
duplicate thread options are rejected. Do not use `-T 1C`: the number of CPUs
does not establish how many test JVMs and containers fit in RAM.

The aggregate VPS memory limit remains in force. The last serial Columbus hook
verification recorded an 18.7 GiB build-slice peak against a 23.5 GiB hard limit.
That peak includes charged filesystem cache and is not Java heap usage alone.
It does not forecast the peak of a parallel workload.

The dedicated build VPS was subsequently updated to a 28 GiB hard limit and
8 GiB swap, with a 26 GiB throttling threshold. The queue still runs one build
at a time. See the [verified host update](docs/remote-maven-validation.md#dedicated-host-budget-update).
The earlier trial numbers below retain their original resource limits.

Columbus's Vaadin 24.4.9 frontend goals declare `threadSafe=false`. A passing
parallel run does not establish general plugin thread safety. Compare the actual
selected tests, coverage, source changes, and cleanup before adopting parallel
execution for a workload. Keep independent test forks at their existing settings
during that comparison. Do not increase reactor threads and test forks together.

The selected Columbus reactor passed one two-thread trial with 8,237 tests,
zero failures or errors, and 19 skips. Its recorded build-slice peak was 21.2 GiB
under the unchanged 23.5 GiB limit. Cleanup was verified with no source changes.
See the [trial evidence and limits](docs/remote-maven-validation.md#bounded-two-thread-reactor-trial).
The user subsequently chose two threads as the client default for Columbus.
One successful trial does not establish a repeatable speedup or general plugin
thread safety. The earlier peak left about 2.3 GiB below the then-current limit;
the dedicated VPS now has the separately approved 28 GiB cap. Validate other
workloads before applying parallel execution, and use `reactor_threads: 1` when
sequential execution is required.

A subsequent experimental three-thread run passed the same 8,237-test selection
in 34m22s, with a 22.0 GiB peak under the new 28 GiB cap. Its sampler observed
no swap use. This single run used an isolated candidate client, a higher RAM
cap and available swap; it does not establish a repeatable speedup over two
threads. Three threads are available as an explicit opt-in, while the sequential
default remains unchanged. See the
[three-thread evidence and comparison limits](docs/remote-maven-validation.md#three-thread-reactor-trial).

## Required: enable and verify automatic T3 continuation

Enable T3 Connect on each T3 host before declaring unattended workflow setup
complete. Standalone terminal clients can submit and observe builds over SSH
without callbacks, but that does not provide automatic workflow continuation.

Run these commands as the account running the T3 service:

```bash
t3 connect link --headless
t3 service restart
```

If `t3` is not found, run these commands in the T3 host account/environment
where the T3 CLI is installed; installing sStack does not install that CLI.

Approve the device sign-in in your browser. Enable **Operate tasks** for the
connection in **Settings > Sharing & access**. These commands run on the T3
host, not the build VPS.

Deliver and DeliverV2 register a callback for each originating chat when T3
Connect is available, unless callbacks were explicitly deferred. They must not
reuse a different chat's webhook. Keep bearer URLs private and follow the
[callback setup procedure](docs/remote-maven-setup.md#t3-completion-callback)
for manual binding and server hostname approval.

Verify all of the following before declaring this T3 host ready:

1. T3 Connect is linked and **Operate tasks** is enabled.
2. The originating chat has a webhook task with a nonempty URL, its HTTPS
   hostname is allowed by the build server, and its private binding is saved.
3. Submit a remote check, end the initiating agent run, and confirm the real
   completion event resumes that same chat without a manual message.
4. The resumed agent fetches the job result and verifies its snapshot, outcome,
   and cleanup.

`doctor` checks queue access only; it does not verify callbacks. If a webhook
URL is missing or the chat does not resume, report setup as incomplete and fix
T3 access, task permission, binding, or delivery before unattended use. An
explicit callback deferral leaves the unattended setup incomplete. Maven
completion callbacks do not replace the separate PR CI watch.

## Know which checks move

Registered Columbus Maven compile, test, and verify commands run on the build
VPS. This includes supported `./mvnw` invocations inside the existing Git hooks.
Maven-owned Vaadin build steps run there too. Source formatting stays local.

Standalone Vitest, TypeScript, and camera workspace checks retain their existing
execution location. GitHub Actions uses the repository's configured runners.
This client installation does not move those CI jobs to the build VPS.

Other repositories retain their existing behavior. Adding one requires matching
client and server repository registration and an appropriate toolchain profile.

## Update or remove a client

Update the permanent source checkout, review its changes, and reinstall the bridge:

```bash
git pull --ff-only
python3 packaging/remote-maven/install_client.py
sstack-maven doctor
```

Updating a client does not update the root-owned package on the build VPS. Use
the [server upgrade procedure](docs/remote-maven-operations.md#upgrade-a-deployment)
for that operation.

To deliberately restore local Maven routing for the client account, run:

```bash
python3 packaging/remote-maven/install_client.py --uninstall
```

Accepted remote jobs remain on the VPS. Reconnect to their job IDs instead of
submitting duplicate builds. Read the
[operations guide](docs/remote-maven-operations.md) for logs, artifacts, explicit
cancellation, timeouts, recovery, and source-change patches.
