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
  longGap: tripPositions(points.map(p => ({...p,measurements:{
    gps_latitude:{value:44,status:'fresh'},gps_longitude:{value:-98,status:'fresh'}
  }}))).tracks.length,
  choose: vehicleArchive, scale: gaugeScale, angle: gaugeAngle,
  count: Object.keys(DIALS).length, defaults: STANDARD.size,
  zero: valueOf(points[0], 'engine_rpm'),
  invalid: valueOf(points[1], 'engine_rpm'),
  time: parseCentralInput(
    centralInput(Date.UTC(2026, 11, 6, 18, 42))
  ),
  tracks: tripPositions(points.map((p,i) => ({...p,measurements:{
    gps_latitude:{value:44,status:i===1?'stale':'fresh'},
    gps_longitude:{value:-98,status:'fresh'},
  }}))).tracks.length,
  card: JeepOSHistoryCard,
};
`, context);

const r = context.result;

assert.equal(r.tracks, 3);
assert.equal(r.stats.count, 3);
assert.equal(r.stats.min, 0);
assert.equal(r.stats.max, 3);
assert.ok(Math.abs(r.stats.mean - 5/3) < 1e-12);
assert.equal(r.longGap, 2);
assert.equal(r.count,18);
assert.equal(r.defaults,6);
const simulator = {source:'simulator',device:'wrangler'};
const real = {source:'obd',device:'Wrangler'};
const other = {source:'obd',device:'test'};
assert.equal(r.choose([simulator,other,real]),real);
assert.equal(r.choose([simulator]),null);
assert.equal(r.choose([other]),other);
assert.throws(() => r.choose([other,{source:'obd',device:'second'}]),/Multiple OBD/);
const scale = r.scale('short_fuel_trim_1_pct',{count:1,min:-10,max:20});
assert.equal(r.angle(0,scale,false),0);
assert.ok(r.angle(-5,scale,false) < 0);
assert.ok(r.angle(5,scale,false) > 0);
assert.equal(r.angle(360,scale,true),0);
assert.equal(r.angle(-90,scale,true),270);
const expanded = r.scale('gps_altitude_ft',{count:2,min:-101,max:12700});
assert.ok(expanded.min<=-101 && expanded.max>=12700);
assert.ok(expanded.steps<=9);
assert.ok(!source.includes('id="archive"'));
assert.ok(!source.includes('zoomToRange'));
console.log('PASS: OBD selection, gauge ranges, compass, and trim scales');
assert.equal(r.zero, 0);
assert.equal(r.invalid, null);
assert.equal(r.time, Date.UTC(2026, 11, 6, 18, 42));

console.log('PASS: Numeric statistics');
console.log('PASS: Zero readings preserved');
console.log('PASS: Stale readings excluded');
console.log('PASS: Recording gaps preserved');
console.log('PASS: Central timestamp conversion');

const card = Object.create(r.card.prototype);

const elements = {
  start: {value: ''},
  end: {value: ''},

  bounds: {textContent: ''},
};

card.$ = id => elements[id];
card.archive = {entry_id: 'example'};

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
    '2026-12-06T12:42:00',
  );

  assert.equal(
    elements.end.value,
    '2026-12-06T12:47:00',
  );

  console.log('PASS: Automatic archive date selection');
  console.log('PASS: Final observation included');
  console.log('PASS: Dashboard logic validation');

})().catch(error => {

  console.error(error);

  process.exitCode = 1;
});
