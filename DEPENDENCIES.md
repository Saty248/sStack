# Bundled skills

The eight dependency skills were copied from the owner's existing
`~/.agents/skills` on 2026-11-16: audit, scope, architect, develop, test,
document, autopilot, and finish.

Their instruction bodies are retained as supplied. Packaged frontmatter uses
portable name/description fields; provider-specific icon, color, and invocation
metadata are omitted. Existing installed versions are
preserved rather than replaced. Project rules and the coordinator's T3 lifecycle
reference take precedence where a generic dependency suggests a different
runtime mechanism, such as shell-based PR waiting.

Repository-specific skills are resolved from the target project and are not
distributed in this package.

## pstack

`skills/deliver/vendor/pstack/` is the complete, unmodified `pstack/` subtree of
`cursor/plugins` at commit `b7b93c36be9bcc36a74db438e0fd385d660bc559` (0.15.48).
It retains Lauren Tan's MIT license. `pstack-source.json` beside it records the
source, exact commit, and SHA-256 of every file. Bundling the full subtree keeps
upstream skill-relative dependencies available without copying their algorithms
into deliver or installing every upstream skill into the global catalog.

V1 integration lives in `skills/deliver/references/pstack.md`; Columbus
policy is loaded from the active application checkout. The installer validates
the pinned bundle without network access. Refresh it explicitly with
`python3 skills/deliver/scripts/pstack.py --ref <full-commit-sha>`, inspect the
diff, and run the checks documented in the README. No upstream hooks, scripts,
automations, or global model setup are activated by installation.

DeliverV2 uses this same pinned bundle, with its host/model adaptations in
`skills/deliver-v2/references/poteto-execution.md` and `models.md`. The same parent
applies full poteto-mode after bootstrap; upstream chooses playbooks/helpers,
while Columbus policy and V2's evidence/review/publication gates remain binding.
Canonical project reviewers do not inherit the mode's worker persona.
It depends on Deliver's checkpoint file utilities,
the bundled personal methods and the packaged evidence skills. Installation
preflights these runtime files and validates the one pstack manifest. V2 state
uses `agent-workflows-v2`, separate from V1 state.

The runtime profile verifies all vendor hashes and derives per-run role/context
bindings from that checkpoint. Execution-policy changes invalidate prior receipts.
Cursor-only hooks have explicit project/host bindings; V2 never claims an
unavailable Cursor command executed. Installation alone does not activate a
global poteto-mode session or rewrite its model rules.

The full task/principle catalog is documented in
`skills/deliver-v2/references/routing.md`. No extra top-level pstack links are
created, though host catalogs can discover nested skill files.

## Incident readers

Jam and Sentry use their official remote MCP servers and host-managed OAuth.
Their standalone metadata remains explicit-only. Their instructions also allow
authorized DeliverV2 invocation for relevant supplied targets. No credentials
or MCP client implementation is bundled.

Coolify log investigation uses the official instance MCP server plus the
deployment's configured Access authentication. Registration/version/token
availability must be checked on the selected instance. The installer does not
enable MCP or change deployment settings.

DigitalOcean database reads use the external `psql` executable and a supplied
restricted PostgreSQL user with verified TLS. The Python helper uses the standard
library; no Python DB driver or infrastructure API token is required. `psql` is
a task prerequisite, not an installer-managed system package.

## Remote Maven runner

`remote_maven/` and `packaging/remote-maven/` are sStack-owned code. They use the
Python standard library, SQLite, Git, and OpenSSH. The Linux build host also
requires Python 3.12+, systemd with cgroup v2, Docker, JDK 21, and Maven 3.9.12.
The existing host scheduler provides ordinary execution admission and containment.

The global skill installer only validates source dependencies. Separate client
and server installers configure the external Maven startup bridge and VPS units.
Automatic T3 continuation additionally requires an authenticated, reachable
webhook task. It remains pending when the host returns no callback URL or the
user explicitly defers it. See [remote setup](docs/remote-maven-setup.md).

## Ponytail review

`skills/ponytail-review` is from DietrichGebert/ponytail at commit
`e3ba2aa6f1e6f0bc4d69eb09c9f0d0a93af56156`, under the MIT license.
Upstream source:
https://github.com/DietrichGebert/ponytail/blob/e3ba2aa6f1e6f0bc4d69eb09c9f0d0a93af56156/skills/ponytail-review/SKILL.md

The packaged copy replaces example emoji with ASCII labels and uses portable
name/description frontmatter. Its license is included beside the skill.
