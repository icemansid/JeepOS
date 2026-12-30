/* JeepOS 0.4.0 | Wrangler trip history and instruments */

const SVG_NS = 'http://www.w3.org/2000/svg';
const HOUR = 3600000;

const format = n => Number.isFinite(n)
  ? n.toLocaleString(undefined, {maximumFractionDigits: 2})
  : '—';

// Central Time is used for display and date controls; archive queries remain UTC.
const CENTRAL_TIME_ZONE = 'America/Chicago';
const centralFormatter = new Intl.DateTimeFormat('en-US', {
  timeZone: CENTRAL_TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23',
  timeZoneName: 'short',
});

function centralParts(ms) {
  return Object.fromEntries(
    centralFormatter.formatToParts(new Date(ms))
      .map(({type, value}) => [type, value])
  );
}

function centralIso(ms) {
  const p = centralParts(ms);
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}:${p.second}`;
}

const centralInput = ms => centralIso(ms);

function centralLabel(ms) {
  if (!Number.isFinite(ms)) return 'Invalid timestamp';
  return centralIso(ms).replace('T', ' ') + ' ' + centralParts(ms).timeZoneName;
}

function parseCentralInput(value, originalMs) {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$/.test(value)) return NaN;
  if (value.length === 16) value += ':00';

  // Preserve the exact instant of an untouched, automatically populated
  // field, even during the repeated hour when daylight saving time ends.
  if (Number.isFinite(originalMs) && centralInput(originalMs) === value) {
    return originalMs;
  }

  const candidates = ['-05:00', '-06:00']
    .map(offset => Date.parse(value + offset))
    .filter(ms => Number.isFinite(ms) && centralInput(ms) === value)
    .sort((a, b) => a - b);

  // Reject nonexistent spring-forward times; use the earlier occurrence
  // for an ambiguous manually entered fall-back time.
  return candidates.length ? candidates[0] : NaN;
}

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


function svgNode(name, attrs = {}, content) {

  const el = document.createElementNS(SVG_NS, name);

  for (const [k, v] of Object.entries(attrs)) {

    el.setAttribute(k, String(v));
  }

  if (content !== undefined) el.textContent = content;

  return el;
}


// Scale bounds, number of major intervals, decimal places and face label.
// The scales describe display ranges only, not engine limits.
const DIALS = {
  vehicle_speed_mph: [0, 100, 10, 1, 'Vehicle speed'],
  engine_rpm: [0, 6000, 6, 0, 'Engine RPM'],
  gps_speed_mph: [0, 100, 10, 1, 'GPS speed'],
  coolant_temp_f: [0, 280, 7, 1, 'Coolant temp'],
  battery_voltage: [8, 18, 5, 2, 'Battery voltage'],
  throttle_position_pct: [0, 100, 5, 1, 'Throttle'],
  engine_load_pct: [0, 100, 5, 1, 'Engine load'],
  manifold_pressure_kpa: [0, 120, 6, 1, 'Manifold pressure'],
  ignition_timing_deg: [-30, 60, 6, 1, 'Ignition timing'],
  intake_temp_f: [-40, 200, 6, 1, 'Intake temp'],
  gps_altitude_ft: [0, 4000, 4, 0, 'GPS elevation MSL'],
  gps_course_deg: [0, 360, 8, 1, 'GPS course'],
  gps_hacc_ft: [0, 60, 6, 1, 'GPS horiz. accuracy'],
  gps_satellites: [0, 20, 5, 0, 'GPS satellites'],
  short_fuel_trim_1_pct: [-30, 30, 6, 1, 'Short trim B1'],
  long_fuel_trim_1_pct: [-30, 30, 6, 1, 'Long trim B1'],
  short_fuel_trim_2_pct: [-30, 30, 6, 1, 'Short trim B2'],
  long_fuel_trim_2_pct: [-30, 30, 6, 1, 'Long trim B2'],
};
const STANDARD = new Set(Object.keys(DIALS).slice(0, 6));

function vehicleArchive(archives) {
  const obd = archives.filter(a => a.source === 'obd');
  const matches = obd.filter(a => a.device?.toLowerCase() === 'wrangler');
  if (matches.length === 1) return matches[0];
  if (obd.length === 1) return obd[0];
  if (obd.length > 1) throw new Error('Multiple OBD archives found. Unable to identify the Wrangler.');
  return null;
}

function gaugeScale(key, stats) {
  const [min,max,steps,digits,label] = DIALS[key] || [0,100,5,1,key];
  if (key === 'gps_course_deg' || !stats.count) return {min,max,steps,digits,label};
  // Expand off-scale values in whole divisions once per trip. Never clip the readout.
  let step = (max-min)/steps;
  if (stats.min >= min && stats.max <= max) return {min,max,steps,digits,label};
  const lo = Math.min(min, stats.min), hi = Math.max(max, stats.max);
  while (Math.ceil(hi/step) - Math.floor(lo/step) > 9) step *= 2;
  const first = Math.floor(lo/step), last = Math.ceil(hi/step);
  return {min:first*step, max:last*step, steps:last-first, digits, label};
}

function gaugeAngle(value, scale, compass) {
  if (compass) return (value % 360 + 360) % 360;
  const fraction = (value - scale.min) / (scale.max - scale.min);
  return -122 + Math.min(1, Math.max(0, fraction)) * 244;
}

function makeGauge(key, meta, stats) {
  const scale = gaugeScale(key, stats);
  const {min,max,steps,digits,label} = scale;
  const compass = key === 'gps_course_deg';
  const section = document.createElement('section');
  section.className = 'instrument';
  section.dataset.key = key;
  section.setAttribute('role', 'img');
  const face = document.createElement('div');
  face.className = 'bezel';
  const svg = svgNode('svg', {viewBox:'-100 -100 200 200', 'aria-hidden':'true'});
  const polar = (r, angle) => {
    const a = angle * Math.PI / 180;
    return [r*Math.sin(a), -r*Math.cos(a)];
  };
  function arc(a, b) {
    return 'M' + polar(87,a) + ' A87,87 0 ' + (b-a>180?1:0) + ' 1 ' + polar(87,b);
  }
  const ring = svgNode('path', {d:arc(compass?0:-122,compass?359.99:122),
    stroke:'#3d474c', 'stroke-width':4, fill:'none'});
  const lit = svgNode('path', {stroke:'#ffb440', 'stroke-width':4, fill:'none'});
  svg.append(ring,lit);
  const divisions = compass ? 6 : 5;
  const count = steps * divisions;
  for (let i=0; i<=count-(compass?1:0); i++) {
    const major = i % divisions === 0;
    const angle = compass ? 360*i/count : -122 + 244*i/count;
    const [x1,y1] = polar(82,angle);
    const [x2,y2] = polar(major?71:77,angle);
    svg.append(svgNode('line',{x1,y1,x2,y2,stroke:major?'#f8f7ec':'#8d999e',
      'stroke-width':major?2.5:1.25}));
    if (!major) continue;
    const value = Math.round(min + (max-min)*i/count);
    const text = compass ? ['N','NE','E','SE','S','SW','W','NW'][i/divisions]
      : key === 'engine_rpm' ? (value ? (value/1000)+'k' : '0')
      : Math.abs(value)>=1000 ? (value/1000)+'k' : String(value);
    const [x,y] = polar(59,angle);
    svg.append(svgNode('text',{x,y:y+4.5,'text-anchor':'middle',
      'font-size':text.length>3 ? 11 : 13.5,'font-weight':650,
      fill:compass && i===0?'#ffc060':'#e3e8e9'},text));
  }
  const needle = svgNode('g');
  needle.append(
    svgNode('path',{d:'M-3.4,15 L-1,-80 L1,-80 L3.4,15Z',fill:'#ff5632'}),
    svgNode('path',{d:'M0,0 L0,-79 L1,-79 L3,0Z',fill:'#ffb473'}),
  );
  svg.append(needle);
  svg.append(svgNode('circle',{r:10,fill:'#080c0e',stroke:'#59646b','stroke-width':1.4}),
    svgNode('circle',{r:5.6,fill:'#313a40'}));
  const unit = unitLabel(meta.unit);
  const y = compass ? 6 : 59;
  const readout = svgNode('text',{x:0,y,fill:'#ffc066','font-weight':700,
    'text-anchor':'middle','font-family':'ui-monospace,Consolas,monospace'});
  const state = svgNode('text',{x:0,y:compass?42:76,fill:'#d4dade',
    'text-anchor':'middle','font-weight':600,'font-size':10});
  if (!compass) svg.append(svgNode('path',{d:'M-31 38H31',stroke:'#45505a','stroke-width':1}));
  if (compass) {
    svg.append(svgNode('circle',{r:36,fill:'#11191e',stroke:'#3a464e'}));
    state.setAttribute('y',21);
  }
  svg.append(readout,state);
  face.append(svg);
  const name = document.createElement('div');
  name.className='dial-name';
  name.textContent=label;
  section.append(face,name);
  section.title = meta.label + (stats.count
    ? ' · Min ' + format(stats.min) + ' · Max ' + format(stats.max) + ' ' + unitLabel(meta.unit)
    : ' · No valid readings in this range');
  function update(p) {
    const v = valueOf(p,key);
    const ok = v !== null;
    const status = p.measurements?.[key]?.status || 'unavailable';
    const angle = ok ? gaugeAngle(v,scale,compass) : 0;
    needle.style.display = ok ? '' : 'none';
    needle.setAttribute('transform','rotate('+angle+')');
    lit.setAttribute('d', ok && !compass && angle>-122 ? arc(-122,angle) : '');
    const text = ok ? v.toFixed(digits) + (compass ? '°' : '') : '—';
    readout.textContent = text;
    readout.setAttribute('font-size',compass ? 18 : Math.min(26, 132/text.length));
    state.setAttribute('font-size',ok && !compass ? 12 : 9.5);
    state.setAttribute('letter-spacing',ok ? 1.2 : .25);
    state.textContent = ok ? (compass ? '' : ['rpm','mph','sat'].includes(unit) ? unit.toUpperCase() : unit) :
      (['stale','unsupported','invalid'].includes(status)? status.toUpperCase() : 'NO DATA');
    section.classList.toggle('missing', !ok);
    section.setAttribute('aria-label',meta.label+' '+(ok?text+(compass?'':' '+unit):state.textContent));
  }
  return {section, update};
}

const coordinates = new Set(['gps_latitude', 'gps_longitude']);

function tripPositions(points) {
  const tracks = [];
  let previous;
  const fixes = points.map((p, index) => {
    const lat = valueOf(p, 'gps_latitude');
    const lon = valueOf(p, 'gps_longitude');
    const time = Date.parse(p.timestamp);
    if (lat === null || lon === null || Math.abs(lat) > 85.05112878
        || Math.abs(lon) > 180 || !Number.isFinite(time)) {
      previous = null;
      return null;
    }
    let x = (lon + 180) / 360;
    if (previous) x += Math.round(previous.x - x);
    const y = (1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2;
    if (!previous || time - previous.time > 10000 || time < previous.time
        || p.session_id !== previous.p.session_id || p.boot_id !== previous.p.boot_id) {
      tracks.push([]);
    }
    previous = {x, y, lat, lon, index, time, p};
    tracks.at(-1).push(previous);
    return previous;
  });
  return {fixes, tracks};
}

// The street layer is optional. Only request tiles visible in the current
// viewport, and keep the local GPS overlay usable without a tile server.
function streetLayer(card, pane, roads) {
  const notice = card.$('tile-error');
  const credit = card.$('credit');
  const visible = new Map();
  let timer, pending;

  function cancel() {
    clearTimeout(timer);
    pending?.abort();
    pending = null;
  }

  function unavailable(status) {
    cancel();
    visible.clear();
    roads.checked = false;
    credit.hidden = true;
    pane.querySelector('.streets')?.remove();
    const reason = status ? ' (HTTP ' + status + ')' : '';
    notice.textContent = 'Street tiles unavailable' + reason +
      '. Requests stopped. You can still inspect the GPS track and gauges.';
    notice.hidden = false;
  }

  async function load(tiles, signal) {
    const queue = [...tiles].filter(([url]) => !visible.has(url));
    // Check the center tile first. On a denial do not request the rest.
    queue.sort((a,b) => a[1].distance - b[1].distance);
    async function next() {
      const [url, tile] = queue.shift();
      try {
        const response = await fetch(url, {
          signal, mode:'cors', credentials:'omit', cache:'default',
          referrerPolicy:'strict-origin',
        });
        if (signal.aborted) return;
        // A blocked response can itself be a decodable PNG.
        if (!response.ok) return unavailable(response.status);
        const bitmap = await createImageBitmap(await response.blob());
        try {
          if (signal.aborted) return;
          for (const canvas of tile.canvases) {
            canvas.getContext('2d').drawImage(bitmap, 0, 0, 256, 256);
          }
          visible.set(url, tile.canvases[0]);
        } finally {
          bitmap.close();
        }
      } catch {
        if (!signal.aborted) unavailable();
      }
    }
    if (queue.length) await next();
    async function worker() {
      while (!signal.aborted && queue.length) await next();
    }
    await Promise.all([worker(), worker()]);
  }

  function draw(zoom, x0, y0, width, height) {
    cancel();
    credit.hidden = !roads.checked;
    if (!roads.checked) {
      visible.clear();
      return;
    }
    notice.hidden = true;
    if (!['http:', 'https:'].includes(location.protocol)) return unavailable();
    const layer = document.createElement('div');
    layer.className = 'streets';
    layer.setAttribute('aria-hidden','true');
    pane.append(layer);
    const tiles = new Map();
    const n = 2 ** zoom;
    for (let i = Math.floor(x0 / 256); i * 256 < x0 + width; i++) {
      for (let j = Math.max(0, Math.floor(y0 / 256)); j < n && j * 256 < y0 + height; j++) {
        const url = 'https://tile.openstreetmap.org/' + zoom + '/' + ((i%n+n)%n) + '/' + j + '.png';
        const left = i*256 - x0, top = j*256 - y0;
        const distance = Math.hypot(left+128-width/2, top+128-height/2);
        const tile = tiles.get(url) || {canvases:[], distance};
        tile.distance = Math.min(tile.distance, distance);
        tiles.set(url, tile);
        const prior = visible.get(url);
        const canvas = prior && !tile.canvases.length ? prior : document.createElement('canvas');
        if (canvas !== prior) {
          canvas.width = canvas.height = 256;
          if (prior) canvas.getContext('2d').drawImage(prior, 0, 0);
        }
        canvas.style.cssText = 'position:absolute;left:' + left + 'px;top:' + top + 'px';
        tile.canvases.push(canvas);
        layer.append(canvas);
      }
    }
    for (const url of visible.keys()) if (!tiles.has(url)) visible.delete(url);
    timer = setTimeout(() => {
      if (!layer.isConnected) return;
      pending = new AbortController();
      load(tiles, pending.signal);
    }, 220);
  }
  return {draw, cancel};
}

function tripMap(card, points) {
  const {fixes, tracks} = tripPositions(points);
  const valid = fixes.filter(Boolean);
  const box = card.$('trip');
  const pane = card.$('map');
  const info = card.$('position');
  box.hidden = false;
  box.classList.toggle('empty', !valid.length);
  if (!valid.length) {
    info.textContent = 'No GPS positions in this range. OBD gauges remain available.';
    return null;
  }
  const xs = valid.map(f => f.x), ys = valid.map(f => f.y);
  const left = Math.min(...xs), right = Math.max(...xs);
  const top = Math.min(...ys), bottom = Math.max(...ys);
  let zoom, cx, cy, current, svg, dot, scale, width, height;
  const roads = card.$('roads');
  const streets = streetLayer(card, pane, roads);
  card.$('fixes').textContent = valid.length.toLocaleString() + ' positions';
  function fit() {
    width = Math.max(220, pane.clientWidth);
    height = Math.max(200, pane.clientHeight);
    cx = (left + right) / 2;
    cy = (top + bottom) / 2;
    zoom = Math.max(0, Math.min(18, Math.floor(Math.log2(Math.min(
      (width - 76) / (right - left), (height - 76) / (bottom - top)
    ) / 256))));
    draw();
  }
  const X = f => (f.x - cx) * scale + width / 2;
  const Y = f => (f.y - cy) * scale + height / 2;
  function marker() {
    dot.style.display = current ? '' : 'none';
    if (current) {
      dot.setAttribute('cx', X(current));
      dot.setAttribute('cy', Y(current));
    }
  }
  function draw() {
    pane.replaceChildren();
    scale = 256 * 2 ** zoom;
    streets.draw(zoom, cx * scale - width / 2, cy * scale - height / 2, width, height);
    svg = svgNode('svg', {viewBox:'0 0 ' + width + ' ' + height,
      role:'img', 'aria-label':'North-up trip map. Select a route point or use the observation slider.'});
    const line = tracks.map(track => 'M' + track.map(
      f => X(f).toFixed(2) + ',' + Y(f).toFixed(2)).join('L')).join('');
    for (const [stroke, w] of [['#0b2536', 7], ['#34d5ea', 3.5]]) {
      svg.append(svgNode('path', {d:line, stroke, 'stroke-width':w,
        'stroke-linejoin':'round', 'stroke-linecap':'round', fill:'none'}));
    }
    for (const track of tracks) {
      if (track.length === 1) svg.append(svgNode('circle',
        {cx:X(track[0]), cy:Y(track[0]), r:3, fill:'#34d5ea'}));
    }
    for (const [f, fill, label] of [[valid[0],'#6eefaa','Start'],[valid.at(-1),'#ff846f','End']]) {
      const node = svgNode('circle', {cx:X(f),cy:Y(f),r:6,fill,stroke:'#0b2536','stroke-width':2});
      node.append(svgNode('title', {}, label));
      svg.append(node);
    }
    dot = svgNode('circle', {r:8, fill:'#ffbf42',stroke:'#fff','stroke-width':3});
    svg.append(dot);
    pane.append(svg);
    marker();
    svg.onclick = ev => {
      const rect = svg.getBoundingClientRect();
      const x = (ev.clientX - rect.left) * width / rect.width;
      const y = (ev.clientY - rect.top) * height / rect.height;
      let best = 28, nearest;
      for (const f of valid) {
        const distance = Math.hypot(X(f)-x,Y(f)-y);
        if (distance < best) { best = distance; nearest = f; }
      }
      if (nearest) {
        card.$('cursor').value = String(nearest.index);
        card.inspectPoint();
      }
    };
    const feet = 40075016.686 / Math.cosh(Math.PI * (1-2*cy)) / scale / .3048;
    const unit = feet*90 >= 5280 ? 5280 : 1;
    const max = feet*90/unit;
    const power = 10 ** Math.floor(Math.log10(max));
    const distance = [5,2,1].find(k => k*power <= max)*power;
    const bar = card.$('scale');
    bar.style.width = distance*unit/feet + 'px';
    bar.textContent = format(distance) + (unit === 1 ? ' ft' : ' mi');
    card.$('closer').disabled = zoom >= 19;
    card.$('farther').disabled = zoom === 0;
  }
  for (const [id, step] of [['closer',1],['farther',-1]]) {
    card.$(id).onclick = () => {
      if (current) {cx = current.x; cy = current.y;}
      zoom = Math.max(0, Math.min(19, zoom+step));
      draw();
    };
  }
  roads.onchange = draw;
  card.$('fit').onclick = fit;
  fit();
  const observer = new ResizeObserver(() => {
    if (pane.clientWidth && pane.clientWidth !== width) fit();
  });
  observer.observe(pane);
  return {
    connect() {
      observer.observe(pane);
      if (roads.checked) draw();
    },
    disconnect() {
      observer.disconnect();
      streets.cancel();
    },
    select(index) {
      current = fixes[index];
      if (current && (X(current)<0 || X(current)>width || Y(current)<0 || Y(current)>height)) {
        cx = current.x; cy = current.y;
        draw();
      }
      marker();
      info.textContent = current ? [
        current.lat.toFixed(6) + ', ' + current.lon.toFixed(6),
        format(valueOf(current.p,'gps_speed_mph')) + ' mph',
        format(valueOf(current.p,'gps_altitude_ft')) + ' ft MSL',
        format(valueOf(current.p,'gps_satellites')) + ' satellites',
      ].join('   ·   ') : 'No fresh GPS position at this observation.';
    },
  };
}

class JeepOSHistoryCard extends HTMLElement {

  constructor() {

    super();

    this.attachShadow({mode: 'open'});

    this.shadowRoot.innerHTML = `
<style>
  :host {display:block;container-type:inline-size;--amber:#ffb74e;--line:#343e44;--muted:#a5b3bb}
  * {box-sizing:border-box}
  [hidden] {display:none!important}
  ha-card {display:block;overflow:hidden;background:#101519;color:#edf1f2;color-scheme:dark;
    padding:20px;font:14px/1.4 "Segoe UI",Roboto,Arial,sans-serif;border-radius:15px;
    border:1px solid var(--line);font-variant-numeric:tabular-nums}
  h2,h3,p {margin:0}
  h2 {font-size:clamp(19px,2.1cqw,26px);line-height:1.15;letter-spacing:-.4px}
  h3 {font-size:16px;font-weight:650}
  .muted,#status {color:var(--muted);font-size:13px}
  #status {margin-top:10px}
  #status:empty {display:none}
  #status.warning {color:#ffca7a}
  #status.error {color:#ff9986}
  button {color:#e4eaed;background:#232b31;border:1px solid #404a51;border-radius:8px;
    padding:0 13px;min-height:38px;font:inherit;font-weight:600;cursor:pointer;display:inline-flex;
    align-items:center;justify-content:center;gap:7px}
  button:hover:not(:disabled),button[aria-expanded=true] {background:#303c43;border-color:#81919a}
  :focus-visible {outline:2px solid #72cfee;outline-offset:3px}
  button:disabled {opacity:.48;cursor:default}
  button svg {width:18px;height:18px;stroke:currentColor;stroke-width:1.8;fill:none;stroke-linecap:round;stroke-linejoin:round}
  button.accent,button.accent:hover:not(:disabled) {background:var(--amber);border-color:var(--amber);color:#161716}
  button.accent:hover:not(:disabled) {background:#ffc670}
  .row,.head,.tools,.tripbar,.map-tools,.legend,.transport,.progress,.dates {display:flex;align-items:center;gap:9px;flex-wrap:wrap}
  .head,.tripbar,.legend,.progress {justify-content:space-between}
  .identity {display:flex;align-items:center;gap:14px}
  .grille {color:var(--amber);width:52px;flex:none}
  .eyebrow {color:var(--amber);font-size:10px;font-weight:700;letter-spacing:2px;text-transform:uppercase;margin-bottom:4px}
  .panel {background:#181f24;border:1px solid var(--line);border-radius:12px;padding:14px}
  #dates,#picker,#inspect {margin-top:15px}
  .dates {align-items:end}
  .dates label {flex:1;min-width:min(235px,100%);font-weight:600}
  input {font:inherit;accent-color:var(--amber)}
  input[type=datetime-local] {margin-top:4px;display:block;width:100%;min-width:0;height:40px;
    border:1px solid #53606a;background:#0e1418;color:#f0f5f8;border-radius:6px;padding:5px}
  #bounds {margin-top:8px}
  #metrics {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(215px,100%),1fr));gap:4px;margin-top:10px}
  #metrics label,.legend label {display:flex;align-items:center;gap:6px;cursor:pointer;min-height:32px}
  #metrics input,#roads {width:16px;height:16px;margin:0 3px}
  #inspect {padding:13px 16px;background:linear-gradient(105deg,#212a31,#171e23)}
  .progress {gap:14px}
  .transport {gap:5px}
  .transport button,.map-tools button {min-width:36px;padding:0 9px}
  #play {min-width:45px}
  #play svg {fill:currentColor;stroke-width:0}
  #speed {min-width:48px;font-size:13px}
  #sample {font-size:16px;font-weight:650}
  #sample-info {font-size:12px;margin-top:3px}
  .timeline {flex:1;min-width:140px}
  .timeline div {display:flex;justify-content:space-between;color:#bac7ce;font-size:12px}
  #cursor {display:block;width:100%;height:26px;margin:0 0 2px;cursor:pointer}
  .layout {display:grid;gap:14px;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);margin-top:16px;align-items:start}
  .layout:has(#trip[hidden]),.layout:has(#trip.empty) {grid-template-columns:1fr}
  #gauges,#extra {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px 10px;min-width:0;
    padding:16px 10px;border-radius:14px;border:1px solid #384248;
    background:radial-gradient(ellipse at 50% 0,#2c353c55,transparent 85%),repeating-linear-gradient(120deg,#171d21 0 2px,#1a2024 2px 4px)}
  .layout:has(#trip[hidden]) #gauges,.layout:has(#trip.empty) #gauges {grid-template-columns:repeat(auto-fit,minmax(min(190px,100%),1fr))}
  #extra {grid-column:1/-1;grid-template-columns:repeat(auto-fit,minmax(min(190px,100%),1fr))}
  .instrument {min-width:0;text-align:center;align-self:start}
  .bezel {margin:auto;aspect-ratio:1;width:100%;max-width:242px;border-radius:50%;
    background:conic-gradient(from 12deg,#6b767c,#262b30 13%,#828e95 24%,#13161a 43%,#656f74 52%,#252a31 62%,#81898d 78%,#252a31 88%,#6b767c);
    box-shadow:0 3px 6px #000b,0 0 0 2px #080b0e,inset 0 0 0 1px #ffffff45;
    display:grid;place-items:center}
  .bezel svg {display:block;width:95%;height:95%;border-radius:50%;background:radial-gradient(circle at 50% 38%,#21292e,#101519 53%,#080b0d 69%);
    box-shadow:inset 0 0 0 2px #080b0d,inset 0 0 10px 2px #000a,0 0 0 1px #000}
  .dial-name {margin-top:10px;line-height:1.25;font-size:clamp(11px,1.04cqw,14px);text-transform:uppercase;
    letter-spacing:1.1px;font-weight:650;color:#e9eff1}
  .missing .bezel {opacity:.71}
  #trip {min-width:0}
  #trip.empty :is(.viewport,.legend,.map-tools,#fixes,.tile-note) {display:none}
  .map-tools {gap:5px}
  #trip.empty #position {margin-top:10px}
  .legend {font-size:12px;color:#cad4d9}
  .legend .row {gap:12px}
  .legend b {font-size:16px;vertical-align:middle}
  #position {font-size:13px;line-height:1.6;overflow-wrap:anywhere;margin:6px 0}
  .tile-note,#tile-error {font-size:12px;line-height:1.4}
  #tile-error {color:var(--amber);margin-top:5px}
  .viewport {position:relative;margin:12px 0 6px}
  #map {height:clamp(265px,31cqw,415px);overflow:hidden;position:relative;border-radius:8px;
    background-color:#102432;background-image:linear-gradient(#ffffff0b 1px,transparent 1px),linear-gradient(90deg,#ffffff0b 1px,transparent 1px);
    background-size:32px 32px}
  #map svg {position:absolute;inset:0;width:100%;height:100%;cursor:crosshair;overflow:hidden}
  #scale,#credit,#north {position:absolute;color:#fff;background:#092131e6;font-size:12px;padding:4px 6px;border-radius:4px}
  #scale {bottom:8px;left:8px;text-align:center;border-bottom:2px solid white;padding:3px 0;white-space:nowrap;pointer-events:none}
  #credit {bottom:8px;right:8px}
  #north {top:8px;right:8px;pointer-events:none}
  @container (max-width:960px) {
    .layout {grid-template-columns:1fr}
    #map {height:clamp(250px,46cqw,390px)}
    .dial-name {font-size:13px}
    #trip {padding:12px}
    .timeline {min-width:100%;order:3}
  }
  @container (max-width:590px) {
    ha-card {padding:12px}
    .tools {width:100%;gap:6px}
    .tools button {font-size:13px;padding:0 7px;flex:auto;gap:5px}
    .identity {gap:11px}
    .grille {width:42px}
    .layout,#inspect {margin-top:12px}
    #inspect {padding:10px}
    #gauges,#extra,.layout:has(#trip[hidden]) #gauges,.layout:has(#trip.empty) #gauges {grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 9px;padding:12px 8px}
    .progress {gap:8px}
    .transport {order:2;width:100%}
    .transport button {flex:1}
    #sample {font-size:15px}
    .dial-name {font-size:11px;letter-spacing:.65px}
    #credit {font-size:10px}
    .panel {padding:10px}
    #trip {padding:9px}
    #fixes {font-size:12px}
    .map-tools button {min-height:34px;min-width:31px;font-size:13px}
    .legend label {margin-left:0}
  }
  @container (max-width:340px) {
    .tools svg {display:none}
    #credit {bottom:34px}
    .dial-name {letter-spacing:.3px}
    #gauges {gap:10px}
  }
</style>
<ha-card>
  <div class="head">
    <div class="identity">
      <svg class="grille" viewBox="0 0 64 36" aria-hidden="true" fill="currentColor">
        <path d="M2 7h60v3H2zM2 29h60v2H2z"/>
        <circle cx="7" cy="19" r="5"/><circle cx="57" cy="19" r="5"/>
        <path d="M17 14v10m5-10v10m5-10v10m5-10v10m5-10v10m5-10v10m5-10v10" stroke="currentColor" stroke-width="3" stroke-linecap="round"/>
      </svg>
      <div><div class="eyebrow">Trip history</div><h2 id="title">JeepOS · Wrangler</h2></div>
    </div>
    <div class="tools">
      <button id="date-toggle" aria-controls="dates" aria-expanded="false">
        <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10H21 M8 3v4m8-4v4"/></svg>Trip dates
      </button>
      <button id="picker-toggle" aria-controls="picker" aria-expanded="false">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 18a10 10 0 1 1 18 0H3zM12 14l5-6M5 13h2m10 0h2m-7-8v2"/></svg>Gauges
      </button>
      <button id="refresh" title="Load latest archived readings">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 6v6h-6M20 12a8 8 0 1 0-2 6"/></svg>Refresh
      </button>
    </div>
  </div>
  <div class="panel" id="dates" hidden>
    <div class="dates">
      <label>From · Central<input id="start" type="datetime-local" step="1"></label>
      <label>Until · Central (exclusive)<input id="end" type="datetime-local" step="1"></label>
      <button id="load" class="accent">Load history</button>
    </div>
    <p class="muted" id="bounds"></p>
  </div>
  <div class="panel" id="picker" hidden>
    <div class="tripbar">
      <h3>Visible gauges</h3>
      <div class="row"><button id="standard">Standard six</button><button id="all">Show all</button></div>
    </div>
    <div id="metrics"></div>
  </div>
  <p id="status" role="status" aria-live="polite">Waiting for Home Assistant…</p>
  <div id="inspect" class="panel" hidden>
    <div class="progress">
      <div><p id="sample"></p><p id="sample-info" class="muted"></p></div>
      <div class="timeline">
        <input id="cursor" aria-label="Recorded observation" type="range" min="0" max="0" value="0">
        <div><span id="first"></span><span id="counter"></span><span id="last"></span></div>
      </div>
      <div class="transport">
        <button id="back" aria-label="Previous reading"><svg viewBox="0 0 24 24"><path d="M6 5v14M18 5L9 12l9 7Z"/></svg></button>
        <button id="play" class="accent" aria-label="Play trip"><svg viewBox="0 0 24 24"><path id="symbol" d="M6 3L21 12L6 21Z"/></svg></button>
        <button id="next" aria-label="Next reading"><svg viewBox="0 0 24 24"><path d="M18 5v14M6 5l9 7-9 7Z"/></svg></button>
        <button id="speed" aria-label="Playback speed, 1 times">1×</button>
      </div>
    </div>
  </div>
  <div class="layout" id="layout" hidden>
    <div id="gauges"></div>
        <div id="trip" class="panel" hidden>
          <div class="tripbar">
            <div class="row"><h3>Trip map</h3><span id="fixes" class="muted"></span></div>
            <div class="map-tools">
              <button id="farther" aria-label="Zoom out">−</button>
              <button id="closer" aria-label="Zoom in on selection">+</button>
              <button id="fit">Fit route</button>
            </div>
          </div>
          <div class="viewport">
            <div id="map"></div>
            <span id="north">↑ N</span><span id="scale"></span>
            <a id="credit" hidden href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a>
          </div>
          <div class="tripbar legend">
            <div class="row"><span><b style="color:#6eefaa">●</b> Start</span>
            <span><b style="color:#ff846f">●</b> End</span>
            <span><b style="color:#ffbf42">●</b> Selected</span></div>
            <label><input type="checkbox" id="roads">Street tiles from OpenStreetMap</label>
          </div>
          <div id="position"></div>
          <p class="muted tile-note">Enabling street tiles shares the viewed area, your IP address and the Home Assistant site origin with OpenStreetMap.</p>
          <p id="tile-error" role="status" class="muted" hidden></p>
        </div>
    <div id="extra" hidden></div>
  </div>
</ha-card>
    `;
    this.$ = id => this.shadowRoot.getElementById(id);
    this.gauges = new Map();
    this.started = false;
    this.busy = false;
    this.speed = 1;
    this.playing = false;
    this.defaultRange = {};
    this.$('refresh').onclick = () => this.run(() => this.loadArchives());
    this.$('load').onclick = () => this.run(async () => {
      await this.loadHistory();
      if (this.data?.points.length) this.panel('dates',false);
    });
    for (const [id, panel] of [['date-toggle','dates'],['picker-toggle','picker']]) {
      this.$(id).onclick = () => this.panel(panel, this.$(panel).hidden);
    }
    for (const id of ['standard','all']) {
      this.$(id).onclick = () => {
        for (const el of this.$('metrics').querySelectorAll('input')) {
          el.checked = id === 'all' || STANDARD.has(el.value);
        }
        this.updateVisibility();
      };
    }
    this.$('metrics').onchange = () => this.updateVisibility();
    this.$('cursor').oninput = () => this.inspectPoint();
    for (const [id,step] of [['back',-1],['next',1]]) {
      this.$(id).onclick = () => {
        this.$('cursor').value = Number(this.$('cursor').value) + step;
        this.inspectPoint();
      };
    }
    this.$('play').onclick = () => this.playing ? this.pause() : this.play();
    this.$('speed').onclick = () => {
      this.speed = ({1:2,2:5,5:10,10:1})[this.speed];
      this.$('speed').textContent = this.speed + '×';
      this.$('speed').setAttribute('aria-label','Playback speed, '+this.speed+' times');
      if (this.playing) this.scheduleNext();
    };
    this.controls();
  }

  panel(id, open) {
    this.$(id).hidden = !open;
    this.$(id === 'dates' ? 'date-toggle' : 'picker-toggle').setAttribute('aria-expanded', String(open));
  }

  play() {
    if (!this.data || this.data.points.length < 2) return;
    const cursor = this.$('cursor');
    if (cursor.value === cursor.max) cursor.value = 0;
    this.playing = true;
    this.$('symbol').setAttribute('d','M5 4h5v16H5ZM14 4h5v16h-5Z');
    this.$('play').setAttribute('aria-label','Pause trip');
    this.inspectPoint(true);
    this.scheduleNext();
  }

  pause() {
    clearTimeout(this.timer);
    this.playing = false;
    this.$('symbol').setAttribute('d','M6 3L21 12L6 21Z');
    this.$('play').setAttribute('aria-label','Play trip');
  }

  scheduleNext() {
    clearTimeout(this.timer);
    const cursor = this.$('cursor');
    const i = Number(cursor.value);
    const points = this.data.points;
    if (i >= points.length-1) return this.pause();
    const gap = Date.parse(points[i+1].timestamp) - Date.parse(points[i].timestamp);
    // Keep the recorded cadence, skipping long pauses between recording sessions.
    const delay = gap > 0 && gap <= 10000 ? gap : 1000;
    this.timer = setTimeout(() => {
      cursor.value = i+1;
      this.inspectPoint(true);
      this.scheduleNext();
    }, Math.max(40, delay/this.speed));
  }

  setConfig(config) {
    this.$('title').textContent = config.title || 'JeepOS · 2004 Wrangler';
  }

  set hass(hass) {

    this._hass = hass;

    this.maybeStart();
  }


  connectedCallback() {

    this.trip?.connect();
    this.maybeStart();
  }


  disconnectedCallback() {
    this.pause();
    this.trip?.disconnect();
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
    const ready = !!this.archive && !this.busy;
    this.$('refresh').disabled = this.busy;
    for (const id of ['load','start','end','standard','all','picker-toggle']) this.$(id).disabled = !ready;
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
    this.pause();
    this.trip?.disconnect();
    this.trip = null;
    this.$('map').replaceChildren();
    for (const id of ['closer','farther','fit']) this.$(id).onclick = null;
    this.$('roads').onchange = null;
    this.$('trip').hidden = true;
    this.$('tile-error').hidden = true;
    this.$('gauges').replaceChildren();
    this.$('extra').replaceChildren();
    this.$('layout').hidden = true;
    this.$('inspect').hidden = true;
    this.gauges.clear();
    this.data = null;
  }

  async loadArchives() {
    this.resetResults();
    this.$('bounds').textContent = '';
    this.archive = null;
    this.status('Loading Wrangler history…');
    const result = await this.ws('list');
    this.archive = vehicleArchive(result.archives);
    if (!this.archive) return this.status('No enabled JeepOS OBD archive found.');
    this.$('roads').checked = false;
    this.hasMap = [...coordinates].every(k => k in result.measurements);
    this.keys = Object.keys(DIALS).filter(k => k in result.measurements);
    const metrics = this.$('metrics');
    const previous = new Map([...metrics.querySelectorAll('input')].map(el => [el.value,el.checked]));
    metrics.replaceChildren();
    for (const key of this.keys) {
      const label = document.createElement('label');
      const input = document.createElement('input');
      input.type = 'checkbox';
      input.value = key;
      input.checked = previous.get(key) ?? STANDARD.has(key);
      label.append(input, document.createTextNode(result.measurements[key].label));
      metrics.append(label);
    }
    await this.loadInfo();
  }

  async loadInfo() {

    this.resetResults();

    this.$('bounds').textContent = '';
    this.defaultRange = {};
    this.$('start').value = '';
    this.$('end').value = '';

    const entry_id = this.archive.entry_id;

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
      + `${centralLabel(first)} to ${centralLabel(last)}`;

    const end = Math.floor(last / 60000) * 60000 + 60000;

    const start = Math.max(
      Math.floor(first / 60000) * 60000,
      end - HOUR,
    );

    this.setDateRange(start, end);

    await this.loadHistory();
  }


  setDateRange(start, end) {
    this.defaultRange = {start, end};
    this.$('start').value = centralInput(start);
    this.$('end').value = centralInput(end);
  }


  async loadHistory() {

    this.resetResults();

    const start = parseCentralInput(
      this.$('start').value, this.defaultRange.start
    );

    const end = parseCentralInput(
      this.$('end').value, this.defaultRange.end
    );

    const measurements = [...this.keys];
    if (!measurements.length) throw new Error('No supported gauges in this archive.');
    if (this.hasMap) measurements.push(...coordinates);

    if (
      !Number.isFinite(start)
      || !Number.isFinite(end)
      || end <= start
      || end - start > 24 * HOUR
    ) {

      throw new Error(
        'Select a valid Central Time range of up to 24 hours.'
      );
    }

    this.status('Reading historical observations…');

    const result = await this.ws('query', {
      entry_id: this.archive.entry_id,
      start: new Date(start).toISOString(),
      end: new Date(end).toISOString(),
      measurements,
      limit: 5000,
    });

    this.renderResults(result);
  }


  renderResults(result) {
    if (result.source !== 'obd') throw new Error('Expected Wrangler OBD data.');
    const points = result.points;
    if (!points.length) return this.status('No observations in the selected time range.');
    this.data = result;
    const estimated = points.filter(p => p.timestamp_reconstructed).length;
    const unverified = points.filter(p => p.clock_quality === 'unverified' && !p.timestamp_reconstructed).length;
    const notes = [];
    if (result.truncated) notes.push('Partial results. Narrow the window under Trip dates.');
    if (estimated) notes.push(format(estimated)+' estimated timestamps');
    if (unverified) notes.push(format(unverified)+' unverified timestamps');
    this.status(notes.join(' · '), notes.length ? 'warning' : '');
    this.$('layout').hidden = false;
    this.$('inspect').hidden = false;
    const cursor = this.$('cursor');
    cursor.max = points.length-1;
    // Skip empty connection records on initial load. They remain reachable.
    const visible = [...this.$('metrics').querySelectorAll('input:checked')].map(el => el.value);
    const first = points.findIndex(p => visible.some(k => valueOf(p,k) !== null));
    cursor.value = Math.max(0, first);
    for (const key of this.keys) {
      if (!result.measurements[key]) continue;
      const dial = makeGauge(key,result.measurements[key],summarize(points,key));
      this.gauges.set(key,dial);

    }
    this.updateVisibility();
    this.$('play').disabled = this.$('speed').disabled = points.length < 2;
    this.$('first').textContent = centralIso(Date.parse(points[0].timestamp)).slice(11);
    this.$('last').textContent = centralIso(Date.parse(points.at(-1).timestamp)).slice(11);
    if (this.hasMap) this.trip = tripMap(this,points);
    this.inspectPoint();
  }

  updateVisibility() {
    const inputs = [...this.$('metrics').querySelectorAll('input')];
    const enabled = new Set(inputs.filter(el => el.checked).map(el => el.value));
    // Keep at least one instrument on the dashboard.
    if (!enabled.size && inputs.length) {
      inputs[0].checked = true;
      enabled.add(inputs[0].value);
    }
    for (const el of inputs) el.disabled = enabled.size === 1 && el.checked;
    const visible = [...this.gauges].filter(([key]) => enabled.has(key)).map(([,dial]) => dial.section);
    this.$('gauges').replaceChildren(...visible.slice(0,6));
    this.$('extra').replaceChildren(...visible.slice(6));
    this.$('extra').hidden = visible.length <= 6;
    this.updateDials();
  }

  updateDials() {
    const p = this.data?.points[Number(this.$('cursor').value)];
    if (!p) return;
    for (const dial of this.gauges.values()) if (dial.section.parentNode) dial.update(p);
  }

  inspectPoint(automatic = false) {
    if (!automatic && this.playing) this.pause();
    const cursor = this.$('cursor');
    const i = Number(cursor.value);
    const point = this.data?.points[i];
    if (!point) return;
    this.$('back').disabled = i === 0;
    this.$('next').disabled = i === this.data.points.length-1;
    const stamp = centralLabel(Date.parse(point.timestamp));
    this.$('sample').textContent = stamp;
    this.$('sample-info').textContent = ['Recorded OBD', point.connection_state,
      point.timestamp_reconstructed ? 'estimated time' :
      point.clock_quality === 'unverified' ? 'unverified time' : point.clock_quality?.toUpperCase()
    ].filter(Boolean).join(' · ');
    this.$('counter').textContent = format(i+1)+' / '+format(this.data.points.length);
    cursor.setAttribute('aria-valuetext',stamp);
    this.trip?.select(i);
    this.updateDials();
  }
}

if (!customElements.get('jeepos-history-card')) {

  customElements.define(
    'jeepos-history-card',
    JeepOSHistoryCard,
  );
}
