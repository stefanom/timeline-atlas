(async function () {
'use strict';
/* ---------- small helpers ---------- */
const KM_MI = 1.609344, GAP_MIN = 1440, AWAY_KM = 60;
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const MONTH = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const WDAY = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const store = {
  get(k, d) { try { const v = localStorage.getItem('ta.' + k); return v === null ? d : v; } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem('ta.' + k, v); } catch (e) { /* private mode */ } },
};
const $ = (s, root) => (root || document).querySelector(s);
function h(tag, props, ...kids) {
  const e = document.createElement(tag);
  if (props) for (const k in props) {
    const v = props[k];
    if (v == null || v === false) continue;
    if (k === 'class') e.className = v;
    else if (k === 'style') Object.assign(e.style, v);
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    e.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return e;
}
const fold = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const num = (n) => Math.round(n).toLocaleString('en-US');
const plural = (n, one, many) => num(n) + ' ' + (n === 1 ? one : (many || one + 's'));
const dayOf = (min, off) => Math.floor((min + off) / 1440);
const ymd = (day) => { const d = new Date(day * 864e5); return [d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate(), d.getUTCDay()]; };
const dayFrom = (y, m, d) => Math.floor(Date.UTC(y, m, d) / 864e5);
const iso = (day) => { const [y, m, d] = ymd(day); return y + '-' + String(m + 1).padStart(2, '0') + '-' + String(d).padStart(2, '0'); };
const fromIso = (s) => { const m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(s || ''); return m ? dayFrom(+m[1], +m[2] - 1, +m[3]) : null; };
const fmtDay = (day) => { const [y, m, d] = ymd(day); return MON[m] + ' ' + d + ', ' + y; };
const fmtMonYear = (day) => { const [y, m] = ymd(day); return MON[m] + ' ' + y; };
function fmtRange(a, b) {
  const [y1, m1, d1] = ymd(a), [y2, m2, d2] = ymd(b);
  if (a === b) return fmtDay(a);
  if (y1 !== y2) return fmtDay(a) + ' \u2013 ' + fmtDay(b);
  if (m1 !== m2) return MON[m1] + ' ' + d1 + ' \u2013 ' + MON[m2] + ' ' + d2 + ', ' + y1;
  return MON[m1] + ' ' + d1 + ' \u2013 ' + d2 + ', ' + y1;
}
function fmtTime(min, off) {
  const t = (((min + off) % 1440) + 1440) % 1440, hh = Math.floor(t / 60), mm = t % 60;
  return ((hh + 11) % 12 + 1) + ':' + String(mm).padStart(2, '0') + (hh < 12 ? ' AM' : ' PM');
}
function fmtDur(min) {
  if (min < 60) return Math.max(1, Math.round(min)) + ' min';
  if (min < 1440) { const hh = Math.floor(min / 60), mm = Math.round(min % 60); return hh + ' h' + (mm ? ' ' + mm + ' min' : ''); }
  const d = Math.floor(min / 1440), hh = Math.round((min % 1440) / 60);
  return num(d) + ' d' + (hh ? ' ' + hh + ' h' : '');
}
let UNIT = store.get('unit', /-(US|GB|LR|MM)\b/.test(navigator.language || '') ? 'mi' : 'km');     // miles where roads are signed in miles
const toUnit = (km) => (UNIT === 'mi' ? km / KM_MI : km);
const fromUnit = (v) => (UNIT === 'mi' ? v * KM_MI : v);
function fmtDist(km) {
  const v = toUnit(km);
  if (v < 0.1) return UNIT === 'mi' ? Math.max(50, Math.round(km * 3280.84 / 50) * 50) + ' ft' : Math.max(10, Math.round(km * 100) * 10) + ' m';
  return (v < 10 ? (Math.round(v * 10) / 10) : num(v)) + ' ' + UNIT;
}
const RAD = Math.PI / 180;
function distKm(a, b, c, d) {
  const p1 = a * RAD, p2 = c * RAD, x = Math.sin((p2 - p1) / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin((d - b) * RAD / 2) ** 2;
  return 2 * 6371.0088 * Math.asin(Math.sqrt(x));
}
function lowerBound(arr, x) { let lo = 0, hi = arr.length; while (lo < hi) { const mid = (lo + hi) >> 1; if (arr[mid] < x) lo = mid + 1; else hi = mid; } return lo; }
const undelta = (a) => { const o = new Int32Array(a.length); let s = 0; for (let i = 0; i < a.length; i++) { s += a[i]; o[i] = s; } return o; };

/* ---------- unpack the data ---------- */
async function loadData() {
  const bin = atob($('#blob').textContent.trim());
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
  return JSON.parse(await new Response(stream).text());
}
let D;
try { D = await loadData(); } catch (err) {
  $('#panel').replaceChildren(h('p', { class: 'warn' }, 'This page could not unpack its data: ' + err.message));
  return;
}
$('#blob').remove();

const C = D.cities; C.n = C.id.length;
C.latd = Float64Array.from(C.lat, (v) => v / 1e4); C.lngd = Float64Array.from(C.lng, (v) => v / 1e4);
const cityById = new Map(C.id.map((id, i) => [id, i]));
const reach = (pop) => Math.sqrt(D.meta.reach.r0 ** 2 + pop / (Math.PI * D.meta.reach.rho));
const regionName = (i) => D.admin1[C.cc[i] + '.' + C.a1[i]] || '';
const countryName = (cc) => D.countries[cc] || cc;
const cityWhere = (i) => [regionName(i), countryName(C.cc[i])].filter(Boolean).join(', ');
const cityShort = (i) => C.name[i] + (C.cc[i] === 'US' ? ', ' + C.a1[i] : '');

const P = { n: D.places.lat.length, lat: Float64Array.from(D.places.lat, (v) => v / 1e6), lng: Float64Array.from(D.places.lng, (v) => v / 1e6),
  pid: D.places.pid, kind: D.places.kind, near: D.places.city, sure: D.places.sure, km: D.places.km };
P.city = Int32Array.from(P.near, (c, i) => (P.sure[i] > 0 || P.km[i] <= 100 ? c : -1));   // -1: open country, over 10 km from any town
P.min = new Float64Array(P.n); P.cnt = new Int32Array(P.n); P.last = new Int32Array(P.n);
const KIND = ['Place', 'Home', 'Work', 'Home (inferred)', 'Work (inferred)', 'Saved address'];

const V = { n: D.visits.s.length, s: undelta(D.visits.s), p: D.visits.p, lvl: D.visits.lvl, off: D.visits.off };
V.e = Int32Array.from(V.s, (s, i) => s + D.visits.d[i]);
const V0 = []; for (let i = 0; i < V.n; i++) if (!V.lvl[i]) V0.push(i);

const A = { n: D.acts.s.length, s: undelta(D.acts.s), type: D.acts.type, m: D.acts.m, off: D.acts.off,
  lat1: D.acts.lat1, lng1: D.acts.lng1, lat2: D.acts.lat2, lng2: D.acts.lng2 };
A.e = Int32Array.from(A.s, (s, i) => s + D.acts.d[i]);
const ACT = { IN_PASSENGER_VEHICLE: 'Drive', IN_VEHICLE: 'Drive', WALKING: 'Walk', CYCLING: 'Bike ride', FLYING: 'Flight', IN_BUS: 'Bus', IN_FERRY: 'Ferry',
  IN_SUBWAY: 'Subway', IN_TRAIN: 'Train', IN_TRAM: 'Tram', SKIING: 'Skiing', IN_GONDOLA_LIFT: 'Gondola', RUNNING: 'Run', MOTORCYCLING: 'Motorcycle',
  SNOWBOARDING: 'Snowboarding', SAILING: 'Sailing', UNKNOWN_ACTIVITY_TYPE: 'Moving' };
const actName = (i) => ACT[D.actTypes[A.type[i]]] || 'Moving';
const FLY = D.actTypes.indexOf('FLYING');

const T = { n: D.path.t.length, t: undelta(D.path.t), city: Int32Array.from(D.path.city) };
T.lat = Float64Array.from(undelta(D.path.lat), (v) => v / 1e5); T.lng = Float64Array.from(undelta(D.path.lng), (v) => v / 1e5);
T.off = new Int16Array(T.n); T.air = new Uint8Array(T.n);
{ let vi = 0, off = V.off[V0[0]];
  for (let i = 0; i < T.n; i++) { while (vi < V0.length && V.s[V0[vi]] <= T.t[i]) off = V.off[V0[vi++]]; T.off[i] = off; }
  for (let a = 0; a < A.n; a++) if (A.type[a] === FLY) for (let i = lowerBound(T.t, A.s[a]); i < T.n && T.t[i] <= A.e[a]; i++) { T.air[i] = 1; T.city[i] = -1; } }

/* ---------- days, cities, countries ---------- */
const DAY0 = Math.min(dayOf(V.s[V0[0]], V.off[V0[0]]), T.n ? dayOf(T.t[0], T.off[0]) : Infinity);
const DAYN = Math.max(dayOf(V.e[V0[V0.length - 1]], V.off[V0[V0.length - 1]]), T.n ? dayOf(T.t[T.n - 1], T.off[T.n - 1]) : 0) + 1;
const NDAYS = DAYN - DAY0, Y0 = ymd(DAY0)[0], Y1 = ymd(DAYN - 1)[0];
const labs = new Map();     // city index -> what you did there
const lab = (ci) => { let l = labs.get(ci); if (!l) { l = { ci, vdays: new Set(), pdays: new Set(), min: 0, n: 0, first: Infinity, last: -Infinity }; labs.set(ci, l); } return l; };
const ccDays = new Map(), regDays = new Map();
const dayAcc = new Array(NDAYS), dayTop = new Int32Array(NDAYS).fill(-1), dayTopMin = new Int32Array(NDAYS), dayHas = new Uint8Array(NDAYS);
const addTo = (map, k, d) => { let s = map.get(k); if (!s) map.set(k, s = new Set()); s.add(d); };
for (const v of V0) {
  const p = V.p[v], ci = P.city[p], off = V.off[v], s = V.s[v], e = V.e[v];
  P.min[p] += e - s; P.cnt[p]++; P.last[p] = v;
  const d0 = dayOf(s, off), d1 = dayOf(Math.max(s, e - 1), off), cc = C.cc[P.near[p]], rk = cc + '.' + C.a1[P.near[p]];
  const l = ci >= 0 ? lab(ci) : null;
  if (l) { l.min += e - s; l.n++; l.first = Math.min(l.first, d0); l.last = Math.max(l.last, d1); }
  for (let d = d0; d <= d1; d++) {
    const k = d - DAY0; if (k < 0 || k >= NDAYS) continue;
    const a = Math.max(s, d * 1440 - off), b = Math.min(e, (d + 1) * 1440 - off);
    const acc = dayAcc[k] || (dayAcc[k] = new Map()), key = ci >= 0 ? ci : -2;
    acc.set(key, (acc.get(key) || 0) + Math.max(0, b - a)); dayHas[k] = 1;
    if (l) l.vdays.add(d);
    addTo(ccDays, cc, d); addTo(regDays, rk, d);
  }
}
for (let k = 0; k < NDAYS; k++) if (dayAcc[k]) for (const [ci, m] of dayAcc[k]) if (m >= dayTopMin[k]) { dayTop[k] = ci; dayTopMin[k] = m; }
for (let i = 0; i < T.n; i++) {
  const k = dayOf(T.t[i], T.off[i]) - DAY0; if (k >= 0 && k < NDAYS && !dayHas[k]) dayHas[k] = 2;
  if (T.city[i] >= 0) lab(T.city[i]).pdays.add(k + DAY0);
}
for (const l of labs.values()) { l.days = l.vdays.size; l.pass = 0; for (const d of l.pdays) if (!l.vdays.has(d)) l.pass++; }
const visited = [...labs.values()].filter((l) => l.days > 0).sort((a, b) => b.days - a.days || b.min - a.min);
/* which cities own a colour on the calendar: the ones that were the main place of the most days */
const topCount = new Map(); for (let k = 0; k < NDAYS; k++) if (dayTop[k] >= 0) topCount.set(dayTop[k], (topCount.get(dayTop[k]) || 0) + 1);
const colorOf = new Map([...topCount.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8).map(([ci], i) => [ci, i]));

/* ---------- questions the page can answer ---------- */
function ask(pred, passPred, gap) {
  const match = new Uint8Array(NDAYS), stays = [], passes = [], placeMin = new Map(), labMin = new Map(), perYear = new Map();
  let cur = null, days = 0, min = 0;
  for (let k = 0; k < V0.length; k++) {
    const v = V0[k]; if (!pred(v)) continue;
    const s = V.s[v], e = V.e[v], off = V.off[v], p = V.p[v];
    if (cur && s - cur.e <= gap) { cur.e = Math.max(cur.e, e); cur.k1 = k; cur.n++; }
    else { cur = { s, e, k0: k, k1: k, n: 1, min: 0, days: 0, offS: off, id: stays.length }; stays.push(cur); }
    cur.offE = off; cur.min += e - s; min += e - s;
    for (let d = dayOf(s, off), d1 = dayOf(Math.max(s, e - 1), off); d <= d1; d++) {
      const i = d - DAY0; if (i >= 0 && i < NDAYS && !match[i]) { match[i] = 1; cur.days++; days++; const y = ymd(d)[0]; perYear.set(y, (perYear.get(y) || 0) + 1); }
    }
    placeMin.set(p, (placeMin.get(p) || 0) + e - s);
    labMin.set(P.city[p], (labMin.get(P.city[p]) || 0) + e - s);
  }
  for (const st of stays) { st.d0 = dayOf(st.s, st.offS); st.d1 = dayOf(Math.max(st.s, st.e - 1), st.offE); }
  if (passPred) {
    let last = null;
    for (let i = 0; i < T.n; i++) {
      if (T.air[i] || !passPred(i)) continue;
      const d = dayOf(T.t[i], T.off[i]), k = d - DAY0;
      if (k < 0 || k >= NDAYS || match[k] === 1) continue;
      if (!last || last.d !== d) { last = { d, t0: T.t[i], t1: T.t[i], off: T.off[i], n: 0 }; passes.push(last); match[k] = 2; }
      last.t1 = T.t[i]; last.n++;
    }
  }
  return { match, stays, passes, placeMin, labMin, perYear, days, min, first: stays.length ? stays[0].d0 : null, last: stays.length ? stays[stays.length - 1].d1 : null };
}
function askCity(ci, rKm) {
  const set = new Set([ci]), around = [];
  for (const l of visited) {
    if (l.ci === ci) continue;
    const km = distKm(C.latd[ci], C.lngd[ci], C.latd[l.ci], C.lngd[l.ci]);
    if (km <= 45) { around.push({ ci: l.ci, km, days: l.days, on: km <= rKm }); if (km <= rKm) set.add(l.ci); }
  }
  around.sort((a, b) => a.km - b.km);
  const r = ask((v) => set.has(P.city[V.p[v]]), (i) => set.has(T.city[i]), GAP_MIN);
  r.around = around; return r;
}
function askNear(lat, lng, rKm) {
  const ky = 110.57, kx = 111.32 * Math.cos(lat * RAD), r2 = rKm * rKm;
  const inP = new Uint8Array(P.n);
  for (let p = 0; p < P.n; p++) { const dy = (P.lat[p] - lat) * ky, dx = (P.lng[p] - lng) * kx; if (dx * dx + dy * dy <= r2) inP[p] = 1; }
  return ask((v) => inP[V.p[v]] === 1, (i) => { const dy = (T.lat[i] - lat) * ky, dx = (T.lng[i] - lng) * kx; return dx * dx + dy * dy <= r2; }, GAP_MIN);
}
const askCountry = (cc) => ask((v) => C.cc[P.near[V.p[v]]] === cc, (i) => T.city[i] >= 0 && C.cc[T.city[i]] === cc, GAP_MIN);
const askRegion = (cc, a1) => ask((v) => { const c = P.near[V.p[v]]; return C.cc[c] === cc && C.a1[c] === a1; }, (i) => T.city[i] >= 0 && C.cc[T.city[i]] === cc && C.a1[T.city[i]] === a1, GAP_MIN);
const askPlace = (p) => ask((v) => V.p[v] === p, null, 0);
function closestPlace(lat, lng) {
  let best = -1, bd = Infinity;
  for (let p = 0; p < P.n; p++) { if (!P.cnt[p]) continue; const d = distKm(lat, lng, P.lat[p], P.lng[p]); if (d < bd) { bd = d; best = p; } }
  return { p: best, km: bd };
}

/* ---------- trips: stretches spent more than 60 km from home ---------- */
const trips = (function () {
  const homeV = V0.filter((v) => P.kind[V.p[v]] === 1);
  let fixed = 0; for (let p = 1; p < P.n; p++) if (P.min[p] > P.min[fixed]) fixed = p;
  const out = []; let hi = 0, cur = null, prevEnd = null, prevOff = V.off[V0[0]];
  for (let k = 0; k < V0.length; k++) {
    const v = V0[k]; let hp = fixed;
    if (homeV.length) {
      while (hi + 1 < homeV.length && V.s[homeV[hi + 1]] <= V.s[v]) hi++;
      let hv = homeV[hi];
      if (hi + 1 < homeV.length && Math.abs(V.s[homeV[hi + 1]] - V.s[v]) < Math.abs(V.s[v] - V.e[hv])) hv = homeV[hi + 1];
      hp = V.p[hv];
    }
    const km = distKm(P.lat[V.p[v]], P.lng[V.p[v]], P.lat[hp], P.lng[hp]);
    if (km > AWAY_KM) {
      if (!cur) cur = { k0: k, k1: k, s: prevEnd != null && V.s[v] - prevEnd <= 2160 ? prevEnd : V.s[v], offS: prevEnd != null ? prevOff : V.off[v], maxKm: 0, away: 0 };
      cur.k1 = k; cur.maxKm = Math.max(cur.maxKm, km); cur.away += V.e[v] - V.s[v];
    } else {
      if (cur) { const le = V.e[V0[cur.k1]]; cur.e = V.s[v] - le <= 2160 ? V.s[v] : le; cur.offE = V.off[v]; out.push(cur); cur = null; }
      prevEnd = V.e[v]; prevOff = V.off[v];
    }
  }
  if (cur) { cur.e = V.e[V0[cur.k1]]; cur.offE = V.off[V0[cur.k1]]; out.push(cur); }
  return out.filter((t) => t.e - t.s >= 180 && t.away >= 15).map((t, id) => {
    const m = new Map(); t.ccs = new Set();
    for (let k = t.k0; k <= t.k1; k++) { const v = V0[k], p = V.p[v]; m.set(P.city[p], (m.get(P.city[p]) || 0) + V.e[v] - V.s[v]); t.ccs.add(C.cc[P.near[p]]); }
    t.labs = [...m.entries()].sort((a, b) => b[1] - a[1]);
    t.id = id; t.d0 = dayOf(t.s, t.offS); t.d1 = dayOf(Math.max(t.s, t.e - 1), t.offE); t.nights = t.d1 - t.d0;
    const names = t.labs.filter(([ci]) => ci >= 0).slice(0, 2).map(([ci]) => C.name[ci]);
    const extra = t.labs.filter(([ci]) => ci >= 0).length - names.length;
    t.title = (names.length ? names.join(', ') : 'Open country') + (extra > 0 ? ' +' + extra : '');
    return t;
  });
})();
