---
name: coolify-logs
description: "Read bounded Coolify application or deployment logs through the official MCP connection. Use for a requested Coolify log investigation or when DeliverV2 needs runtime evidence."
---

# Coolify logs

Investigate the selected application/environment through official Coolify MCP.
This skill can run individually or as DeliverV2's evidence reader. It does not
start a delivery pipeline or grant deployments or configuration changes.

## Connect to the correct environment

1. In Columbus, read the actual checkout's `coolify-access` skill and deployment
   topology. Confirm which instance manages the application; a staging label
   does not establish its managing instance. If the access procedure is missing,
   report the missing prerequisite rather than inventing its policy.
2. Discover the session's Coolify MCP tools and actual schemas. Use the selected
   instance's HTTPS `/mcp` endpoint. A self-hosted instance needs a compatible
   version and its administrator-enabled MCP switch. Report an absent endpoint,
   connection or tool accurately. Do not enable MCP automatically.
3. Request secrets only through the host's secure secret-input tool, in T3
   `request_secret`. Reuse credentials already supplied for that environment.
   For logs, request **Read + Read sensitive data** with the narrowest supported
   project/environment/resource access. Leave **Write**, **Delete**, **Deploy**
   and **Root** unchecked. Name these boxes in the secure card's reason.
4. Complete the configured Cloudflare Access authentication for the MCP client
   as well as Coolify Bearer authentication. A browser cookie is not automatically
   shared with MCP. Obtain an OTP from the prompting user through secure input;
   never retrieve it from email. Do not print tokens, put them in tool arguments,
   persist them in Git, or forward them to investigation agents.

For setup and limitations, read [connection guide](references/connection.md).
Never silently switch to SSH, browser scraping, REST or another instance.

## Read and correlate

Establish the exact resource, environment, incident time window and deployed
release. Use permitted inventory reads to resolve an ambiguous resource. A
resource-scoped token may not permit team-wide inventory; do not widen it merely
to retry. Check available tools instead of assuming names or response shape.

Use `get_logs` for the selected running container. Start with 100 lines and
increase only if needed, within the server's cap. For a deployment, use permitted
`get_deployment` with a capped log summary when available. Deployment output and
runtime output describe different stages. A stopped container may have no
available runtime logs; report the server's failure reason.

Filter relevant timestamps, request/trace IDs and stack frames. Correlate with
Jam/Sentry evidence when supplied. Do not assume the deployed release equals
the local checkout. Redact credentials, cookies, personal data and unrelated
payloads before retaining evidence or briefing other agents. Server redaction
is best effort and the sensitive permission can expose more than logs.

Return resource/environment/release, source and time bounds, relevant redacted
lines, observed failure, hypotheses and missing evidence. A retrieved log does
not establish a local reproduction or successful fix.

Do not call environment-secret readers, terminal/exec tools, deploy/control,
restart, stop, rollback, configuration writes or deletions. Such actions require
a separate corresponding user request and procedure.
