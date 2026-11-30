// Run the real T3 orchestration artifact with fake host tools; no host mutations.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const source = readFileSync(new URL('./daily_task.js', import.meta.url), 'utf8');
const AsyncFunction = Object.getPrototypeOf(async function(){}).constructor;
const execute = new AsyncFunction('tools', 'text', source);

async function scenario({race=false, fail=false, apply=false}={}) {
  let lists=0, commands=0, patch='', cleanup='';
  const row={threadId:'one',status:'completed',settled:true,latestRunId:'run'};
  const tools={
    mcp__t3_code__t3_environment_links: async () => ({structuredContent:{environmentId:'fixture'}}),
    exec_command: async ({cmd}) => {
      commands++;
      if (commands===1) return {exit_code:0,output:'/home/fixture\n'};
      if (commands===2) return {exit_code:0,output:JSON.stringify({state_dir:'/home/fixture/.local/state/dev-cleanup',t3_environment_id:'fixture',apply_enabled:apply})};
      cleanup=cmd;
      return {exit_code:0,output:'dry-run fixture result'};
    },
    mcp__t3_code__t3_thread_list: async () => {
      lists++;
      if (fail) throw new Error('Fixture API outage');
      return {structuredContent:{threads:[{...row,...(race && lists>1 ? {status:'running'} : {})}],total:1,nextCursor:null}};
    },
    mcp__t3_code__t3_thread_read: async () => ({structuredContent:{thread:{...row,worktreePath:'/home/fixture/tree',activeRunId:null,pendingRequestCount:0}}}),
    apply_patch: async (p) => { patch=p; return {}; },
  };
  await execute(tools, ()=>{});
  const payload=patch.split('\n').filter(l=>l.startsWith('+')).map(l=>l.slice(1)).join('\n');
  return {snapshot:JSON.parse(payload),cleanup};
}
const good=await scenario();
assert.equal(good.snapshot.complete,true);
assert.equal(good.snapshot.threads.length,1);
assert.ok(!good.cleanup.includes('--apply'));
const raced=await scenario({race:true});
assert.equal(raced.snapshot.complete,false);
assert.ok(!raced.cleanup.includes('--apply'));
const failed=await scenario({fail:true});
assert.equal(failed.snapshot.complete,false);
assert.equal(failed.snapshot.threads.length,0);
const enabled=await scenario({apply:true});
assert.ok(enabled.cleanup.includes('--apply'));
console.log('4 T3 orchestration scenarios passed.');
