'use strict';

const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');

const source = fs.readFileSync(
  'deployment/home-assistant/jeepos-history.js',
  'utf8',
);

const context = {
  HTMLElement: class {},
  customElements: {
    get() {},
    define() {},
  },
};

vm.runInNewContext(source + `
const points = [0, 1, 2, 20].map((n, i) => ({
  timestamp: new Date(
    Date.UTC(2026, 11, 6, 18, 42, n)
  ).toISOString(),
  session_id: 'session',
  boot_id: 'boot',
  clock_quality: i === 3 ? 'unverified' : 'ntp',
  measurements: {
    engine_rpm: {
      status: i === 1 ? 'stale' : 'fresh',
      value: i === 1 ? 999 : i,
    },
  },
}));

globalThis.result = {
  stats: summarize(points, 'engine_rpm'),
  groups: segments(points, 'engine_rpm'),
  zero: valueOf(points[0], 'engine_rpm'),
  invalid: valueOf(points[1], 'engine_rpm'),
  time: Date.parse(
    utcInput(Date.UTC(2026, 11, 6, 18, 42)) + 'Z'
  ),
  card: JeepOSHistoryCard,
};
`, context);

const r = context.result;

assert.equal(r.stats.count, 3);
assert.equal(r.stats.min, 0);
assert.equal(r.stats.max, 3);
assert.ok(Math.abs(r.stats.mean - 5/3) < 1e-12);
assert.equal(r.groups.length, 3);
assert.equal(r.zero, 0);
assert.equal(r.invalid, null);
assert.equal(r.time, Date.UTC(2026, 11, 6, 18, 42));

console.log('PASS: Numeric statistics');
console.log('PASS: Zero readings preserved');
console.log('PASS: Stale readings excluded');
console.log('PASS: Recording gaps preserved');
console.log('PASS: UTC timestamp conversion');

const card = Object.create(r.card.prototype);

const elements = {
  start: {value: ''},
  end: {value: ''},
  archive: {value: 'example'},
  bounds: {textContent: ''},
};

card.$ = id => elements[id];

card.resetResults = () => {};
card.status = () => {};

card.ws = async (type, params) => {

  assert.equal(type, 'info');
  assert.equal(params.entry_id, 'example');

  return {
    count: 2,
    first_observation: '2026-12-06T18:42:41.042686+00:00',
    last_observation: '2026-12-06T18:46:50.042686+00:00',
  };
};

card.loadHistory = async () => {};

(async () => {

  await card.loadInfo();

  assert.equal(
    elements.start.value,
    '2026-12-06T18:42',
  );

  assert.equal(
    elements.end.value,
    '2026-12-06T18:47',
  );

  console.log('PASS: Automatic archive date selection');
  console.log('PASS: Final observation included');
  console.log('PASS: Dashboard logic validation');

})().catch(error => {

  console.error(error);

  process.exitCode = 1;
});
