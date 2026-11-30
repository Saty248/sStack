// Execute this file as functions.exec JavaScript in T3; it is not a Node script.
// It reads only thread metadata and never changes threads, branches or config.
function unwrap(result) {
  if (result.isError) throw new Error('T3 metadata request failed');
  return result.structuredContent || JSON.parse(result.content.find(x => x.type === 'text').text);
}
function quote(value) { return "'" + value.replace(/'/g, "'\\''") + "'"; }
const homeResult = await tools.exec_command({cmd: "/usr/bin/python3 -c 'from pathlib import Path; print(Path.home())'", max_output_tokens: 100});
if (homeResult.exit_code !== 0) throw new Error('Home directory lookup failed');
const home = homeResult.output.trim();
const configPath = home + '/.config/dev-cleanup/config.json';
const readConfig = await tools.exec_command({cmd: '/usr/bin/python3 -c ' + quote('import json,sys; print(json.dumps(json.load(open(sys.argv[1]))))') + ' ' + quote(configPath), max_output_tokens: 2000});
if (readConfig.exit_code !== 0) throw new Error('Cleanup configuration lookup failed');
const cfg = JSON.parse(readConfig.output);
async function listAll() {
  let cursor, total;
  const rows = [];
  do {
    const result = unwrap(await tools.mcp__t3_code__t3_thread_list({allProjects:true, includeSubagents:true, limit:100, ...(cursor === undefined ? {} : {cursor})}));
    if (!Array.isArray(result.threads) || typeof result.total !== 'number') throw new Error('Invalid T3 inventory');
    total = result.total;
    rows.push(...result.threads);
    cursor = result.nextCursor;
  } while (cursor !== null && cursor !== undefined);
  if (new Set(rows.map(t => t.threadId)).size !== total || rows.length !== total) throw new Error('Incomplete T3 inventory');
  return rows;
}
function signature(rows) {
  // Tool reads themselves update this running thread's updatedAt timestamp.
  return JSON.stringify(rows.map(t => [t.threadId, t.status, t.settled, t.latestRunId]).sort((a,b) => a[0].localeCompare(b[0])));
}
const snapshot = {version:1, generated_at:Date.now()/1000, environment_id:cfg.t3_environment_id, complete:false, threads:[]};
try {
  const environment = unwrap(await tools.mcp__t3_code__t3_environment_links({}));
  if (environment.environmentId !== cfg.t3_environment_id) throw new Error('T3 environment mismatch');
  const initial = await listAll();
  for (let i=0; i<initial.length; i+=10) {
    const results = await Promise.allSettled(initial.slice(i, i+10).map(async t => {
      const result = unwrap(await tools.mcp__t3_code__t3_thread_read({threadId:t.threadId, limit:1, maxCharsPerItem:1, runLimit:1}));
      const r = result.thread;
      if (!r || r.threadId !== t.threadId || !Object.hasOwn(r,'worktreePath') || !Object.hasOwn(r,'activeRunId')) throw new Error('Incomplete thread metadata');
      return {thread_id:r.threadId, worktree_path:r.worktreePath, status:r.status,
              settled:r.settled, active_run_id:r.activeRunId, pending_requests:r.pendingRequestCount};
    }));
    for (const result of results) {
      if (result.status === 'fulfilled') snapshot.threads.push(result.value);
      else throw new Error('A T3 thread could not be checked');
    }
  }
  const final = await listAll();
  if (signature(initial) !== signature(final)) throw new Error('T3 inventory changed during collection');
  if (Date.now()/1000 - snapshot.generated_at > 100) throw new Error('T3 inventory collection took too long');
  snapshot.complete = true;
} catch (error) {
  // Failed metadata still allows guarded Docker cleanup; all worktrees are skipped.
  snapshot.error = 'T3 metadata collection failed or changed; worktrees must be preserved';
}
const snapshotPath = cfg.state_dir + '/t3-snapshot.json';
if (!snapshotPath.startsWith(home + '/') || snapshotPath.includes('\n')) throw new Error('State must be under the local home directory');
const payload = JSON.stringify(snapshot, null, 2) + '\n';
const patch = '*** Begin Patch\n*** Add File: ' + snapshotPath + '\n' + payload.split('\n').slice(0,-1).map(l=>'+'+l).join('\n') + '\n*** End Patch';
const saved = await tools.apply_patch(patch);
if (saved && saved.isError) throw new Error('Could not save T3 metadata');
const args = ['/usr/bin/python3', home + '/.local/share/dev-cleanup/dev_cleanup.py', '--config', configPath, '--t3-snapshot', snapshotPath];
if (cfg.apply_enabled === true) args.push('--apply');
const report = await tools.exec_command({cmd:args.map(quote).join(' '), workdir:home, yield_time_ms:1000, max_output_tokens:2000});
text({t3_inventory_complete:snapshot.complete, thread_count:snapshot.threads.length, cleanup:report});
