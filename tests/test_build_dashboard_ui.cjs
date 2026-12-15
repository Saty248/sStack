// Run with a path to an existing jsdom installation; no runtime dependency.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM, VirtualConsole } = require(process.argv[2] || 'jsdom');
const html = fs.readFileSync(path.join(__dirname, '../build_dashboard/index.html'), 'utf8');

function fixture(job, serverTime = 4000) {
  return {
    server_time: serverTime, observed_at: 3995, counts: { queued: 0 },
    active: [job], queued: [], recent: [], averages: [], resources: {}, overall: null,
  };
}

function job(extra = {}) {
  return {
    id: 'a'.repeat(32), state: 'preparing', created: 1000, started: null,
    finished: null, updated: 3999, elapsed_seconds: null,
    waiting_seconds: 3000, heartbeat_age_seconds: 1,
    command: { label: 'test', threads: '2', modules: 'all reactor modules', tests: '', profiles: '' },
    historical: { mean_seconds: 47, count: 6 }, ...extra,
  };
}

async function page(initial) {
  let data = initial, monotonic = 0;
  const intervals = new Map(), errors = [], console = new VirtualConsole();
  console.on('jsdomError', error => errors.push(error.message));
  const dom = new JSDOM(html, {
    url: 'https://builds.satylabs.com/', runScripts: 'dangerously', virtualConsole: console,
    beforeParse(window) {
      window.performance.now = () => monotonic;
      window.AbortSignal.timeout = () => undefined;
      window.setInterval = (callback, delay) => { intervals.set(delay, callback); return delay; };
      window.fetch = async url => ({ ok: true, json: async () => url === '/api/status' ? data : { lines: [], updated: 1 } });
    },
  });
  const settle = () => new Promise(resolve => setTimeout(resolve, 0));
  await settle();
  return {
    dom, errors,
    clock(kind) { const node = dom.window.document.querySelector(`[data-clock="${kind}"]`); assert(node, `Missing visible ${kind} timer`); return node.textContent; },
    tick(seconds) { monotonic += seconds * 1000; intervals.get(1000)(); },
    async refresh(next) { data = next; dom.window.document.getElementById('refresh').click(); await settle(); },
  };
}

(async () => {
  const first = await page(fixture(job()));
  let reloaded, hours;
  try {
    assert.equal(first.clock('total'), '50m 00s');
    assert.equal(first.clock('execution'), 'Not started');
    assert.equal(first.dom.window.document.querySelector('#active .track'), null);
    first.tick(5);
    assert.equal(first.clock('total'), '50m 05s');
    assert.equal(first.clock('execution'), 'Not started');
    await first.refresh(fixture(job(), 4010));
    assert.equal(first.clock('total'), '50m 10s');
    assert.equal(first.clock('execution'), 'Not started');
    reloaded = await page(fixture(job(), 4010));
    assert.equal(reloaded.clock('total'), '50m 10s');
    assert.equal(reloaded.clock('execution'), 'Not started');
    await first.refresh(fixture(job({ state: 'running', started: 4020, elapsed_seconds: 10 }), 4030));
    assert.equal(first.clock('total'), '50m 30s');
    assert.equal(first.clock('execution'), '0m 10s');
    assert.equal(first.clock('waiting'), '50m 20s');
    first.tick(5);
    assert.equal(first.clock('execution'), '0m 15s');
    assert.equal(first.clock('waiting'), '50m 20s');
    await first.refresh(fixture(job({ state: 'cleaning', started: 4020, finished: 4040 }), 4050));
    first.tick(100);
    assert.equal(first.clock('total'), '50m 40s');
    assert.equal(first.clock('execution'), '0m 20s');
    hours = await page(fixture(job(), 10000));
    assert.equal(hours.clock('total'), '2h 30m 00s');
    hours.tick(4);
    assert.equal(hours.clock('total'), '2h 30m 04s');
    assert.deepEqual(first.errors, []);
    assert.deepEqual(reloaded.errors, []);
    process.stdout.write('PASS preparing, refresh, reload, cached observation, execution transition, frozen wait and finished clocks\n');
    const secondJob = job({ id: 'b'.repeat(32), state: 'running', started: 3990 });
    const concurrent = await page({ ...fixture(job({ state: 'running', started: 3980 })), active: [job({ state: 'running', started: 3980 }), secondJob] });
    try {
      assert.equal(concurrent.dom.window.document.querySelectorAll('#active .active-build').length, 2);
      assert.match(concurrent.dom.window.document.querySelector('#active').textContent, /aaaaaaaaaaaa/);
      assert.match(concurrent.dom.window.document.querySelector('#active').textContent, /bbbbbbbbbbbb/);
      assert.match(concurrent.dom.window.document.querySelector('header p').textContent, /Up to two builds/);
      process.stdout.write('PASS two concurrent builds render as separate active cards\n');
    } finally {
      concurrent.dom.window.close();
    }
  } finally {
    first.dom.window.close();
    if (reloaded) reloaded.dom.window.close();
    if (hours) hours.dom.window.close();
  }
})().catch(error => { process.stderr.write(error.stack + '\n'); process.exitCode = 1; });
