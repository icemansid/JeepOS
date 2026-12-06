/* JeepOS: on-demand historical telemetry card. */

const STANDARD = new Set([
  'engine_rpm', 'vehicle_speed_mph', 'throttle_position_pct',
  'engine_load_pct', 'manifold_pressure_kpa', 'ignition_timing_deg',
  'coolant_temp_f', 'intake_temp_f', 'battery_voltage',
]);

const SVG_NS = 'http://www.w3.org/2000/svg';
const HOUR = 3600000;

const format = n => Number.isFinite(n)
  ? n.toLocaleString(undefined, {maximumFractionDigits: 2})
  : '—';

const utcInput = ms => new Date(ms).toISOString().slice(0, 16);

const utcLabel = ms =>
  new Date(ms).toISOString().slice(0, 19).replace('T', ' ') + ' UTC';

const unitLabel = u => u === 'F' ? '°F' : u === 'deg' ? '°' : u;


function valueOf(point, key) {

  const reading = point?.measurements?.[key];

  return reading
    && ['fresh', 'legacy'].includes(reading.status)
    && Number.isFinite(reading.value)
      ? reading.value : null;
}


function summarize(points, key) {

  let count = 0;
  let min = Infinity;
  let max = -Infinity;
  let mean = 0;

  for (const p of points) {

    const v = valueOf(p, key);

    if (v === null) continue;

    count++;

    min = Math.min(min, v);
    max = Math.max(max, v);

    mean += (v - mean) / count;
  }

  return {
    count,
    min: count ? min : null,
    max: count ? max : null,
    mean: count ? mean : null,
  };
}


function segments(points, key) {

  const output = [];

  let current = [];
  let previous = null;

  for (const p of points) {

    const t = Date.parse(p.timestamp);
    const v = valueOf(p, key);

    const gap = previous && (
      t - previous.t > 10000
      || t < previous.t
      || p.session_id !== previous.p.session_id
      || p.boot_id !== previous.p.boot_id
      || p.clock_quality !== previous.p.clock_quality
    );

    if (v === null || !Number.isFinite(t) || gap) {

      if (current.length) output.push(current);

      current = [];
    }

    if (v !== null && Number.isFinite(t)) {

      current.push({t, v});
    }

    previous = v === null || !Number.isFinite(t)
      ? null : {t, p};
  }

  if (current.length) output.push(current);

  return output;
}


function svgNode(name, attrs = {}, content) {

  const el = document.createElementNS(SVG_NS, name);

  for (const [k, v] of Object.entries(attrs)) {

    el.setAttribute(k, String(v));
  }

  if (content !== undefined) el.textContent = content;

  return el;
}


function chart(points, key, stats, start, end, label) {

  const svg = svgNode('svg', {
    viewBox: '0 0 600 190',
    role: 'img',
    'aria-label': label,
  });

  const x0 = 66;
  const x1 = 586;
  const y0 = 12;
  const y1 = 154;

  let low = stats.min;
  let high = stats.max;

  if (low === high) {

    const pad = Math.max(Math.abs(low) * .02, 0.1);

    low -= pad;
    high += pad;
  }

  const x = t =>
    x0 + (t - start) / (end - start) * (x1 - x0);

  const y = v =>
    y1 - (v - low) / (high - low) * (y1 - y0);

  for (let i = 0; i <= 4; i++) {

    const yy = y0 + i * (y1 - y0) / 4;

    svg.append(svgNode('line', {
      x1: x0, y1: yy, x2: x1, y2: yy,
      class: 'gridline',
    }));

    svg.append(svgNode('text', {
      x: x0 - 7,
      y: yy + 4,
      'text-anchor': 'end',
    }, format(high - i * (high - low) / 4)));
  }

  for (let i = 0; i <= 4; i++) {

    const t = start + i * (end - start) / 4;
    const xx = x(t);

    svg.append(svgNode('line', {
      x1: xx, y1: y0, x2: xx, y2: y1,
      class: 'gridline',
    }));

    svg.append(svgNode('text', {
      x: xx,
      y: 172,
      'text-anchor':
        i === 0 ? 'start' : i === 4 ? 'end' : 'middle',
    }, new Date(t).toISOString().slice(
      11,
      end - start < 20 * 60000 ? 19 : 16,
    )));
  }

  const paths = segments(points, key).map(group => {

    const d = group.map((p, i) =>
      `${i ? 'L' : 'M'}${x(p.t).toFixed(2)} ${y(p.v).toFixed(2)}`
    ).join(' ');

    return group.length === 1 ? d + ' l0.01 0' : d;
  });

  svg.append(svgNode('path', {
    d: paths.join(' '),
    class: 'trace',
  }));

  svg.append(svgNode('text', {
    x: x1,
    y: 186,
    'text-anchor': 'end',
  }, 'UTC'));

  return svg;
}


class JeepOSHistoryCard extends HTMLElement {

  constructor() {

    super();

    this.attachShadow({mode: 'open'});

    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display:block;
          color:var(--primary-text-color);
        }

        ha-card {
          padding:18px;
          box-sizing:border-box;
        }

        h2,h3,p {margin:0 0 10px}
        h2 {font-size:23px}
        h3 {font-size:16px}

        .muted {
          color:var(--secondary-text-color);
          font-size:13px;
        }

        .controls,.graphs {
          display:grid;
          grid-template-columns:
            repeat(auto-fit,minmax(min(100%,280px),1fr));
          gap:14px;
        }

        label {
          display:flex;
          flex-direction:column;
          gap:5px;
          font-size:13px;
          font-weight:500;
          min-width:0;
        }

        input,select,button {
          box-sizing:border-box;
          font:inherit;
          color:var(--primary-text-color);
          background:var(
            --card-background-color,
            var(--primary-background-color)
          );
          border:1px solid var(--divider-color);
          border-radius:8px;
          padding:9px;
          min-width:0;
          color-scheme:light dark;
        }

        button {
          cursor:pointer;
          min-height:40px;
          font-weight:600;
        }

        button.primary {
          background:var(--primary-color);
          color:var(--text-primary-color,#fff);
          border:0;
        }

        button:disabled {
          opacity:.5;
          cursor:default;
        }

        button:focus-visible,
        input:focus-visible,
        select:focus-visible {
          outline:2px solid var(--primary-color);
          outline-offset:2px;
        }

        .actions {
          display:flex;
          flex-wrap:wrap;
          gap:10px;
          margin:14px 0;
        }

        fieldset {
          border:1px solid var(--divider-color);
          border-radius:10px;
          margin:14px 0;
          padding:10px;
          min-width:0;
        }

        #metrics {
          display:grid;
          grid-template-columns:
            repeat(auto-fit,minmax(min(100%,170px),1fr));
          gap:8px;
        }

        #metrics label {
          display:flex;
          flex-direction:row;
          align-items:center;
          gap:7px;
        }

        #metrics input {
          accent-color:var(--primary-color);
        }

        #status {
          margin:12px 0;
          overflow-wrap:anywhere;
        }

        #status.error {
          color:var(--error-color,#db4437);
        }

        #status.warning {
          color:var(--warning-color,#d28b00);
        }

        .graph {
          min-width:0;
          border:1px solid var(--divider-color);
          border-radius:12px;
          padding:12px;
          overflow-wrap:anywhere;
        }

        .stats {
          display:grid;
          grid-template-columns:repeat(3,1fr);
          gap:8px;
          margin:8px 0;
          font-size:13px;
        }

        .stats strong {
          display:block;
          font-size:17px;
          font-variant-numeric:tabular-nums;
        }

        svg {
          display:block;
          width:100%;
          height:auto;
          overflow:visible;
        }

        svg text {
          fill:var(--secondary-text-color);
          font-size:11px;
        }

        .gridline {
          stroke:var(--divider-color);
          stroke-width:1;
        }

        .trace {
          fill:none;
          stroke:var(--primary-color);
          stroke-width:2;
          stroke-linecap:round;
          stroke-linejoin:round;
        }

        #inspect {
          border:1px solid var(--divider-color);
          border-radius:10px;
          padding:12px;
          margin:12px 0;
        }

        #inspect input {
          width:100%;
          accent-color:var(--primary-color);
        }

        [hidden] {display:none!important}
      </style>

      <ha-card>

        <h2 id="title">JeepOS historical telemetry</h2>

        <p class="muted">
          Recorded observations · Read-only archive · All times UTC
        </p>

        <div class="controls">

          <label>
            Vehicle / data source
            <select id="archive"></select>
          </label>

          <label>
            From (UTC)
            <input id="start" type="datetime-local">
          </label>

          <label>
            Until (UTC, exclusive)
            <input id="end" type="datetime-local">
          </label>

        </div>

        <p class="muted" id="bounds"></p>

        <fieldset>

          <legend>Measurements</legend>

          <div id="metrics"></div>

        </fieldset>

        <div class="actions">

          <button class="primary" id="load">
            Load history
          </button>

          <button id="refresh">
            Refresh archives
          </button>

        </div>

        <p id="status" role="status" aria-live="polite">
          Waiting for Home Assistant…
        </p>

        <div id="inspect" hidden>

          <label>
            Inspect recorded observation
            <input id="cursor" type="range"
              min="0" max="0" value="0">
          </label>

          <p id="sample" class="muted"></p>

        </div>

        <div class="graphs" id="graphs"></div>

      </ha-card>
    `;

    this.$ = id => this.shadowRoot.getElementById(id);

    this.$('refresh').addEventListener(
      'click',
      () => this.run(() => this.loadArchives()),
    );

    this.$('archive').addEventListener(
      'change',
      () => this.run(() => this.loadInfo()),
    );

    this.$('load').addEventListener(
      'click',
      () => this.run(() => this.loadHistory()),
    );

    this.$('cursor').addEventListener(
      'input',
      () => this.inspectPoint(),
    );

    this.started = false;
    this.busy = false;
    this.data = null;
    this.details = new Map();
  }


  setConfig(config) {

    this.$('title').textContent =
      config.title || 'JeepOS historical telemetry';
  }


  set hass(hass) {

    this._hass = hass;

    this.maybeStart();
  }


  connectedCallback() {

    this.maybeStart();
  }


  getCardSize() {

    return 8;
  }


  maybeStart() {

    if (!this.isConnected || !this._hass || this.started) {

      return;
    }

    this.started = true;

    this.run(() => this.loadArchives());
  }


  status(text, level = '') {

    this.$('status').textContent = text;
    this.$('status').className = level;
  }


  controls() {

    const ready = this.$('archive').options.length > 0;

    this.$('refresh').disabled = this.busy;
    this.$('archive').disabled = this.busy || !ready;
    this.$('load').disabled = this.busy || !ready;

    for (const input of this.shadowRoot.querySelectorAll(
      '#metrics input,#start,#end'
    )) {

      input.disabled = this.busy || !ready;
    }
  }


  async run(work) {

    if (this.busy || !this._hass) return;

    this.busy = true;

    this.controls();

    try {

      await work();

    } catch (error) {

      this.status(
        error?.message || 'Historical request failed',
        'error',
      );

    } finally {

      this.busy = false;
      this.controls();
    }
  }


  ws(type, params = {}) {

    return this._hass.callWS({
      type: `jeepos/archive/${type}`,
      ...params,
    });
  }


  resetResults() {

    this.$('graphs').replaceChildren();
    this.$('inspect').hidden = true;

    this.details.clear();

    this.data = null;
  }


  async loadArchives() {

    this.resetResults();

    this.$('bounds').textContent = '';

    const existing = this.$('archive').value;

    this.$('archive').replaceChildren();
    this.$('metrics').replaceChildren();

    this.status('Loading configured archives…');

    const result = await this.ws('list');

    for (const a of result.archives) {

      const option = document.createElement('option');

      option.value = a.entry_id;

      option.textContent = `${a.device} — ${
        a.source === 'simulator' ? 'SIMULATED' : 'Vehicle (OBD)'
      }`;

      this.$('archive').append(option);
    }

    if (!result.archives.length) {

      this.status('No enabled JeepOS archives configured.');

      return;
    }

    if (result.archives.some(a => a.entry_id === existing)) {

      this.$('archive').value = existing;
    }

    for (const [key, meta] of Object.entries(
      result.measurements
    )) {

      const label = document.createElement('label');
      const input = document.createElement('input');

      input.type = 'checkbox';
      input.value = key;
      input.checked = STANDARD.has(key);

      label.append(
        input,
        document.createTextNode(meta.label),
      );

      this.$('metrics').append(label);
    }

    this.controls();

    await this.loadInfo();
  }


  async loadInfo() {

    this.resetResults();

    this.$('bounds').textContent = '';
    this.$('start').value = '';
    this.$('end').value = '';

    const entry_id = this.$('archive').value;

    this.status('Loading archive date bounds…');

    const info = await this.ws('info', {entry_id});

    if (
      !info.count
      || !info.first_observation
      || !info.last_observation
    ) {

      this.status('No observations archived yet.');

      return;
    }

    const first = Date.parse(info.first_observation);
    const last = Date.parse(info.last_observation);

    if (!Number.isFinite(first) || !Number.isFinite(last)) {

      throw new Error('Invalid archive timestamps');
    }

    this.$('bounds').textContent =
      `${format(info.count)} archived observations · `
      + `${utcLabel(first)} to ${utcLabel(last)}`;

    const end = Math.floor(last / 60000) * 60000 + 60000;

    this.$('start').value = utcInput(
      Math.max(
        Math.floor(first / 60000) * 60000,
        end - HOUR,
      )
    );

    this.$('end').value = utcInput(end);

    await this.loadHistory();
  }


  async loadHistory() {

    this.resetResults();

    const start = Date.parse(
      this.$('start').value + 'Z'
    );

    const end = Date.parse(
      this.$('end').value + 'Z'
    );

    const measurements = [
      ...this.shadowRoot.querySelectorAll(
        '#metrics input:checked'
      ),
    ].map(el => el.value);

    if (
      !Number.isFinite(start)
      || !Number.isFinite(end)
      || end <= start
      || end - start > 24 * HOUR
    ) {

      throw new Error(
        'Select a valid UTC time range of up to 24 hours.'
      );
    }

    if (!measurements.length) {

      throw new Error('Select at least one measurement.');
    }

    this.status('Reading historical observations…');

    const result = await this.ws('query', {
      entry_id: this.$('archive').value,
      start: new Date(start).toISOString(),
      end: new Date(end).toISOString(),
      measurements,
      limit: 5000,
    });

    this.renderResults(result, start, end);
  }


  renderResults(result, start, end) {

    this.data = result;

    const points = result.points;

    if (!points.length) {

      this.status('No observations in the selected time range.');

      return;
    }

    const unverified = points.filter(
      p => p.clock_quality === 'unverified'
    ).length;

    const messages = [
      `${format(points.length)} observations displayed`,
      result.source === 'simulator'
        ? 'SIMULATED DATA' : 'Vehicle (OBD)',
      `${utcLabel(start)} to ${utcLabel(end)}`,
    ];

    if (unverified) {

      messages.push(
        `${unverified} unverified clock timestamps`
      );
    }

    if (result.truncated) {

      messages.push(
        'Partial results: narrow the time range to see all records'
      );
    }

    this.status(
      messages.join(' · '),
      result.truncated || unverified ? 'warning' : '',
    );

    for (const [key, meta] of Object.entries(
      result.measurements
    )) {

      const stats = summarize(points, key);

      const section = document.createElement('section');

      section.className = 'graph';

      const heading = document.createElement('h3');

      heading.textContent =
        `${meta.label} (${unitLabel(meta.unit)})`;

      section.append(heading);

      if (stats.count) {

        const values = document.createElement('div');

        values.className = 'stats';

        for (const [label, value] of [
          ['Min', stats.min],
          ['Sample avg', stats.mean],
          ['Max', stats.max],
        ]) {

          const cell = document.createElement('div');
          const number = document.createElement('strong');

          cell.textContent = label;
          number.textContent = format(value);

          cell.append(number);
          values.append(cell);
        }

        section.append(
          values,
          chart(
            points,
            key,
            stats,
            start,
            end,
            heading.textContent,
          ),
        );

      } else {

        const p = document.createElement('p');

        p.className = 'muted';
        p.textContent = 'No valid readings in this range.';

        section.append(p);
      }

      const detail = document.createElement('p');

      detail.className = 'muted';

      section.append(detail);

      this.details.set(key, detail);

      this.$('graphs').append(section);
    }

    this.$('inspect').hidden = false;

    this.$('cursor').max = String(points.length - 1);
    this.$('cursor').value = '0';

    this.inspectPoint();
  }


  inspectPoint() {

    const point = this.data?.points[
      Number(this.$('cursor').value)
    ];

    if (!point) return;

    this.$('sample').textContent =
      `${point.timestamp} · `
      + `${point.clock_quality} · `
      + `${point.connection_state}`;

    for (const [key, detail] of this.details) {

      const reading = point.measurements[key];

      detail.textContent =
        `Selected: ${format(valueOf(point, key))} `
        + `${unitLabel(this.data.measurements[key].unit)}`
        + ` · ${reading?.status || 'unavailable'}`;
    }
  }
}


if (!customElements.get('jeepos-history-card')) {

  customElements.define(
    'jeepos-history-card',
    JeepOSHistoryCard,
  );
}
