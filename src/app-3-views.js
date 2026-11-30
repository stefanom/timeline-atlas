/* ---------- where the page is: everything lives in the address, so Back works ---------- */
let ST = {}, lastKey = null;
function parseHash() {
  const o = {};
  for (const kv of location.hash.replace(/^#/, '').split('&')) { if (!kv) continue; const i = kv.indexOf('='); o[decodeURIComponent(i < 0 ? kv : kv.slice(0, i))] = i < 0 ? '' : decodeURIComponent(kv.slice(i + 1)); }
  return o;
}
const hashOf = (o) => Object.entries(o).filter(([, v]) => v != null && v !== '').map(([k, v]) => k + '=' + encodeURIComponent(v)).join('&');
function go(o, replace) { const s = hashOf(o); if (replace) { history.replaceState(null, '', '#' + s); render(); } else if ('#' + s !== location.hash && !(s === '' && location.hash === '')) location.hash = s; else render(); }
const link = (o, props, ...kids) => h('a', Object.assign({ href: '#' + hashOf(o) }, props), ...kids);
const gmaps = (p) => 'https://www.google.com/maps/search/?api=1&query=' + P.lat[p].toFixed(6) + ',' + P.lng[p].toFixed(6) + (P.pid[p] ? '&query_place_id=' + encodeURIComponent(P.pid[p]) : '');
const STOPS = [0, 1, 2, 3, 5, 8, 10, 15, 20, 30], NSTOPS = [0.25, 0.5, 1, 2, 3, 5, 10, 20, 50];
const nearestStop = (stops, v) => stops.reduce((b, s, i) => (Math.abs(s - v) < Math.abs(stops[b] - v) ? i : b), 0);

function stage(o) {
  cal.match = o.match || null; cal.sel = o.sel || null; cal.hover = null;
  $('#calTitle').textContent = o.calTitle || 'Every day on record'; calLegend(o.legend || null);
  if (!$('#calBody').hidden) cal.draw();
  paintDots(o.hit || null); showSelection(o);
  if (o.fit && o.fit.length) {
    map.invalidateSize({ pan: false });   // the calendar above may just have changed height: measure the map again before fitting to it
    fitTo(o.fit);
  }
}

/* ---------- pieces shared by every answer ---------- */
function yearBars(perYear) {
  const max = Math.max(1, ...perYear.values()), box = h('div', { class: 'years', role: 'img', 'aria-label': 'Days per year' });
  for (let y = Y0; y <= Y1; y++) { const n = perYear.get(y) || 0; box.append(h('div', { class: 'bar' + (n ? '' : ' zero'), title: y + ': ' + plural(n, 'day'), style: { height: n ? Math.max(4, n / max * 100) + '%' : '1px' } })); }
  return [box, h('div', { class: 'years-ax' }, h('span', null, Y0), h('span', null, Y1))];
}
function statRow(...cells) { return h('div', { class: 'stats' }, cells.map(([n, l]) => h('div', null, h('span', { class: 'n' }, n), h('span', { class: 'l' }, l)))); }
function staysList(r, noun) {
  const out = []; let year = null, ul = null;
  for (const s of [...r.stays].reverse()) {
    const y = ymd(s.d0)[0];
    if (y !== year) { year = y; out.push(h('h3', { class: 'yr' }, y, h('span', { class: 'mono' }, plural(r.perYear.get(y) || 0, 'day')))); ul = h('div', { class: 'rows' }); out.push(ul); }
    const sel = String(s.id) === ST.stay;
    ul.append(h('a', { class: 'row' + (sel ? ' sel' : ''), href: '#' + hashOf(Object.assign({}, ST, { stay: sel ? null : s.id })), onmouseenter: () => { cal.hover = [s.d0, s.d1]; cal.draw(); }, onmouseleave: () => { cal.hover = null; cal.draw(); } },
      h('span', { class: 'a' }, fmtRange(s.d0, s.d1)), h('span', { class: 'b' }, s.d1 > s.d0 ? plural(s.d1 - s.d0, 'night') : fmtDur(s.min))));
    if (sel) {
      const chips = []; for (let d = s.d0; d <= s.d1 && chips.length < 31; d++) if (r.match[d - DAY0] === 1) chips.push(link({ day: iso(d) }, { class: 'chip mono' }, MON[ymd(d)[1]] + ' ' + ymd(d)[2]));
      ul.append(h('div', { class: 'detail' }, 'Arrived ' + fmtDay(s.d0) + ', ' + fmtTime(s.s, s.offS) + '. Left ' + fmtDay(s.d1) + ', ' + fmtTime(s.e, s.offE) + '. ' + fmtDur(s.min) + ' recorded ' + noun + ' over ' + plural(s.n, 'visit') + '.',
        h('div', { class: 'chips' }, chips, s.days > chips.length ? h('span', { class: 'note' }, '+ ' + (s.days - chips.length) + ' more days: pick any on the calendar') : null)));
    }
  }
  if (r.passes.length) {
    out.push(h('h2', { class: 'sec' }, 'Passed through, no stop recorded', h('span', null, plural(r.passes.length, 'day'))));
    out.push(h('div', { class: 'rows' }, [...r.passes].reverse().slice(0, 200).map((p) => link({ day: iso(p.d) }, { class: 'row pass' }, h('span', { class: 'a' }, fmtDay(p.d)), h('span', { class: 'b' }, fmtTime(p.t0, p.off) + (p.t1 > p.t0 ? ' \u2013 ' + fmtTime(p.t1, p.off) : ''))))));
  }
  return out;
}
function answerLine(name, r, verb) {
  if (r.days) return h('p', { class: 'answer' }, 'You were ' + verb + ' ', h('b', null, name), ' on ', h('span', { class: 'hit' }, plural(r.days, 'day')), ', in ' + plural(r.stays.length, 'stay') + ' from ', h('b', null, fmtMonYear(r.first)), ' to ', h('b', null, fmtMonYear(r.last)), '. Most recent: ', h('b', null, fmtRange(r.stays[r.stays.length - 1].d0, r.last)), '.');
  if (r.passes.length) return h('p', { class: 'answer' }, 'No stop recorded ' + verb + ' ', h('b', null, name), ', but you passed through on ', h('span', { class: 'hit' }, plural(r.passes.length, 'day')), '.');
  return h('p', { class: 'answer' }, 'No record of you ' + verb + ' ', h('b', null, name), '.');
}
function resultView(o) {
  const r = o.r, sel = ST.stay != null ? r.stays[+ST.stay] : null, same = lastKey === o.key;
  const body = [link({}, { class: 'back' }, '\u2190 All places'), h('div', { class: 'eyebrow' }, o.eyebrow), h('h2', { class: 'title' }, o.title), o.where ? h('p', { class: 'where' }, o.where) : null,
    answerLine(o.name || o.title, r, o.verb || 'in')];
  if (r.days) body.push(statRow([num(r.days), 'days'], [num(r.stays.length), r.stays.length === 1 ? 'stay' : 'stays'], [fmtDur(r.min).replace(/ \d+ (h|min)$/, ''), 'recorded there']), yearBars(r.perYear));
  if (o.controls) body.push(o.controls);
  if (o.extra) body.push(o.extra);
  if (r.stays.length) body.push(h('h2', { class: 'sec' }, o.listTitle || 'Stays, newest first', h('span', null, 'select one to see it')));
  body.push(staysList(r, o.noun || 'there'));
  const selPlaces = sel ? (() => { const s = new Set(); for (let k = sel.k0; k <= sel.k1; k++) { const p = V.p[V0[k]]; if (r.placeMin.has(p)) s.add(p); } return s; })() : null;
  stage({ match: r.match, legend: o.legend, calTitle: o.calTitle, hit: selPlaces || r.placeMin, sel: sel ? [sel.d0, sel.d1] : null, span: sel ? [sel.s, sel.e] : null, circle: o.circle,
    fit: sel ? placePts(selPlaces) : (same && ST.stay == null && o.keepView ? null : (r.placeMin.size ? placePts(r.placeMin.keys()) : o.center ? [o.center] : null)) });
  if (!r.placeMin.size && o.center && !same) fitTo([o.center], 9);
  return body;
}
function closestNote(lat, lng) {
  const c = closestPlace(lat, lng); if (c.p < 0) return null;
  return h('p', { class: 'note' }, 'The closest place you stopped at is ' + fmtDist(c.km) + ' away: ', link({ place: c.p }, null, placeName(c.p)), ', last on ' + fmtDay(dayOf(V.s[P.last[c.p]], V.off[P.last[c.p]])) + '.');
}

/* ---------- the answers ---------- */
function viewCity(ci) {
  const l = labs.get(ci), where = h('span', null, regionName(ci) ? [link({ region: C.cc[ci] + '.' + C.a1[ci] }, null, regionName(ci)), ', '] : null, link({ country: C.cc[ci] }, null, countryName(C.cc[ci])));
  if (!l || (!l.days && !l.pass)) return viewNear(C.latd[ci], C.lngd[ci], ST.r != null ? +ST.r : Math.min(15, Math.max(2, reach(C.pop[ci]))), { title: C.name[ci], where, eyebrow: C.x[ci] ? 'Neighbourhood' : 'City', key: 'city' + ci });
  const rKm = ST.r != null ? +ST.r : 0, r = askCity(ci, rKm), si = nearestStop(STOPS, toUnit(rKm));
  const label = (i) => (STOPS[i] === 0 ? C.name[ci] + ' only' : '+ towns within ' + STOPS[i] + ' ' + UNIT);
  const val = h('span', { class: 'val' }, label(si));
  const controls = h('div', { class: 'widen' }, h('div', { class: 'eyebrow' }, 'Widen to nearby towns'),
    h('div', { class: 'row' }, h('input', { type: 'range', min: 0, max: STOPS.length - 1, step: 1, value: si, 'aria-label': 'Include towns within this distance', oninput: (e) => { val.textContent = label(+e.target.value); },
      onchange: (e) => go(Object.assign({}, ST, { r: STOPS[+e.target.value] ? fromUnit(STOPS[+e.target.value]).toFixed(2) : null, stay: null }), true) }), val),
    r.around.length ? h('div', { class: 'chips' }, r.around.slice(0, 8).map((a) => h('a', { class: 'chip' + (a.on ? ' on' : ''), title: a.on ? 'Included. Open ' + C.name[a.ci] : 'Widen to include ' + C.name[a.ci],
      href: '#' + hashOf(a.on ? { city: C.id[a.ci] } : Object.assign({}, ST, { r: fromUnit(STOPS.find((s) => fromUnit(s) >= a.km) || STOPS[STOPS.length - 1]).toFixed(2), stay: null })) }, C.name[a.ci], h('span', { class: 'mono' }, a.days + ' d \u00b7 ' + fmtDist(a.km))))) : null,
    h('p', { class: 'note' }, D.meta.censusBoundaries && C.cc[ci] === 'US' ? 'Days are counted inside the city limits (US Census boundaries). Airports and suburbs often sit in the next town over.' : 'Each place counts toward its closest town, with big cities reaching further. Widen to pull in neighbours.'));
  return resultView({ key: 'city' + ci, r, eyebrow: rKm ? 'City and nearby towns' : 'City', title: C.name[ci], where, name: C.name[ci] + (rKm ? ' and nearby' : ''), controls, legend: 'in ' + C.name[ci], calTitle: 'Days in ' + C.name[ci],
    center: [C.latd[ci], C.lngd[ci]], circle: rKm ? { center: [C.latd[ci], C.lngd[ci]], km: rKm } : null, extra: l.days ? null : closestNote(C.latd[ci], C.lngd[ci]) });
}
function viewNear(lat, lng, rKm, o) {
  o = o || {};
  const si = nearestStop(NSTOPS, toUnit(rKm)), km = fromUnit(NSTOPS[si]), r = askNear(lat, lng, km), what = o.title || lat.toFixed(4) + ', ' + lng.toFixed(4);
  const val = h('span', { class: 'val' }, 'within ' + NSTOPS[si] + ' ' + UNIT);
  const controls = h('div', { class: 'widen' }, h('div', { class: 'eyebrow' }, 'Radius'), h('div', { class: 'row' },
    h('input', { type: 'range', min: 0, max: NSTOPS.length - 1, step: 1, value: si, 'aria-label': 'Radius', oninput: (e) => { val.textContent = 'within ' + NSTOPS[+e.target.value] + ' ' + UNIT; },
      onchange: (e) => go(Object.assign({}, ST, { r: fromUnit(NSTOPS[+e.target.value]).toFixed(2), stay: null }), true) }), val),
    o.title ? h('p', { class: 'note' }, 'No stop of yours counts toward ' + o.title + ' itself, so this looks at everything within a radius of its centre.') : null);
  return resultView({ key: o.key || 'near' + lat + ',' + lng, r, eyebrow: o.eyebrow || 'Around a point', title: o.title || 'Around this point', where: o.where || h('span', { class: 'mono' }, what), name: NSTOPS[si] + ' ' + UNIT + ' of ' + what, verb: 'within',
    controls, legend: 'within ' + NSTOPS[si] + ' ' + UNIT, calTitle: 'Days near ' + what, center: [lat, lng], circle: { center: [lat, lng], km }, keepView: true, extra: r.days ? null : closestNote(lat, lng) });
}
function cityTally(labMin, title) {
  const rows = [...labMin.entries()].filter(([ci]) => ci >= 0).sort((a, b) => b[1] - a[1]).slice(0, 12);
  return rows.length ? [h('h2', { class: 'sec' }, title, h('span', null, 'time recorded')), h('div', { class: 'rows' }, rows.map(([ci, m]) => link({ city: C.id[ci] }, { class: 'row' }, h('span', null, h('span', { class: 'nm' }, C.name[ci]), h('span', { class: 'sub' }, regionName(ci))), h('span', { class: 'b' }, fmtDur(m)))))] : null;
}
function viewCountry(cc) { const r = askCountry(cc); return resultView({ key: 'cc' + cc, r, eyebrow: 'Country', title: countryName(cc), legend: 'in ' + countryName(cc), calTitle: 'Days in ' + countryName(cc), extra: cityTally(r.labMin, 'Where in ' + countryName(cc)) }); }
function viewRegion(key) {
  const [cc, a1] = key.split('.'), name = D.admin1[key] || key, r = askRegion(cc, a1);
  return resultView({ key: 'reg' + key, r, eyebrow: 'Region', title: name, where: link({ country: cc }, null, countryName(cc)), legend: 'in ' + name, calTitle: 'Days in ' + name, extra: cityTally(r.labMin, 'Where in ' + name) });
}
function viewPlace(p) {
  const r = askPlace(p), ci = P.city[p];
  return resultView({ key: 'place' + p, r, eyebrow: P.kind[p] ? KIND[P.kind[p]] : 'A single place', title: placeName(p), name: 'this place', verb: 'at', noun: 'here', listTitle: 'Visits, newest first',
    where: h('span', null, h('span', { class: 'mono' }, P.lat[p].toFixed(5) + ', ' + P.lng[p].toFixed(5)), ' \u00b7 ', h('a', { href: gmaps(p), target: '_blank', rel: 'noopener' }, 'Name it in Google Maps \u2197'), ci >= 0 ? [' \u00b7 ', link({ city: C.id[ci] }, null, 'All of ' + C.name[ci])] : null),
    legend: 'at this place', calTitle: 'Days at this place', center: [P.lat[p], P.lng[p]] });
}
function viewDay(day) {
  const items = [];
  for (let i = lowerBound(V.s, (day - 12) * 1440); i < V.n && V.s[i] < (day + 2) * 1440; i++) if (dayOf(V.s[i], V.off[i]) <= day && dayOf(Math.max(V.s[i], V.e[i] - 1), V.off[i]) >= day) items.push({ v: i, s: V.s[i], e: V.e[i], off: V.off[i] });
  for (let i = lowerBound(A.s, (day - 3) * 1440); i < A.n && A.s[i] < (day + 2) * 1440; i++) if (dayOf(A.s[i], A.off[i]) <= day && dayOf(Math.max(A.s[i], A.e[i] - 1), A.off[i]) >= day) items.push({ a: i, s: A.s[i], e: A.e[i], off: A.off[i] });
  items.sort((x, y) => x.s - y.s || (x.v != null ? V.lvl[x.v] : 0) - (y.v != null ? V.lvl[y.v] : 0));
  const k = day - DAY0, top = dayTop[k], order = [], numOf = new Map(), [, , , wd] = ymd(day);
  for (const it of items) if (it.v != null && !V.lvl[it.v] && !numOf.has(V.p[it.v])) { numOf.set(V.p[it.v], order.length + 1); order.push(V.p[it.v]); }
  const clip = (it) => {
    const a = dayOf(it.s, it.off) < day, b = dayOf(Math.max(it.s, it.e - 1), it.off) > day, t0 = fmtTime(it.s, it.off), t1 = fmtTime(it.e, it.off);
    if (a && b) return 'all day';
    if (a) return 'until ' + t1;
    if (b) return 'from ' + t0;
    return (t0.slice(-2) === t1.slice(-2) ? t0.slice(0, -3) : t0) + ' \u2013 ' + t1;
  };
  const rows = items.map((it) => {
    if (it.a != null) return h('div', { class: 'seg move' }, h('span', { class: 't' }, clip(it)), h('span', { class: 'mk' }), h('span', { class: 'd' }, actName(it.a) + (A.m[it.a] ? ' \u00b7 ' + fmtDist(A.m[it.a] / 1000) : '') + ' \u00b7 ' + fmtDur(it.e - it.s)));
    const p = V.p[it.v], inner = V.lvl[it.v];
    return h('div', { class: 'seg' + (inner ? ' in' : '') }, h('span', { class: 't' }, clip(it)), inner ? h('span') : h('span', { class: 'mk' }, numOf.get(p)),
      h('span', { class: 'd' }, P.cnt[p] ? link({ place: p }, { class: 'nm' }, placeName(p)) : h('span', { class: 'nm' }, placeName(p)),
        h('span', { class: 'x' }, fmtDur(it.e - it.s) + (P.cnt[p] > 1 ? ' \u00b7 one of ' + P.cnt[p] + ' visits' : '') + ' \u00b7 ', h('a', { href: gmaps(p), target: '_blank', rel: 'noopener' }, 'Google Maps \u2197'))));
  });
  const off = items.length ? items[0].off : 0, span = [day * 1440 - off, (day + 1) * 1440 - off], pts = placePts(order);
  for (const line of pathLines(span[0], span[1])) for (const q of line) pts.push(q);
  stage({ sel: [day, day], hit: new Set(order), span, numbered: order, fit: pts });
  return [link({}, { class: 'back' }, '\u2190 All places'), h('div', { class: 'eyebrow' }, WDAY[wd]), h('h2', { class: 'title' }, fmtDay(day)),
    h('p', { class: 'where' }, dayHas[k] === 1 ? ['Mostly ', top >= 0 ? ['in ', link({ city: C.id[top] }, null, cityShort(top))] : 'in open country'] : dayHas[k] === 2 ? 'On the move, no stop recorded' : 'Nothing recorded this day'),
    h('div', { class: 'daynav' }, day > DAY0 ? link({ day: iso(day - 1) }, { 'aria-label': 'Previous day' }, '\u2190 ' + fmtDay(day - 1).replace(/, \d+$/, '')) : null, day < DAYN - 1 ? link({ day: iso(day + 1) }, { 'aria-label': 'Next day' }, fmtDay(day + 1).replace(/, \d+$/, '') + ' \u2192') : null,
      link({ range: iso(day).slice(0, 7) }, null, 'Whole month')),
    rows.length ? rows : h('p', { class: 'empty' }, 'No visits or movement were recorded.')];
}
function journal(d0, d1) {
  const runs = []; let cur = null;
  for (let d = Math.max(d0, DAY0); d <= Math.min(d1, DAYN - 1); d++) { const k = d - DAY0; if (dayHas[k] !== 1) continue; if (cur && cur.ci === dayTop[k] && d - cur.d1 <= 2) cur.d1 = d; else runs.push(cur = { ci: dayTop[k], d0: d, d1: d }); }
  return runs;
}
function viewRange(key) {
  const m = /^(\d{4})(?:-(\d{1,2}))?$/.exec(key); if (!m) return viewHome();
  const y = +m[1], mo = m[2] ? +m[2] - 1 : null, d0 = dayFrom(y, mo == null ? 0 : mo, 1), d1 = (mo == null ? dayFrom(y + 1, 0, 1) : dayFrom(y, mo + 1, 1)) - 1, runs = journal(d0, d1);
  const tally = new Map(), hit = new Set(); let rec = 0;
  for (let d = Math.max(d0, DAY0); d <= Math.min(d1, DAYN - 1); d++) if (dayHas[d - DAY0] === 1) { rec++; tally.set(dayTop[d - DAY0], (tally.get(dayTop[d - DAY0]) || 0) + 1); }
  for (let k = lowerBound(V.s, (d0 - 12) * 1440); k < V.n && V.s[k] < (d1 + 2) * 1440; k++) if (!V.lvl[k] && dayOf(V.e[k], V.off[k]) >= d0 && dayOf(V.s[k], V.off[k]) <= d1) hit.add(V.p[k]);
  const prev = mo == null ? String(y - 1) : iso(d0 - 1).slice(0, 7), next = mo == null ? String(y + 1) : iso(d1 + 1).slice(0, 7), title = mo == null ? String(y) : MONTH[mo] + ' ' + y;
  stage({ sel: [d0, d1], hit, fit: placePts(hit) });
  return [link({}, { class: 'back' }, '\u2190 All places'), h('div', { class: 'eyebrow' }, mo == null ? 'A year' : 'A month'), h('h2', { class: 'title' }, title),
    h('p', { class: 'where' }, 'Recorded on ' + rec + ' of ' + (d1 - d0 + 1) + ' days, mostly in ' + plural([...tally.keys()].filter((c) => c >= 0).length, 'city', 'cities') + '.'),
    h('div', { class: 'daynav' }, d0 > DAY0 ? link({ range: prev }, null, '\u2190 ' + prev) : null, d1 < DAYN - 1 ? link({ range: next }, null, next + ' \u2192') : null, mo != null ? link({ range: String(y) }, null, 'All of ' + y) : null),
    h('h2', { class: 'sec' }, 'Where you were, day by day', h('span', null, 'main place each day')),
    h('div', { class: 'rows' }, runs.map((r) => link({ day: iso(r.d0) }, { class: 'row' }, h('span', null, h('span', { class: 'nm' }, r.ci >= 0 ? C.name[r.ci] : 'Open country'), h('span', { class: 'sub' }, r.ci >= 0 ? regionName(r.ci) : '')), h('span', { class: 'b' }, fmtRange(r.d0, r.d1).replace(/, \d{4}$/, ''))))),
    runs.length ? null : h('p', { class: 'empty' }, 'Nothing recorded in this period.')];
}
function viewTrip(t) {
  const runs = [], hit = new Set();
  for (let k = t.k0; k <= t.k1; k++) { const v = V0[k], ci = P.city[V.p[v]]; hit.add(V.p[v]); const last = runs[runs.length - 1]; if (last && last.ci === ci) { last.e = V.e[v]; last.offE = V.off[v]; last.min += V.e[v] - V.s[v]; } else runs.push({ ci, s: V.s[v], e: V.e[v], offS: V.off[v], offE: V.off[v], min: V.e[v] - V.s[v] }); }
  const pts = placePts(hit); for (const f of flightLines(t.s, t.e)) pts.push(f[0], f[1]);
  stage({ sel: [t.d0, t.d1], hit, span: [t.s, t.e], fit: pts });
  return [link({ tab: 'trips' }, { class: 'back' }, '\u2190 All trips'), h('div', { class: 'eyebrow' }, t.nights ? 'Trip' : 'Day trip'), h('h2', { class: 'title' }, t.title), h('p', { class: 'where' }, fmtRange(t.d0, t.d1)),
    statRow([t.nights ? num(t.nights) : fmtDur(t.e - t.s), t.nights ? (t.nights === 1 ? 'night' : 'nights') : 'door to door'], [fmtDist(t.maxKm), 'farthest from home'], [num(t.labs.filter(([c]) => c >= 0).length), 'towns']),
    h('h2', { class: 'sec' }, 'Itinerary', h('span', null, 'select a stop to see that day')),
    h('div', { class: 'rows' }, runs.map((r) => { const a = dayOf(r.s, r.offS), b = dayOf(Math.max(r.s, r.e - 1), r.offE); return link({ day: iso(a) }, { class: 'row' }, h('span', null, h('span', { class: 'nm' }, r.ci >= 0 ? C.name[r.ci] : 'Open country'), h('span', { class: 'sub' }, r.ci >= 0 ? (regionName(r.ci) || countryName(C.cc[r.ci])) : '')), h('span', { class: 'b' }, fmtRange(a, b).replace(/, \d{4}$/, '') + ' \u00b7 ' + fmtDur(r.min))); }))];
}
function viewHome() {
  const tab = ST.tab || 'cities', sort = ST.sort || 'days', body = [];
  const countries = [...ccDays.entries()].map(([cc, s]) => ({ cc, days: s.size, last: Math.max(...s) })).sort((a, b) => b.days - a.days);
  const tabBtn = (id, label, n) => h('button', { type: 'button', role: 'tab', 'aria-selected': String(tab === id), onclick: () => go({ tab: id === 'cities' ? null : id }) }, label, h('span', { class: 'cnt' }, n));
  body.push(h('p', { class: 'answer' }, 'Pick a city below, search for one above, or select any day on the calendar to see where you were.'),
    h('div', { class: 'tabs', role: 'tablist' }, tabBtn('cities', 'Cities', visited.length), tabBtn('countries', 'Countries', countries.length), tabBtn('trips', 'Trips', trips.length)));
  if (tab === 'cities') {
    const list = [...visited]; if (sort === 'recent') list.sort((a, b) => b.last - a.last); else if (sort === 'name') list.sort((a, b) => C.name[a.ci].localeCompare(C.name[b.ci]));
    body.push(h('div', { class: 'sorts' }, [['days', 'Most days'], ['recent', 'Most recent'], ['name', 'A to Z']].map(([id, label]) => h('button', { type: 'button', class: 'linkish', 'aria-pressed': String(sort === id), onclick: () => go({ sort: id === 'days' ? null : id }, true) }, label))),
      h('div', { class: 'rows' }, list.map((l) => { const yrs = new Set([...l.vdays].map((d) => ymd(d)[0])); return link({ city: C.id[l.ci] }, { class: 'row' }, h('span', null, h('span', { class: 'nm' }, C.name[l.ci]), h('span', { class: 'sub' }, cityWhere(l.ci))),
        h('span', { class: 'b' }, plural(l.days, 'day')), h('span', { class: 'more' }, 'Last ' + fmtMonYear(l.last), h('span', { class: 'spark', title: 'Years with a visit, ' + Y0 + ' to ' + Y1 }, Array.from({ length: Y1 - Y0 + 1 }, (_, i) => h('i', { class: yrs.has(Y0 + i) ? 'on' : '' }))))); })));
  } else if (tab === 'countries') {
    body.push(h('div', { class: 'rows' }, countries.map((c) => link({ country: c.cc }, { class: 'row' }, h('span', { class: 'nm' }, countryName(c.cc)), h('span', { class: 'b' }, plural(c.days, 'day')), h('span', { class: 'more' }, 'Last ' + fmtMonYear(c.last))))));
    const regs = [...regDays.entries()].map(([k, s]) => ({ k, days: s.size })).filter((r) => D.admin1[r.k]).sort((a, b) => b.days - a.days);
    body.push(h('h2', { class: 'sec' }, 'States and regions', h('span', null, regs.length)), h('div', { class: 'rows' }, regs.map((r) => link({ region: r.k }, { class: 'row' }, h('span', null, h('span', { class: 'nm' }, D.admin1[r.k]), h('span', { class: 'sub' }, countryName(r.k.split('.')[0]))), h('span', { class: 'b' }, plural(r.days, 'day'))))));
  } else {
    body.push(h('p', { class: 'note' }, 'A trip is any stretch spent more than ' + fmtDist(AWAY_KM) + ' from home, measured from the home on record at the time.'));
    let year = null, ul = null;
    for (const t of [...trips].reverse()) { const y = ymd(t.d0)[0]; if (y !== year) { year = y; body.push(h('h3', { class: 'yr' }, y)); body.push(ul = h('div', { class: 'rows' })); }
      ul.append(link({ trip: t.id }, { class: 'row', onmouseenter: () => { cal.hover = [t.d0, t.d1]; cal.draw(); }, onmouseleave: () => { cal.hover = null; cal.draw(); } }, h('span', { class: 'nm' }, t.title), h('span', { class: 'b' }, t.nights ? plural(t.nights, 'night') : 'day trip'), h('span', { class: 'more mono' }, fmtRange(t.d0, t.d1) + ' \u00b7 ' + fmtDist(t.maxKm) + ' out'))); }
  }
  body.push(h('details', { class: 'about' }, h('summary', null, 'About this data'),
    D.meta.sample ? h('p', { class: 'warn' }, 'This is sample data: a made-up traveller generated by make_sample.py, not a real person. Build the page from your own export to see your history.') : null,
    h('p', null, 'Built ' + new Date(D.meta.built * 1000).toLocaleString() + ' from ' + D.meta.source + ' (' + (D.meta.sourceBytes / 1e6).toFixed(1) + ' MB): ' + num(V.n) + ' visits to ' + num(P.n) + ' places, ' + num(A.n) + ' journeys and ' + num(T.n) + ' route points.'),
    D.meta.status === 'complete' ? null : h('p', { class: 'warn' }, D.meta.cutIn === 'segments' ? 'The export file was cut off part-way through the visits and routes, so the most recent days are missing. Export it again, or copy it again from your phone.' : 'The export file was cut off after the visits and routes. Everything shown here is complete.'),
    h('p', null, 'How a place gets its city: in the US, the Census Bureau boundary it falls inside. Elsewhere, and outside any US city limits, the closest GeoNames town, with larger cities reaching further. A stop more than 10 km from any town counts as open country. A stay ends when you are away for more than a day. Times are local to where you were.'),
    h('p', null, 'Nothing leaves this page except map tile requests when "Street map" is on. Sources: your Google Maps Timeline export; GeoNames (CC BY 4.0); US Census Bureau cartographic boundaries; Natural Earth; map tiles by Esri and OpenStreetMap contributors; Leaflet.')));
  if (lastKey !== 'home') stage({ fit: allPts }); else stage({});
  return body;
}

function render() {
  ST = parseHash();
  let key = 'home', body;
  const ci = ST.city != null ? cityById.get(+ST.city) : undefined, day = fromIso(ST.day);
  if (ci !== undefined) { key = 'city' + ci; body = viewCity(ci); }
  else if (ST.near) { const [la, lo] = ST.near.split(',').map(Number); key = 'near' + la + ',' + lo; body = viewNear(la, lo, ST.r != null ? +ST.r : fromUnit(1)); }
  else if (ST.country && D.countries[ST.country]) { key = 'cc' + ST.country; body = viewCountry(ST.country); }
  else if (ST.region) { key = 'reg' + ST.region; body = viewRegion(ST.region); }
  else if (ST.place != null && +ST.place >= 0 && +ST.place < P.n) { key = 'place' + (+ST.place); body = viewPlace(+ST.place); }
  else if (day != null && day >= DAY0 && day < DAYN) { key = 'day'; body = viewDay(day); }
  else if (ST.trip != null && trips[+ST.trip]) { key = 'trip' + ST.trip; body = viewTrip(trips[+ST.trip]); }
  else if (ST.range) { key = 'range'; body = viewRange(ST.range); }
  else body = viewHome();
  const panel = $('#panel'), keep = key === lastKey && key !== 'day' && key !== 'range' ? panel.scrollTop : 0;
  panel.replaceChildren(...body.flat(Infinity).filter(Boolean)); panel.scrollTop = keep; lastKey = key;
  document.title = (panel.querySelector('.title') ? panel.querySelector('.title').textContent + ' \u00b7 ' : '') + 'Timeline Atlas';
}

/* ---------- search ---------- */
function ensureIndex() { if (C.hay) return; C.hay = new Array(C.n); for (let i = 0; i < C.n; i++) C.hay[i] = ' ' + fold(C.name[i]).replace(/[-'.]/g, ' ') + (C.alt[i] ? ' ' + C.alt[i].replace(/[|\-'.]/g, ' ') : ''); }
function parseDate(q) {
  let m;
  if ((m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(q))) return { day: dayFrom(+m[1], +m[2] - 1, +m[3]) };
  if ((m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(q))) return { day: dayFrom(+m[3], +m[1] - 1, +m[2]) };
  if ((m = /^(\d{4})-(\d{1,2})$/.exec(q))) return { range: m[1] + '-' + m[2].padStart(2, '0') };
  if ((m = /^(\d{4})$/.exec(q)) && +m[1] >= Y0 && +m[1] <= Y1) return { range: m[1] };
  const mi = (s) => MONTH.findIndex((n) => n.toLowerCase().startsWith(s) && s.length >= 3);
  if ((m = /^([a-z]+)\.? (\d{1,2}),? (\d{4})$/.exec(q)) && mi(m[1]) >= 0) return { day: dayFrom(+m[3], mi(m[1]), +m[2]) };
  if ((m = /^(\d{1,2}) ([a-z]+)\.?,? (\d{4})$/.exec(q)) && mi(m[2]) >= 0) return { day: dayFrom(+m[3], mi(m[2]), +m[1]) };
  if ((m = /^([a-z]+)\.?,? (\d{4})$/.exec(q)) && mi(m[1]) >= 0) return { range: m[2] + '-' + String(mi(m[1]) + 1).padStart(2, '0') };
  return null;
}
function suggest(raw) {
  const q = fold(raw.trim()).replace(/\s+/g, ' '), out = []; if (!q) return out;
  const dt = parseDate(q);
  if (dt && dt.day != null && dt.day >= DAY0 && dt.day < DAYN) out.push({ grp: 'Date', nm: fmtDay(dt.day), meta: 'where you were that day', to: { day: iso(dt.day) } });
  if (dt && dt.range) out.push({ grp: 'Date', nm: dt.range.length === 4 ? dt.range : MONTH[+dt.range.slice(5) - 1] + ' ' + dt.range.slice(0, 4), meta: 'where you were, day by day', to: { range: dt.range } });
  const toks = q.replace(/[,.]/g, ' ').split(' ').filter(Boolean), pre = (hay, t) => hay.includes(' ' + t);
  for (const [cc, name] of Object.entries(D.countries)) if (toks.every((t) => pre(' ' + fold(name), t)) || q === cc.toLowerCase()) { const s = ccDays.get(cc); out.push({ grp: 'Country', nm: name, meta: s ? plural(s.size, 'day') : 'no visits', none: !s, to: { country: cc }, rank: s ? s.size : 0 }); }
  for (const [k, s] of regDays) if (D.admin1[k] && toks.every((t) => pre(' ' + fold(D.admin1[k]), t))) out.push({ grp: 'Region', nm: D.admin1[k], sub: countryName(k.split('.')[0]), meta: plural(s.size, 'day'), to: { region: k }, rank: s.size });
  const fixed = out.filter((o) => o.grp === 'Date').concat(out.filter((o) => o.grp !== 'Date').sort((a, b) => b.rank - a.rank).slice(0, 3));
  ensureIndex();
  const hits = [];
  for (let i = 0; i < C.n; i++) {
    const hay = C.hay[i]; if (!pre(hay, toks[0]) && !(toks.length > 1 && toks.some((t) => pre(hay, t)))) continue;
    let ext = null; const ok = toks.every((t) => pre(hay, t) || pre(ext || (ext = ' ' + fold(regionName(i)) + ' ' + C.a1[i].toLowerCase() + ' ' + fold(countryName(C.cc[i])) + ' ' + C.cc[i].toLowerCase()), t));
    if (!ok) continue;
    const l = labs.get(i), nm = fold(C.name[i]), tier = (nm === q || (C.alt[i] && ('|' + C.alt[i] + '|').includes('|' + q + '|'))) ? 0 : nm.startsWith(q) ? 1 : 2;
    hits.push({ i, tier, days: l ? l.days : 0, pass: l ? l.pass : 0 });
  }
  hits.sort((a, b) => (a.tier - b.tier) || (b.days - a.days) || (b.pass - a.pass) || (C.pop[b.i] - C.pop[a.i]));
  const shown = hits.slice(0, 8); shown.sort((a, b) => C.x[a.i] - C.x[b.i]);     // neighbourhoods after cities, order otherwise kept
  for (const { i } of shown) { const l = labs.get(i); fixed.push({ grp: C.x[i] ? 'Neighbourhood' : 'City', nm: C.name[i], sub: cityWhere(i), meta: l && l.days ? plural(l.days, 'day') : l && l.pass ? 'passed through' : 'no visits', none: !(l && (l.days || l.pass)), to: { city: C.id[i] } }); }
  return fixed;
}
const qEl = $('#q'), sEl = $('#sugg'); let opts = [], cursor = 0;
function showSugg() {
  opts = suggest(qEl.value); cursor = 0; sEl.replaceChildren();
  if (!qEl.value.trim()) { sEl.hidden = true; qEl.setAttribute('aria-expanded', 'false'); return; }
  let grp = null;
  opts.forEach((o, i) => { if (o.grp !== grp) { grp = o.grp; sEl.append(h('div', { class: 'grp eyebrow' }, grp)); }
    sEl.append(h('div', { class: 'opt', role: 'option', id: 'opt' + i, 'aria-selected': String(i === 0), onmousedown: (e) => { e.preventDefault(); pick(i); } }, h('span', null, h('span', { class: 'nm' }, o.nm), o.sub ? h('span', { class: 'sub' }, o.sub) : null), h('span', { class: 'meta' + (o.none ? ' none' : '') }, o.meta))); });
  if (!opts.length) sEl.append(h('div', { class: 'grp' }, 'Nothing matches. Try a city, a country, or a date such as 2019-07-04.'));
  sEl.hidden = false; qEl.setAttribute('aria-expanded', 'true');
}
function pick(i) { const o = opts[i]; if (!o) return; sEl.hidden = true; qEl.setAttribute('aria-expanded', 'false'); qEl.value = ''; qEl.blur(); go(o.to); }
function moveCursor(d) { if (!opts.length) return; cursor = (cursor + d + opts.length) % opts.length; sEl.querySelectorAll('.opt').forEach((n, i) => { n.setAttribute('aria-selected', String(i === cursor)); if (i === cursor) { n.scrollIntoView({ block: 'nearest' }); qEl.setAttribute('aria-activedescendant', n.id); } }); }
qEl.addEventListener('input', showSugg); qEl.addEventListener('focus', () => { if (qEl.value.trim()) showSugg(); });
qEl.addEventListener('blur', () => { sEl.hidden = true; qEl.setAttribute('aria-expanded', 'false'); });
qEl.addEventListener('keydown', (e) => { if (e.key === 'ArrowDown') { e.preventDefault(); moveCursor(1); } else if (e.key === 'ArrowUp') { e.preventDefault(); moveCursor(-1); } else if (e.key === 'Enter') { e.preventDefault(); pick(cursor); } else if (e.key === 'Escape') { qEl.value = ''; showSugg(); } });
document.addEventListener('keydown', (e) => {
  if (e.target === qEl || e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === '/') { e.preventDefault(); qEl.focus(); } else if (e.key === 'Escape' && picking) stopPicking();
  else if (ST.day && (e.key === 'ArrowLeft' || e.key === 'ArrowRight') && e.target.tagName !== 'INPUT') { const d = fromIso(ST.day) + (e.key === 'ArrowLeft' ? -1 : 1); if (d >= DAY0 && d < DAYN) go({ day: iso(d) }); }
});
document.querySelectorAll('.units button').forEach((b) => { b.setAttribute('aria-pressed', String(b.dataset.unit === UNIT)); b.addEventListener('click', () => { UNIT = b.dataset.unit; store.set('unit', UNIT); document.querySelectorAll('.units button').forEach((x) => x.setAttribute('aria-pressed', String(x === b))); render(); }); });
$('#sampleTag').hidden = !D.meta.sample;
$('#span').textContent = fmtMonYear(DAY0) + ' \u2013 ' + fmtMonYear(DAYN - 1) + ' \u00b7 ' + num(dayHas.reduce((n, v) => n + (v ? 1 : 0), 0)) + ' days on record';
addEventListener('hashchange', render);
addEventListener('error', (e) => console.error('Timeline Atlas:', e.message));
render();
window.__atlas = { D, C, P, V, T, labs, visited, trips, ask, askCity, suggest, cal, map, go, ready: true };
})().catch((err) => { const p = document.getElementById('panel'); p.textContent = 'Timeline Atlas hit an error: ' + (err && err.stack || err); console.error(err); });
