# DeliverV2 maintenance and troubleshooting

## Update the local installation

Keep the source clone at its existing stable path. When its working tree permits
a normal update:

```bash
cd ~/src/sStack
git pull --ff-only
python3 -m unittest discover -s tests -v
python3 install.py
python3 install.py --check
```

Use the actual source folder for an existing installation. The GitHub rename
does not require moving an existing `~/src/agent-workflows` folder. Preserve it
so the current global links continue to resolve.

Inspect and preserve local modifications before pulling. Symlinks see source
edits immediately; a fresh provider session refreshes its skill catalog.
Installation never pushes the source clone or changes Columbus.

## Refresh pstack

Both coordinators use the one existing full vendor subtree. Its source pin is
`b7b93c36be9bcc36a74db438e0fd385d660bc559`, version 0.15.48, recorded in the
manifest and [DEPENDENCIES.md](../DEPENDENCIES.md).

```bash
python3 skills/deliver/scripts/pstack.py --check
python3 skills/deliver/scripts/pstack.py --ref <full-selected-upstream-commit-sha>
git diff -- skills/deliver/vendor
python3 -m unittest discover -s tests -v
python3 install.py --check
```

The importer rejects moving refs and refuses to replace local vendor edits.
Inspect changed procedures, model roles, worker defaults, relative dependencies,
scripts and external-action rules. Update the pin/version documentation and V2
routing catalog if upstream skills changed. Host/project adaptations belong in
the adapter references, not upstream files. Do not run upstream hooks/automation
as a side effect of refreshing the source.

V2 now reads full poteto-mode by default. On each upstream refresh, review its
entrypoint, worker contract, selected playbooks, named roles, model/effort rules,
commit/behavior hooks and publication defaults against
[the execution adapter](../skills/deliver-v2/references/poteto-execution.md).
Update the adapter and model routes instead of patching upstream. Recheck that
canonical Columbus reviewers remain fresh and outside the execution persona.
V1 retains its leaf-skill integration.

`profile` checks all pinned vendor hashes before emitting runtime context.
Changes to the manifest, mode/worker or V2 instruction references invalidate old
receipts through the execution-policy digest. Existing checkpoint history stays
readable; resume, reconfirm models and repeat required evidence. There is no
automatic receipt migration, global model rewrite or new daemon to deploy.

## Preserve V1 and task state

V1 uses `agent-workflows` state. V2 uses `agent-workflows-v2`. Do not rename a V1
checkpoint or edit its schema to migrate it. Finish/resume that task through V1,
or start an explicitly new V2 task with the existing canonical project plan and
fresh reconciled evidence. New tasks do not inherit unverified approval.

Task identity includes the resolved checkout path. A different worktree or host
has a different checkpoint namespace. Skill Git sync does not transfer sessions,
credentials, approvals or PR watches. Use an explicit single-owner handoff and
refresh evidence on the receiving host. Do not claim monitoring migrated because
the same skill files exist there.

## Troubleshoot startup and gates

After the continuation fix, existing V2 checkpoints require resume, reconfirmed
models, visible bootstrap and current execution-worker records plus proof/review
receipts. `profile` alone no longer permits execution or completion. `next`
identifies remaining work and `handoff` rejects premature finishes. Repeated
finish requests should not be necessary after actual model/scope approval.
Record a genuine blocker with `--evidence-ref`; do not abandon the task state.

| Symptom | Check and resolution |
| --- | --- |
| V2 absent | Run installer `--check`, inspect global links and start a fresh provider session. Explicitly select the installed SKILL.md if discovery still misses it. |
| Existing V2 conflict | Preserve the existing skill. Choose a compatible target or explicitly manage that conflict; installer does not overwrite it. |
| Models gate fails | Confirm the user's answer, current host catalog, provider/model/effort and capacity. Never invent an entitlement or substitute silently. |
| Arena unavailable | Check candidates and cross-vendor judge in the confirmed map. Ask for a supported method/model choice when needed. |
| Plan changed | Put scope changes in canonical scope/amendment sections, record the amendment and get renewed approval for material scope. |
| Receipts stale | Inspect source/untracked/partial staging/base/model/requirements/finding and execution-policy changes. Run the affected verification and new required reviews. |
| Profile fails bundle check | Inspect local vendor changes and the pin. Preserve local work, then repair through the importer; do not bypass hashes or edit the manifest to accept unknown bytes. |
| Cursor hook unavailable | Use the adapter's declared project hook. Missing required behavior proof remains blocked; never claim the Cursor command ran. |
| Build seems silent | Inspect checkpoint stderr and `status.active_command`; use short resumable tool waits. Raw command logs stay private. Detailed queue state requires the updated host client. |
| Command says another operation is active | Status remains readable. Keep one writer; wait for the current operation or reconcile its interruption before retrying. |
| Scheduler has no service response | Inspect daemon status/journal and containment cleanup. Do not blindly retry or bypass the scheduler. The service-response timeout is separate from build duration. |
| Report rejected | Check kickoff role, unique ID, actual selected model and unchanged code since kickoff. Launch a new fresh review when stale. |
| Gate fails after resolving finding | Resolution starts a new evidence round. Run final checks/reviews after all related corrections/dispositions. |
| PR observation expired | Read live PR state again. Do not change its timestamp while retaining old evidence. |
| Ready rejected | Account for every expected live check/review/thread, clean checkout, actual PR head/base and mergeability. |
| Required skipped/neutral CI | Keep the limitation explicit. The helper's strict ready gate accepts successful completed checks and does not encode exceptions. |

Use checkpoint `status`/`path` to inspect records. Do not repair a failed gate by
editing checkpoint JSON or relabelling failed output.

## Troubleshoot evidence connections

| Symptom | Check and resolution |
| --- | --- |
| Jam/Sentry tools absent | Inspect existing MCP registrations and refresh/authenticate through the host. The skills installer does not configure connections. |
| Remote OAuth callback fails | Use the host's supported remote callback process and secure secret intake when needed; do not paste callback secrets in chat. |
| Coolify HTML/Access redirect | Authenticate Cloudflare Access for this MCP client, not only a browser tab. |
| Coolify 404 | Confirm selected host, deployed version and administrator-enabled MCP. Do not enable it automatically. |
| Coolify permission error | Verify Read plus Read sensitive data and relevant resource scope. Do not request Root/Deploy to inspect logs. |
| Coolify missing container logs | Read the structured failure and distinguish runtime/deployment evidence; report unavailable history. |
| psql missing | Install the standard PostgreSQL client through the host's authorized package procedure. No Python driver fallback is bundled. |
| DB role rejected | Have the authorized administrator supply a genuinely restricted role. Do not elevate the investigation session. |
| TLS/network error | Verify the selected hostname/CA/trusted path. Do not disable TLS validation or open a firewall automatically. |
| SQL rejected | Narrow to the documented trusted read subset. Do not bypass the wrapper or execute code copied from logs. |
| Result too large | Select smaller/fewer relevant columns or a narrower key/time window. |

## Uninstall and rollback

```bash
python3 install.py --uninstall
```

This removes only links owned by this clone across the selected targets. Other
skills, MCP connections and checkpoints remain. To use V1, select `/deliver` in
a fresh session while retaining its source/install links. Do not delete the shared
pstack bundle while either coordinator depends on it.

Review a source diff before reverting anything: the clone can contain unrelated
or earlier uncommitted work. Do not use a destructive reset as an uninstall step.
