/* ---------- colours come from the stylesheet so both themes work ---------- */
let CSSV = {};
function readColors() {
  const cs = getComputedStyle(document.documentElement);
  for (const k of ['paper', 'paper-2', 'paper-3', 'ink', 'ink-2', 'ink-3', 'rule', 'rule-2', 'accent', 'sea', 'land', 'dot', 'dot-dim', 'c0', 'c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c-other']) CSSV[k] = cs.getPropertyValue('--' + k).trim();
}
readColors();
const darkMQ = matchMedia('(prefers-color-scheme: dark)');
const noMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ---------- map ---------- */
const map = L.map('map', { preferCanvas: true, zoomControl: false, zoomSnap: 0.25, zoomDelta: 0.5, minZoom: 1.5, maxZoom: 18, worldCopyJump: false,
  maxBounds: [[-88, -200], [88, 200]], maxBoundsViscosity: 0.8, zoomAnimation: !noMotion, fadeAnimation: !noMotion });
map.attributionControl.setPrefix(false);
L.control.zoom({ position: 'topright' }).addTo(map);
for (const [name, z, events] of [['land', 150, false], ['trace', 410, false], ['dots', 420, true], ['sel', 430, false]]) {
  const pane = map.createPane(name); pane.style.zIndex = z; if (!events) pane.style.pointerEvents = 'none';
}
const rLand = L.canvas({ pane: 'land' }), rTrace = L.canvas({ pane: 'trace', padding: 0.3 }), rDots = L.canvas({ pane: 'dots', padding: 0.3, tolerance: 5 }), rSel = L.canvas({ pane: 'sel', padding: 0.3 });

/* country outlines, drawn under the street tiles: they are what you see when offline */
function topoFeatures(topo, obj) {
  const arcs = topo.arcs, tf = topo.transform, sc = tf ? tf.scale : [1, 1], tr = tf ? tf.translate : [0, 0];
  const arc = (i) => { const a = arcs[i < 0 ? ~i : i], out = []; let x = 0, y = 0;
    for (const pt of a) { x += pt[0]; y += pt[1]; out.push([tf ? x * sc[0] + tr[0] : pt[0], tf ? y * sc[1] + tr[1] : pt[1]]); }
    return i < 0 ? out.reverse() : out; };
  const ring = (ids) => { let out = []; ids.forEach((i, n) => { const a = arc(i); out = out.concat(n ? a.slice(1) : a); }); return out; };
  return obj.geometries.map((g) => ({ type: 'Feature', properties: g.properties || {},
    geometry: g.type === 'Polygon' ? { type: 'Polygon', coordinates: g.arcs.map(ring) } : g.type === 'MultiPolygon' ? { type: 'MultiPolygon', coordinates: g.arcs.map((p) => p.map(ring)) } : null })).filter((f) => f.geometry);
}
const landLayer = L.geoJSON({ type: 'FeatureCollection', features: topoFeatures(D.world, D.world.objects.countries) }, { renderer: rLand, pane: 'land', interactive: false }).addTo(map);
D.world = null;
let tiles = null;
function setTiles(on) {
  if (tiles) { map.removeLayer(tiles); tiles = null; }
  if (!on) return;
  const kind = darkMQ.matches ? 'Dark' : 'Light', base = 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_' + kind + '_Gray_';
  const opt = { maxNativeZoom: 16, maxZoom: 18, noWrap: true, bounds: [[-85.05, -180], [85.05, 180]] };   // never ask for tiles beyond the edge of the world
  tiles = L.layerGroup([
    L.tileLayer(base + 'Base/MapServer/tile/{z}/{y}/{x}', Object.assign({ attribution: 'Tiles &copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors' }, opt)),
    L.tileLayer(base + 'Reference/MapServer/tile/{z}/{y}/{x}', opt)]).addTo(map);
}

function pathLines(t0, t1) {
  const lines = []; let cur = null, pt = -1e9, plat = 0, plng = 0;
  for (let i = lowerBound(T.t, t0); i < T.n && T.t[i] <= t1; i++) {
    if (T.air[i]) { cur = null; continue; }
    const lat = T.lat[i], lng = T.lng[i], t = T.t[i];
    if (!cur || t - pt > 30 || Math.abs(lat - plat) + Math.abs(lng - plng) > 0.4) { cur = []; lines.push(cur); }
    cur.push([lat, lng]); pt = t; plat = lat; plng = lng;
  }
  return lines.filter((l) => l.length > 1);
}
function flightLines(t0, t1) {
  const out = [];
  for (let a = lowerBound(A.e, t0); a < A.n && A.s[a] <= t1; a++) if (A.type[a] === FLY && Math.abs(A.lng1[a] - A.lng2[a]) < 180e5) out.push([[A.lat1[a] / 1e5, A.lng1[a] / 1e5], [A.lat2[a] / 1e5, A.lng2[a] / 1e5]]);
  return out;
}
let traceLayer = null;
function setTraces(on) {
  if (traceLayer) { map.removeLayer(traceLayer); traceLayer = null; }
  if (on) traceLayer = L.polyline(pathLines(T.t[0], T.t[T.n - 1]), { renderer: rTrace, pane: 'trace', interactive: false, color: CSSV.ink, weight: 1, opacity: 0.16, smoothFactor: 1.5 }).addTo(map);
}

/* one dot per place, bigger where you spent longer */
const dots = new Array(P.n), dotState = new Uint8Array(P.n), dotGroup = L.featureGroup().addTo(map);
const dotR = (p) => 2.4 + Math.min(6, Math.sqrt(P.min[p] / 60) / 7);
const placeName = (p) => (P.kind[p] ? KIND[P.kind[p]] : 'Place') + (P.city[p] >= 0 ? ' in ' + cityShort(P.city[p]) : ', ' + fmtDist(P.km[p] / 10) + ' from ' + cityShort(P.near[p]));
function dotStyle(state, p) {
  if (state === 1) return { radius: dotR(p) + 1, color: CSSV.paper, weight: 1, fillColor: CSSV.accent, fillOpacity: 0.92, opacity: 1 };
  if (state === 2) return { radius: dotR(p), color: CSSV.paper, weight: 0, fillColor: CSSV['dot-dim'], fillOpacity: 1, opacity: 0 };
  return { radius: dotR(p), color: CSSV.paper, weight: 0.6, fillColor: CSSV.dot, fillOpacity: 1, opacity: 0.6 };
}
[...Array(P.n).keys()].sort((a, b) => P.min[b] - P.min[a]).forEach((p) => {
  const m = L.circleMarker([P.lat[p], P.lng[p]], Object.assign({ renderer: rDots, pane: 'dots' }, dotStyle(0, p)));
  m._p = p; dots[p] = m; dotGroup.addLayer(m);
});
const tip = L.tooltip({ direction: 'top', offset: [0, -6] });
dotGroup.on('mouseover', (e) => { const p = e.layer._p; tip.setLatLng(e.layer.getLatLng()).setContent(placeName(p) + ' \u00b7 ' + plural(P.cnt[p], 'visit') + ' \u00b7 ' + fmtDur(P.min[p])); map.openTooltip(tip); });
dotGroup.on('mouseout', () => map.closeTooltip(tip));
dotGroup.on('click', (e) => { if (!picking) go({ place: e.layer._p }); });
/* hit: Set or Map of matching places, or null for "show everything" */
function paintDots(hit) {
  for (let p = 0; p < P.n; p++) {
    const st = hit ? (hit.has(p) ? 1 : 2) : 0;
    if (st !== dotState[p]) { dotState[p] = st; dots[p].setStyle(dotStyle(st, p)); if (st === 1) dots[p].bringToFront(); }
  }
}
function repaintAll() { for (let p = 0; p < P.n; p++) dots[p].setStyle(dotStyle(dotState[p], p)); landLayer.setStyle({ color: CSSV['rule-2'], weight: 0.7, fillColor: CSSV.land, fillOpacity: 1 }); }

const selLayer = L.layerGroup().addTo(map);
function showSelection(opts) {
  selLayer.clearLayers();
  if (!opts) return;
  if (opts.circle) L.circle(opts.circle.center, { renderer: rSel, pane: 'sel', interactive: false, radius: opts.circle.km * 1000, color: CSSV.accent, weight: 1.5, dashArray: '5 5', fill: true, fillColor: CSSV.accent, fillOpacity: 0.05 }).addTo(selLayer);
  if (opts.span && lowerBound(T.t, opts.span[1]) - lowerBound(T.t, opts.span[0]) <= 30000) {
    const fl = flightLines(opts.span[0], opts.span[1]);
    if (fl.length) L.polyline(fl, { renderer: rSel, pane: 'sel', interactive: false, color: CSSV.accent, weight: 1.2, opacity: 0.7, dashArray: '2 6' }).addTo(selLayer);
    L.polyline(pathLines(opts.span[0], opts.span[1]), { renderer: rSel, pane: 'sel', interactive: false, color: CSSV.accent, weight: 2.4, opacity: 0.85 }).addTo(selLayer);
  }
  (opts.numbered || []).forEach((p, i) => L.marker([P.lat[p], P.lng[p]], { interactive: false, keyboard: false, icon: L.divIcon({ className: '', html: '<div class="num">' + (i + 1) + '</div>', iconSize: [20, 20] }) }).addTo(selLayer));
}
/* The view changes at once, with no zoom animation. Leaflet silently ignores a view change made while a
   zoom is animating, so quick navigation (holding an arrow key through days) used to leave the map on an
   earlier place than the one the panel describes. A fit that arrives while the reader's own zoom is still
   animating waits for that zoom to end. */
let fitWaiting = null;
function fitTo(pts, pointZoom) {
  if (!pts || !pts.length) return;
  if (map._animatingZoom) {
    if (!fitWaiting) map.once('zoomend', () => setTimeout(() => { const w = fitWaiting; fitWaiting = null; if (w) fitTo(w[0], w[1]); }, 0));
    fitWaiting = [pts, pointZoom]; return;
  }
  fitWaiting = null;
  const b = L.latLngBounds(pts);
  if (b.getNorth() - b.getSouth() < 1e-4 && b.getEast() - b.getWest() < 1e-4) map.setView(b.getCenter(), pointZoom || 14, { animate: false });
  else map.fitBounds(b, { padding: [48, 48], maxZoom: 15, animate: false });
}
const placePts = (ps) => [...ps].map((p) => [P.lat[p], P.lng[p]]);

/* map buttons */
let picking = false;
const Ctl = L.Control.extend({ options: { position: 'topleft' }, onAdd() {
  const box = h('div', { class: 'mapctl' });
  const mk = (label, key, def, fn, cls) => { const b = h('button', { type: 'button', class: cls || '', 'aria-pressed': String(store.get(key, def) === '1'), onclick: () => { const on = b.getAttribute('aria-pressed') !== 'true'; b.setAttribute('aria-pressed', String(on)); if (key !== 'pick') store.set(key, on ? '1' : '0'); fn(on); } }, label); return b; };
  this.pickBtn = mk('Search around a point', 'pick', '0', (on) => { picking = on; $('#map').classList.toggle('picking', on); }, 'arm');
  box.append(this.pickBtn, mk('Street map', 'tiles', '1', setTiles), mk('Everywhere you moved', 'traces', '1', setTraces));
  L.DomEvent.disableClickPropagation(box); return box;
} });
const ctl = new Ctl().addTo(map);
function stopPicking() { picking = false; $('#map').classList.remove('picking'); ctl.pickBtn.setAttribute('aria-pressed', 'false'); }
map.on('click', (e) => { if (!picking) return; stopPicking(); go({ near: e.latlng.lat.toFixed(5) + ',' + e.latlng.lng.toFixed(5) }); });
repaintAll(); setTiles(store.get('tiles', '1') === '1'); setTraces(store.get('traces', '1') === '1');
const allPts = placePts([...Array(P.n).keys()].filter((p) => P.cnt[p]));
map.fitBounds(L.latLngBounds(allPts), { padding: [30, 30], animate: false });

/* ---------- calendar: one row per year, one mark per day ---------- */
const cal = { canvas: $('#calCanvas'), tipEl: $('#calTip'), match: null, sel: null, hover: null, cells: null,
  layout() {
    const w = this.canvas.clientWidth, left = 40, gap = 3, rowH = 13, rowGap = 3, top = 15;
    const cw = (w - left - gap * 11 - 2) / 372;
    this.g = { w, left, gap, rowH, rowGap, top, cw, h: top + (Y1 - Y0 + 1) * (rowH + rowGap) };
    const dpr = devicePixelRatio || 1; this.canvas.width = Math.round(w * dpr); this.canvas.height = Math.round(this.g.h * dpr);
    this.canvas.style.height = this.g.h + 'px'; this.dpr = dpr;
  },
  xy(day) { const [y, m, d] = ymd(day), g = this.g; return [g.left + m * (31 * g.cw + g.gap) + (d - 1) * g.cw, g.top + (y - Y0) * (g.rowH + g.rowGap)]; },
  draw() {
    if (!this.g || this.canvas.clientWidth !== this.g.w) this.layout();
    const g = this.g, ctx = this.canvas.getContext('2d'); ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0); ctx.clearRect(0, 0, g.w, g.h);
    ctx.font = '500 10px ' + getComputedStyle(document.documentElement).getPropertyValue('--mono'); ctx.textBaseline = 'middle'; ctx.fillStyle = CSSV['ink-3'];
    for (let m = 0; m < 12; m++) ctx.fillText(MON[m].toUpperCase(), g.left + m * (31 * g.cw + g.gap), 6);
    for (let y = Y0; y <= Y1; y++) {
      const yy = g.top + (y - Y0) * (g.rowH + g.rowGap);
      ctx.fillStyle = CSSV['ink-3']; ctx.fillText(String(y), 0, yy + g.rowH / 2 + 0.5);
      ctx.fillStyle = CSSV.rule; for (let m = 0; m < 12; m++) ctx.fillRect(g.left + m * (31 * g.cw + g.gap), yy, new Date(Date.UTC(y, m + 1, 0)).getUTCDate() * g.cw, g.rowH);
    }
    const snap = (v) => Math.round(v * this.dpr) / this.dpr;
    for (let k = 0; k < NDAYS; k++) {
      let col = null;
      if (this.match) col = this.match[k] === 1 ? CSSV.accent : this.match[k] === 2 ? CSSV.accent + '77' : dayHas[k] ? CSSV['rule-2'] : null;
      else if (dayHas[k] === 1) { const c = colorOf.get(dayTop[k]); col = c === undefined ? CSSV['c-other'] : CSSV['c' + c]; }
      else if (dayHas[k] === 2) col = CSSV['ink-3'];
      if (!col) continue;
      const [x, y] = this.xy(k + DAY0), x0 = snap(x), x1 = snap(x + g.cw);
      ctx.fillStyle = col; ctx.fillRect(x0, y, Math.max(1 / this.dpr, x1 - x0), g.rowH);
    }
    const mark = (a, b, color, thick) => { ctx.fillStyle = color; for (let d = Math.max(a, DAY0); d <= Math.min(b, DAYN - 1); d++) { const [x, y] = this.xy(d); ctx.fillRect(snap(x), y + g.rowH, Math.max(1, g.cw), thick); ctx.fillRect(snap(x), y - thick, Math.max(1, g.cw), thick); } };
    if (this.sel && this.sel[1] - this.sel[0] < 3) {      // a day or two: a pin tall enough to find
      for (let d = Math.max(this.sel[0], DAY0); d <= Math.min(this.sel[1], DAYN - 1); d++) { const [x, y] = this.xy(d), w = Math.max(3, g.cw);
        ctx.fillStyle = CSSV.paper; ctx.fillRect(snap(x) - 1.5, y - 5.5, w + 3, g.rowH + 11); ctx.fillStyle = CSSV.ink; ctx.fillRect(snap(x), y - 4, w, g.rowH + 8); }
    } else if (this.sel) mark(this.sel[0], this.sel[1], CSSV.ink, 2);
    if (this.hover) mark(this.hover[0], this.hover[1], CSSV['ink-2'], 1.5);
  },
  dayAt(ev) {
    const r = this.canvas.getBoundingClientRect(), g = this.g, x = ev.clientX - r.left, y = ev.clientY - r.top;
    const row = Math.floor((y - g.top) / (g.rowH + g.rowGap)); if (row < 0 || row > Y1 - Y0) return null;
    if (x < g.left - 4) return { year: Y0 + row };
    const m = Math.min(11, Math.max(0, Math.floor((x - g.left) / (31 * g.cw + g.gap)))), d = Math.floor((x - g.left - m * (31 * g.cw + g.gap)) / g.cw) + 1;
    if (d < 1 || d > new Date(Date.UTC(Y0 + row, m + 1, 0)).getUTCDate()) return null;
    const day = dayFrom(Y0 + row, m, d); return day >= DAY0 && day < DAYN ? { day } : null;
  },
};
cal.canvas.addEventListener('mousemove', (ev) => {
  const hit = cal.dayAt(ev), t = cal.tipEl;
  if (!hit || hit.day == null) { t.hidden = true; return; }
  const k = hit.day - DAY0, [, , , wd] = ymd(hit.day), top = dayTop[k];
  let txt = WDAY[wd].slice(0, 3) + ', ' + fmtDay(hit.day) + ' \u00b7 ';
  txt += dayHas[k] === 1 ? (top >= 0 ? cityShort(top) : 'open country') : dayHas[k] === 2 ? 'on the move, no stop recorded' : 'no data';
  if (cal.match && cal.match[k]) txt += cal.match[k] === 1 ? ' \u00b7 match' : ' \u00b7 passed through';
  t.textContent = txt; t.hidden = false;
  const r = cal.canvas.getBoundingClientRect(), half = t.offsetWidth / 2;
  t.style.left = Math.min(r.width - half, Math.max(half, ev.clientX - r.left)) + 'px'; t.style.top = (ev.clientY - r.top) + 'px';
});
cal.canvas.addEventListener('mouseleave', () => { cal.tipEl.hidden = true; });
cal.canvas.addEventListener('click', (ev) => { const hit = cal.dayAt(ev); if (!hit) return; if (hit.day != null) go({ day: iso(hit.day) }); else go({ range: String(hit.year) }); });
function calLegend(mode) {
  const box = $('#calLegend'); box.replaceChildren();
  const key = (color, label, onclick) => h(onclick ? 'button' : 'span', { class: 'k', type: onclick ? 'button' : null, onclick }, h('i', { style: { background: color } }), label);
  if (mode) { box.append(key(CSSV.accent, mode), key(CSSV.accent + '77', 'passed through'), key(CSSV['rule-2'], 'somewhere else')); return; }
  for (const [ci, c] of colorOf) box.append(key(CSSV['c' + c], cityShort(ci), () => go({ city: C.id[ci] })));
  box.append(key(CSSV['c-other'], 'elsewhere'));
}
$('#calToggle').addEventListener('click', () => {
  const body = $('#calBody'), hide = !body.hidden; body.hidden = hide; store.set('cal', hide ? '0' : '1');
  $('#calToggle').textContent = hide ? 'Show' : 'Hide'; $('#calToggle').setAttribute('aria-expanded', String(!hide)); map.invalidateSize(); if (!hide) cal.draw();
});
if (store.get('cal', '1') === '0') $('#calToggle').click();
new ResizeObserver(() => { map.invalidateSize(); if (!$('#calBody').hidden) cal.draw(); }).observe($('.stage'));
darkMQ.addEventListener('change', () => { readColors(); repaintAll(); setTiles(store.get('tiles', '1') === '1'); setTraces(store.get('traces', '1') === '1'); render(); });
