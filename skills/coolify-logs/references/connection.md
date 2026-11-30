# Connect the official Coolify MCP

## Prerequisites

Read the current Columbus `coolify-access` and `docs/deployment-topology.md`.
The audited topology has separate dev and prod instances behind Cloudflare
Access. Resolve the actual instance/resource mapping for this task instead of
hardcoding a URL from a stale global profile.

The selected self-hosted version must support MCP, have MCP enabled by its
administrator and allow the client's network address when an allowlist applies.
Its endpoint is `https://<selected-coolify-host>/mcp`, using Streamable HTTP.
An unsupported or disabled endpoint is not fixed by trying another environment.

Official references:

- [MCP setup](https://coolify.io/docs/mcp/setup)
- [Log capabilities](https://coolify.io/docs/mcp/capabilities/logs)
- [Token permissions](https://coolify.io/docs/api/permissions)

## Token and Access layers

For log investigation, securely request **Read + Read sensitive data**. Specify
the exact instance and narrow resource access. Leave **Write**, **Delete**,
**Deploy** and **Root** unchecked. A basic connectivity-only inventory check
needs **Read** alone. Logs require sensitive access even though they are reads.

MCP needs Coolify Bearer authentication and the configured Cloudflare Access
authentication. A UI browser session does not configure the MCP client's Access
headers/session. Follow the deployment topology's supported service-token or
user-supplied OTP method. Request each secret separately with `request_secret`
when necessary. Do not retrieve an OTP from email or put credentials in chat.

Do not assume that an MCP client supports the required Access method. Verify it
before claiming a working connection. Do not bypass Access or change its policy.

## Host registration

The installer installs skills only. It does not register MCP servers or persist
tokens. When the user requests connection setup, inspect existing host settings
before adding another entry. Use the host's secure credential storage.

The local Codex CLI exposes this Bearer-environment form:

```bash
codex mcp add coolify-dev --url https://<selected-dev-host>/mcp \
  --bearer-token-env-var COOLIFY_DEV_API_TOKEN
```

The example names an environment-variable reference, not a token value. Populate
it through the host's secure mechanism. This command alone does not authenticate
Cloudflare Access; configure its required authentication using fields actually
supported by the client. Do not invent header settings or paste token literals
into a command. Prod must use a separate explicit registration/credential.

Restart/refresh the provider session when its tool catalog requires it. Discover
tools, then use an allowed infrastructure/resource overview or targeted read to
confirm scope. A resource-limited token may not expose `get_current_team`.

## Log reads and failures

`get_logs` defaults to 100 lines and the documented maximum is 500. Discover its
actual schema before calling. `get_deployment` can expose a capped deployment
summary using `include_log_summary` and `log_lines` when supported. Deployment
summaries default to 40 lines and cap at 100 in the referenced version.

An Access redirect/HTML page is not a successful Coolify JSON/MCP response.
After Access succeeds, an authentication/permission failure requires checking
the selected credential, team/resource scope and endpoint permission. Do not
retry with the other environment's token or a broader role automatically.

Report stopped/missing containers, unavailable older logs and capped samples.
Server redaction is best effort. Redact results again before saving a report or
passing a small evidence slice to an agent. Do not inspect environment secrets
merely because the token's sensitive permission would allow it.
