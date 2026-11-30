#!/usr/bin/env python3
"""Build Timeline Atlas: one self-contained web page for a Google Maps Timeline export.

    python3 build.py                              your export if data/ holds one, else the sample
    python3 build.py --sample                     the sample: a made-up traveller (see make_sample.py)
    python3 build.py path/to/export.json [out.html]

Your export goes in data/ (Timeline.json from Android, location-history.json
from an iPhone). The page is written beside this file: timeline-atlas.html for
your own data, sample-atlas.html for the sample. Standard library only.

What it does
  1. Reads the export. A file that was cut off mid-download still works: every
     whole record before the cut is used.
  2. Works out which city every visited place and every route point is in:
       - in the US, the Census Bureau place boundary that contains the point
       - elsewhere (and outside any US city limits), the closest GeoNames town,
         with big cities reaching further than small ones
  3. Packs the result, a world gazetteer for search, country outlines, Leaflet
     and the fonts into src/app.html and writes one HTML file.

The first run downloads public reference data into geo/ (about 40 MB to fetch,
90 MB on disk). Nothing is ever uploaded: your export is only read from disk.
  cities500.txt, admin1CodesASCII.txt, countryInfo.txt   GeoNames, CC BY 4.0
  census/cb_2024_us_place_500k.{shp,dbf}                 US Census Bureau, public domain
  countries-50m.json                                     Natural Earth, via world-atlas
"""
import base64
import collections
import datetime
import glob
import gzip
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import unicodedata
import urllib.request
import zipfile

import repair_export

HERE = os.path.dirname(os.path.abspath(__file__))
GEO = os.path.join(HERE, 'geo')
VENDOR = os.path.join(HERE, 'vendor')
PAGE = os.path.join(HERE, 'src')
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
FLAGS = set(a for a in sys.argv[1:] if a.startswith('--'))
if FLAGS - {'--sample'} or len(ARGS) > 2:
    print(__doc__.strip())
    sys.exit(0 if '--help' in FLAGS else 2)

# A city's reach grows with its population: r = sqrt(R0^2 + pop / (pi * RHO)) km.
RHO = 3000.0   # people per square km assumed inside a city
R0 = 2.0       # every town reaches at least this far, in km
NEAR_CELL = 0.25   # degrees; small towns are kept for search only near where you have been

T0 = time.time()
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, 'reconfigure'):
        stream.reconfigure(errors='replace')        # a console that cannot print a city's name should not stop the build


def log(*a):
    print('[%5.1fs]' % (time.time() - T0), *a, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- which export

def own_export():
    folder = os.path.join(HERE, 'data')
    for name in ('Timeline.json', 'location-history.json'):
        if os.path.isfile(os.path.join(folder, name)):
            return os.path.join(folder, name)
    found = sorted(glob.glob(os.path.join(folder, '*.json')))
    if len(found) > 1:
        raise SystemExit('data/ holds several JSON files. Say which one: python3 build.py data/<file>')
    return found[0] if found else None


def sample_export():
    import make_sample
    path = os.path.join(HERE, 'sample', 'Timeline.json')
    if not os.path.isfile(path) or os.path.getmtime(path) < os.path.getmtime(make_sample.__file__):
        make_sample.write(path)
        log('wrote the sample export, a made-up traveller:', path)
    return path


if ARGS:
    SRC = os.path.expanduser(ARGS[0])
    if not os.path.isfile(SRC):
        raise SystemExit('No file at %s' % SRC)
elif '--sample' in FLAGS:
    SRC = sample_export()
else:
    SRC = own_export()
    if SRC is None:
        log('No export in data/: building the sample instead. Put your own at data/Timeline.json and run this again.')
        SRC = sample_export()


# ---------------------------------------------------------------- public reference data, fetched once

SOURCES = [     # file under geo/, where it comes from, what to take out of a zip, whether the build needs it
    ('cities500.txt', 'https://download.geonames.org/export/dump/cities500.zip', ['cities500.txt'], True),
    ('admin1CodesASCII.txt', 'https://download.geonames.org/export/dump/admin1CodesASCII.txt', None, True),
    ('countryInfo.txt', 'https://download.geonames.org/export/dump/countryInfo.txt', None, True),
    ('countries-50m.json', 'https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/countries-50m.json', None, True),
    ('census/cb_2024_us_place_500k.shp', 'https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_place_500k.zip',
     ['cb_2024_us_place_500k.shp', 'cb_2024_us_place_500k.dbf'], False),
]


def download(url, dest):
    part = dest + '.part'
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'timeline-atlas build'})
        with urllib.request.urlopen(req, timeout=120) as r, open(part, 'wb') as f:
            shutil.copyfileobj(r, f, 1 << 20)
    except Exception as err:                    # most often a Python without a certificate store
        if not shutil.which('curl'):
            raise
        log('   Python could not fetch it (%s). Trying curl.' % err)
        subprocess.run(['curl', '-fsSL', '--retry', '2', '-o', part, url], check=True)
    os.replace(part, dest)


def fetch_reference_data():
    missing = [x for x in SOURCES if not os.path.isfile(os.path.join(GEO, x[0]))]
    if not missing:
        return
    log('Fetching public reference data into geo/ (once; about 40 MB). Nothing is uploaded.')
    for name, url, members, needed in missing:
        dest = os.path.join(GEO, name)
        folder = os.path.dirname(dest)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        try:
            if members:
                download(url, dest + '.zip')
                with zipfile.ZipFile(dest + '.zip') as z:
                    for m in reversed(members):         # the file that marks "done" lands last
                        with z.open(m) as src, open(os.path.join(folder, m + '.part'), 'wb') as out:
                            shutil.copyfileobj(src, out, 1 << 20)
                        os.replace(os.path.join(folder, m + '.part'), os.path.join(folder, m))
                os.remove(dest + '.zip')
            else:
                download(url, dest)
            log('   got', name)
        except Exception as err:
            if needed:
                raise SystemExit('Could not fetch %s (%s).\nDownload it yourself%s and put it at %s' % (
                    url, err, ', unzip it' if members else '', dest))
            log('   could not fetch %s (%s). US places will be named by the closest town, not by city limits.' % (name, err))


# ---------------------------------------------------------------- the export

def load_export(path):
    """(segments, 'complete' or 'cut', where the cut fell, whether this is the made-up sample)."""
    try:
        raw, text = repair_export.read(path)
        fix = repair_export.repair(text)
    except repair_export.NotCut as why:
        raise SystemExit('Cannot read %s: %s.' % (path, why))
    cut_in = ''
    if fix:
        text = text[:fix['keep']] + fix['closers']
        last = fix['sections'][-1] if fix['sections'] else ('', None, '')
        cut_in = 'segments' if last[0] in ('semanticSegments', '(list)') and last[2] != 'whole' else 'later'
    doc = json.loads(text)
    if isinstance(doc, list):                   # the iPhone export is one bare list
        return doc, 'cut' if fix else 'complete', cut_in, False
    if not isinstance(doc, dict) or not isinstance(doc.get('semanticSegments'), list):
        raise SystemExit('%s does not look like a Google Maps Timeline export: it has no "semanticSegments".\n'
                         'Older Google Takeout files (Records.json, Semantic Location History) are a different format.' % path)
    return doc['semanticSegments'], 'cut' if fix else 'complete', cut_in, 'syntheticData' in doc


def parse_ll(s):
    a, b = s.replace('geo:', '').replace('\u00b0', '').split(',')
    return float(a), float(b)


def parse_time(s):
    if s.endswith('Z'):
        s = s[:-1] + '+00:00'
    dt = datetime.datetime.fromisoformat(s)
    off = dt.utcoffset()
    return dt.timestamp(), int(off.total_seconds() // 60) if off is not None else 0


def hav(lat1, lng1, lat2, lng2):
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    x = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(x))


def norm(s):
    s = unicodedata.normalize('NFD', s)
    return ''.join(ch for ch in s if unicodedata.category(ch) != 'Mn').lower().strip()


def label(s):
    """Android writes IN_PASSENGER_VEHICLE and HOME; the iPhone writes "in passenger vehicle" and "Home"."""
    return re.sub(r'[\s-]+', '_', str(s or '').strip()).upper()


def whole(x, default=0):
    try:
        return int(round(float(x)))             # the iPhone export writes numbers as text
    except (TypeError, ValueError):
        return default


PLACE_KIND = {'HOME': 1, 'WORK': 2, 'INFERRED_HOME': 3, 'INFERRED_WORK': 4, 'SEARCHED_ADDRESS': 5}
KIND_RANK = {0: 9, 1: 0, 2: 1, 3: 2, 4: 3, 5: 4}

log('reading', SRC)
segments, status, cut_in, SAMPLE = load_export(SRC)
log('segments', len(segments), 'status', status + (' (the cut fell in the %s)' % ('visits and routes' if cut_in == 'segments' else 'sections after them') if cut_in else ''))
OUT = os.path.expanduser(ARGS[1]) if len(ARGS) > 1 else os.path.join(HERE, 'sample-atlas.html' if SAMPLE else 'timeline-atlas.html')

place_ix = {}
place_ll = []          # Counter of latLng strings per place
place_pid = []
place_kind = []
visits = []            # (start_min, end_min, place, level, offset_min)
acts = []              # (start_min, end_min, type, meters, lat1, lng1, lat2, lng2, offset_min)
path = []              # (t_min, lat, lng)
act_types = []
act_type_ix = {}

for seg in segments:
    if not isinstance(seg, dict) or 'startTime' not in seg or 'endTime' not in seg:
        continue
    try:
        t0, iso0 = parse_time(seg['startTime'])
        t1, iso1 = parse_time(seg['endTime'])
    except (TypeError, ValueError):
        continue
    off = whole(seg.get('startTimeTimezoneUtcOffsetMinutes'), iso0)
    m0 = int(round(t0 / 60))
    m1 = max(m0, int(round(t1 / 60)))
    if 'visit' in seg:
        v = seg['visit']
        tc = v.get('topCandidate') or {}
        loc = (tc.get('placeLocation') or {})
        ll = loc.get('latLng') if isinstance(loc, dict) else loc
        try:
            parse_ll(ll)
        except (AttributeError, TypeError, ValueError):
            continue
        pid = tc.get('placeId') or tc.get('placeID') or ('@' + ll)
        k = place_ix.get(pid)
        if k is None:
            k = place_ix[pid] = len(place_pid)
            place_pid.append(pid)
            place_ll.append(collections.Counter())
            place_kind.append(0)
        place_ll[k][ll] += 1
        kind = PLACE_KIND.get(label(tc.get('semanticType')), 0)
        if KIND_RANK[kind] < KIND_RANK[place_kind[k]]:
            place_kind[k] = kind
        visits.append((m0, m1, k, 1 if whole(v.get('hierarchyLevel')) else 0, off))
    elif 'activity' in seg:
        a = seg['activity']
        try:
            la1, lo1 = parse_ll(a['start']['latLng'] if isinstance(a['start'], dict) else a['start'])
            la2, lo2 = parse_ll(a['end']['latLng'] if isinstance(a['end'], dict) else a['end'])
        except (AttributeError, KeyError, ValueError, TypeError):
            continue
        typ = label((a.get('topCandidate') or {}).get('type')) or 'UNKNOWN_ACTIVITY_TYPE'
        ti = act_type_ix.get(typ)
        if ti is None:
            ti = act_type_ix[typ] = len(act_types)
            act_types.append(typ)
        acts.append((m0, m1, ti, whole(a.get('distanceMeters')), la1, lo1, la2, lo2, off))
    elif 'timelinePath' in seg:
        for p in seg['timelinePath']:
            try:
                la, lo = parse_ll(p['point'])
                if 'time' in p:
                    tp = parse_time(p['time'])[0]
                else:
                    tp = t0 + 60 * float(p.get('durationMinutesOffsetFromStartTime') or 0)
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
            path.append((int(round(tp / 60)), la, lo))

visits.sort(key=lambda r: (r[0], r[3]))
acts.sort(key=lambda r: r[0])
path.sort(key=lambda r: r[0])
dedup = []
for p in path:
    if not dedup or p != dedup[-1]:
        dedup.append(p)
path = dedup
places = [parse_ll(c.most_common(1)[0][0]) for c in place_ll]
log('places', len(places), 'visits', len(visits), 'activities', len(acts), 'path points', len(path))
if not visits:
    raise SystemExit('No visits found in %s. Is Timeline switched on in Google Maps on the phone it came from?' % SRC)
fetch_reference_data()

# ---------------------------------------------------------------- GeoNames

EXCLUDE_LABEL = {'PPLX', 'PPLH', 'PPLQ', 'PPLW', 'PPLCH'}
DROP = {'PPLH', 'PPLQ', 'PPLW', 'PPLCH'}


class City(object):
    __slots__ = ('gid', 'name', 'ascii', 'alts', 'lat', 'lng', 'fc', 'cc', 'a1', 'pop')


cities = []
for line in open(os.path.join(GEO, 'cities500.txt'), encoding='utf-8'):
    f = line.rstrip('\n').split('\t')
    if f[7] in DROP:
        continue
    c = City()
    c.gid = int(f[0]); c.name = f[1]; c.ascii = f[2]; c.alts = f[3]
    c.lat = float(f[4]); c.lng = float(f[5]); c.fc = f[7]; c.cc = f[8]; c.a1 = f[10]
    c.pop = int(f[14] or 0)
    cities.append(c)
log('gazetteer', len(cities))

GC = 0.5


def reach(pop):
    return math.sqrt(R0 * R0 + pop / (math.pi * RHO))


# GeoNames lists many suburbs as places of their own. A small place whose centre lies inside the footprint of a
# city at least ten times its size, in the same country, is treated as a neighbourhood of that city. Not in the
# US: there the Census boundaries decide.
suburb = set()
if os.environ.get('NO_SUBURB_RULE') != '1':
    abroad = collections.defaultdict(list)
    for i, c in enumerate(cities):
        if c.cc != 'US' and c.fc not in EXCLUDE_LABEL:
            abroad[(math.floor(c.lat / GC), math.floor(c.lng / GC))].append(i)
    for cell in list(abroad):
        for i in abroad[cell]:
            c = cities[i]
            if c.pop < 50000:
                continue
            r = reach(c.pop)
            dy = int(r / 111.0 / GC) + 1
            dx = int(r / (111.0 * max(0.2, math.cos(math.radians(c.lat)))) / GC) + 1
            for gy in range(cell[0] - dy, cell[0] + dy + 1):
                for gx in range(cell[1] - dx, cell[1] + dx + 1):
                    for j in abroad.get((gy, gx), ()):
                        o = cities[j]
                        if j != i and o.cc == c.cc and c.pop >= 10 * max(o.pop, 1) and hav(c.lat, c.lng, o.lat, o.lng) <= r:
                            suburb.add(j)
    del abroad
log('suburbs folded into their city:', len(suburb))

cgrid = collections.defaultdict(list)
xgrid = collections.defaultdict(list)   # neighbourhoods: never a label on their own
for i, c in enumerate(cities):
    if c.fc not in EXCLUDE_LABEL and i not in suburb:
        cgrid[(math.floor(c.lat / GC), math.floor(c.lng / GC))].append(i)
    elif c.fc == 'PPLX':
        xgrid[(math.floor(c.lat / GC), math.floor(c.lng / GC))].append(i)


def nearest(lat, lng):
    """(weighted best, plain best, best big city), each (score_or_km, city index, km); the last may be None."""
    gy = math.floor(lat / GC)
    gx = math.floor(lng / GC)
    span = 3 if abs(lat) < 55 else 6
    bw = bp = bb = None
    for dy in (-2, -1, 0, 1, 2):
        for dx in range(-span, span + 1):
            for i in cgrid.get((gy + dy, gx + dx), ()):
                c = cities[i]
                d = hav(lat, lng, c.lat, c.lng)
                if d > 120:
                    continue
                s = d / reach(c.pop)
                if bw is None or s < bw[0]:
                    bw = (s, i, d)
                if bp is None or d < bp[0]:
                    bp = (d, i, d)
                if c.pop >= 100000 and (bb is None or s < bb[0]):
                    bb = (s, i, d)
    if bp is None:   # nothing within 120 km: fall back to the closest city anywhere
        best = None
        for i, c in enumerate(cities):
            if c.fc in EXCLUDE_LABEL or i in suburb:
                continue
            d = hav(lat, lng, c.lat, c.lng)
            if best is None or d < best[0]:
                best = (d, i, d)
        bp = best
        bw = (best[0] / reach(cities[best[1]].pop), best[1], best[0])
    return bw, bp, bb


# ---------------------------------------------------------------- US Census place boundaries

class Places(object):
    """Polygon records of a shapefile, read on demand, with a point-in-polygon test."""

    BAND = 0.004

    def __init__(self, shp_path, dbf_path):
        self.buf = open(shp_path, 'rb').read()
        self.recs = []      # (offset of record content, xmin, ymin, xmax, ymax)
        pos = 100
        n = len(self.buf)
        while pos + 8 <= n:
            _, clen = struct.unpack_from('>ii', self.buf, pos)
            body = pos + 8
            stype = struct.unpack_from('<i', self.buf, body)[0]
            if stype in (5, 15, 25):
                xmin, ymin, xmax, ymax = struct.unpack_from('<4d', self.buf, body + 4)
                self.recs.append((body, xmin, ymin, xmax, ymax))
            else:
                self.recs.append(None)
            pos = body + clen * 2
        self.grid = collections.defaultdict(list)
        for ri, r in enumerate(self.recs):
            if r is None:
                continue
            for gy in range(math.floor(r[2] / 0.25), math.floor(r[4] / 0.25) + 1):
                for gx in range(math.floor(r[1] / 0.25), math.floor(r[3] / 0.25) + 1):
                    self.grid[(gy, gx)].append(ri)
        self.bands = {}
        self.attrs = self._read_dbf(dbf_path)

    @staticmethod
    def _read_dbf(dbf_path):
        b = open(dbf_path, 'rb').read()
        nrec, hlen, rlen = struct.unpack_from('<IHH', b, 4)
        fields = []
        pos = 32
        while b[pos] != 0x0D:
            name = b[pos:pos + 11].split(b'\x00')[0].decode('ascii')
            fields.append((name, b[pos + 16]))
            pos += 32
        out = []
        for i in range(nrec):
            p = hlen + i * rlen + 1
            row = {}
            for name, flen in fields:
                if name in ('NAME', 'STUSPS', 'GEOID', 'NAMELSAD'):
                    row[name] = b[p:p + flen].decode('utf-8', 'replace').strip()
                p += flen
            out.append(row)
        return out

    def _edges(self, ri):
        bands = self.bands.get(ri)
        if bands is not None:
            return bands
        body = self.recs[ri][0]
        nparts, npts = struct.unpack_from('<ii', self.buf, body + 36)
        parts = struct.unpack_from('<%di' % nparts, self.buf, body + 44)
        pts = struct.unpack_from('<%dd' % (npts * 2), self.buf, body + 44 + 4 * nparts)
        bands = collections.defaultdict(list)
        B = self.BAND
        for k in range(nparts):
            a = parts[k]
            b = parts[k + 1] if k + 1 < nparts else npts
            for j in range(a, b - 1):
                x1 = pts[2 * j]; y1 = pts[2 * j + 1]; x2 = pts[2 * j + 2]; y2 = pts[2 * j + 3]
                if y1 == y2:
                    continue
                lo = math.floor(min(y1, y2) / B)
                hi = math.floor(max(y1, y2) / B)
                e = (x1, y1, x2, y2)
                for bb in range(lo, hi + 1):
                    bands[bb].append(e)
        self.bands[ri] = bands
        return bands

    def contains(self, ri, lat, lng):
        r = self.recs[ri]
        if not (r[1] <= lng <= r[3] and r[2] <= lat <= r[4]):
            return False
        inside = False
        for x1, y1, x2, y2 in self._edges(ri).get(math.floor(lat / self.BAND), ()):
            if (y1 > lat) != (y2 > lat) and lng < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                inside = not inside
        return inside

    def find(self, lat, lng):
        for ri in self.grid.get((math.floor(lat / 0.25), math.floor(lng / 0.25)), ()):
            if self.contains(ri, lat, lng):
                return ri
        return None

    def center(self, ri):
        r = self.recs[ri]
        return (r[2] + r[4]) / 2, (r[1] + r[3]) / 2


census = None
shp = sorted(glob.glob(os.path.join(GEO, 'census', '*place*.shp')))
if shp:
    census = Places(shp[-1], shp[-1][:-4] + '.dbf')
    log('census places', len(census.recs))
else:
    log('no Census boundaries found: US places fall back to the closest town')


def norm_place(s):
    s = norm(s)
    s = re.sub(r'\(.*?\)', ' ', s)
    s = re.sub(r"[.'`\u2019]", '', s)
    s = re.sub(r'[^a-z0-9]+', ' ', s).strip()
    s = re.sub(r'^(saint|sainte) ', 'st ', s)
    s = re.sub(r' (city|town|village|borough|cdp|municipality)$', '', s)
    return s


census_city = {}


def city_for_census(ri):
    """The gazetteer entry that stands for a Census place; made up if GeoNames has none."""
    if ri in census_city:
        return census_city[ri]
    r = census.recs[ri]
    at = census.attrs[ri]
    want = norm_place(at['NAME'])
    inside = []
    for gy in range(math.floor(r[2] / GC), math.floor(r[4] / GC) + 1):
        for gx in range(math.floor(r[1] / GC), math.floor(r[3] / GC) + 1):
            for i in cgrid.get((gy, gx), ()):
                c = cities[i]
                if c.cc == 'US' and census.contains(ri, c.lat, c.lng):
                    inside.append(i)
    def named(i):
        return norm_place(cities[i].name) == want or norm_place(cities[i].ascii) == want

    def nearby(grid):
        clat, clng = census.center(ri)
        best = None
        gy0 = math.floor(clat / GC); gx0 = math.floor(clng / GC)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                for i in grid.get((gy0 + dy, gx0 + dx), ()):
                    c = cities[i]
                    if c.cc != 'US' or c.a1 != at['STUSPS'] or not named(i):
                        continue
                    d = hav(clat, clng, c.lat, c.lng)
                    if d <= 30 and (best is None or d < best[0]):
                        best = (d, i)
        return best[1] if best else None

    same = [i for i in inside if named(i)]
    pick = None
    if same:
        pick = max(same, key=lambda i: cities[i].pop)
    if pick is None:
        pick = nearby(cgrid)
    if pick is None:
        pick = nearby(xgrid)        # GeoNames files some incorporated cities as neighbourhoods of a bigger one
    if pick is None and inside:
        big = max(inside, key=lambda i: cities[i].pop)
        shared = set(norm_place(cities[big].name).split()) & set(want.split())
        if cities[big].pop >= 5000 or shared:
            pick = big              # a consolidated city-county: the big city inside it stands for it
    if pick is None:
        c = City()
        c.gid = -int(at['GEOID'])
        c.name = at['NAME']; c.ascii = norm(at['NAME']); c.alts = ''
        c.lat, c.lng = census.center(ri)
        c.fc = 'PPL'; c.cc = 'US'; c.a1 = at['STUSPS']; c.pop = 0
        pick = len(cities)
        cities.append(c)
    census_city[ri] = pick
    return pick


# ---------------------------------------------------------------- which city is a point in

def locate(lat, lng):
    """(city index, km to its centre, sure) -- sure: 2 inside a boundary, 1 within the city's reach, 0 just the closest."""
    if census is not None:
        ri = census.find(lat, lng)
        if ri is not None:
            ci = city_for_census(ri)
            return ci, hav(lat, lng, cities[ci].lat, cities[ci].lng), 2
    bw, bp, bb = nearest(lat, lng)
    if census is not None and cities[bp[1]].cc == 'US':
        # US, but outside every incorporated place: the closest town, without the big-city pull
        c = cities[bp[1]]
        return bp[1], bp[2], 1 if bp[2] <= min(reach(c.pop), 4.0) else 0
    if bw[0] <= 1.0:
        return bw[1], bw[2], 1
    if bb is not None and bb[0] <= 2.5 and cities[bp[1]].pop < 5000:
        return bb[1], bb[2], 1  # a big city's outskirts (airports are here) with only a hamlet nearer: name the city
    return bp[1], bp[2], 0      # beyond any city's reach: just the closest town


place_city = []
for la, lo in places:
    place_city.append(locate(la, lo))
log('places located:', collections.Counter(k for _, _, k in place_city))

cache = {}
path_city = []
for t, la, lo in path:
    key = (round(la, 4), round(lo, 4))
    r = cache.get(key)
    if r is None:
        ci, d, sure = locate(key[0], key[1])
        r = cache[key] = ci if sure else -1
    path_city.append(r)
log('path points located; in a city:', sum(1 for c in path_city if c >= 0), 'distinct cells', len(cache))

# ---------------------------------------------------------------- gazetteer subset for the page

near = set()
for la, lo in places:
    near.add((math.floor(la / NEAR_CELL), math.floor(lo / NEAR_CELL)))
for t, la, lo in path:
    near.add((math.floor(la / NEAR_CELL), math.floor(lo / NEAR_CELL)))
near_wide = set()
for gy, gx in near:
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            near_wide.add((gy + dy, gx + dx))

used = set(ci for ci, _, _ in place_city) | set(c for c in path_city if c >= 0)
keep = []
for i, c in enumerate(cities):
    if (i in used or c.pop >= 15000 or c.fc in ('PPLC', 'PPLA')
            or (math.floor(c.lat / NEAR_CELL), math.floor(c.lng / NEAR_CELL)) in near_wide):
        keep.append(i)
keep.sort(key=lambda i: (-cities[i].pop, cities[i].name))
remap = {old: new for new, old in enumerate(keep)}
log('gazetteer kept', len(keep), 'of', len(cities), '; cities you were in or through:', len(used))


def alt_names(c):
    if not c.alts:
        return ''
    seen = {norm(c.name), norm(c.ascii)}
    out = []
    for a in c.alts.split(','):
        a = a.strip()
        if not (2 <= len(a) <= 28) or any(ch.isdigit() for ch in a) or '/' in a or 'http' in a:
            continue
        if any(ord(ch) > 0x24F for ch in a):
            continue
        if len(a) <= 4 and a.isupper():
            continue
        n = norm(a)
        if n in seen:
            continue
        seen.add(n)
        out.append(n)
        if len(out) >= 40:
            break
    return '|'.join(out)


admin1 = {}
for line in open(os.path.join(GEO, 'admin1CodesASCII.txt'), encoding='utf-8'):
    f = line.rstrip('\n').split('\t')
    admin1[f[0]] = f[1]
countries = {}
for line in open(os.path.join(GEO, 'countryInfo.txt'), encoding='utf-8'):
    if line.startswith('#'):
        continue
    f = line.rstrip('\n').split('\t')
    if len(f) > 4:
        countries[f[0]] = f[4]

gz_cities = {'id': [], 'name': [], 'alt': [], 'cc': [], 'a1': [], 'lat': [], 'lng': [], 'pop': [], 'x': []}
a1_used = {}
for i in keep:
    c = cities[i]
    gz_cities['id'].append(c.gid)
    gz_cities['name'].append(c.name)
    gz_cities['alt'].append(alt_names(c) if (c.pop >= 100000 or i in used) else '')
    gz_cities['cc'].append(c.cc)
    gz_cities['a1'].append(c.a1)
    gz_cities['lat'].append(int(round(c.lat * 1e4)))
    gz_cities['lng'].append(int(round(c.lng * 1e4)))
    gz_cities['pop'].append(c.pop)
    gz_cities['x'].append(1 if ((c.fc == 'PPLX' or i in suburb) and i not in used) else 0)
    k = c.cc + '.' + c.a1
    if k in admin1:
        a1_used[k] = admin1[k]

# ---------------------------------------------------------------- pack


def delta(xs):
    out = []
    prev = 0
    for x in xs:
        out.append(x - prev)
        prev = x
    return out


st = os.stat(SRC)
data = {
    'v': 1,
    'meta': {
        'source': os.path.basename(SRC),
        'sourceBytes': st.st_size,
        'sourceModified': int(st.st_mtime),
        'status': status,
        'cutIn': cut_in,
        'sample': SAMPLE,
        'built': int(time.time()),
        'censusBoundaries': census is not None,
        'reach': {'rho': RHO, 'r0': R0},
    },
    'places': {
        'lat': [int(round(la * 1e6)) for la, lo in places],
        'lng': [int(round(lo * 1e6)) for la, lo in places],
        'pid': [p if not p.startswith(('@', 'SAMPLE')) else '' for p in place_pid],     # only real Google place IDs
        'kind': place_kind,
        'city': [remap[ci] for ci, _, _ in place_city],
        'sure': [k for _, _, k in place_city],
        'km': [int(round(d * 10)) for _, d, _ in place_city],
    },
    'visits': {
        's': delta([v[0] for v in visits]),
        'd': [v[1] - v[0] for v in visits],
        'p': [v[2] for v in visits],
        'lvl': [v[3] for v in visits],
        'off': [v[4] for v in visits],
    },
    'actTypes': act_types,
    'acts': {
        's': delta([a[0] for a in acts]),
        'd': [a[1] - a[0] for a in acts],
        'type': [a[2] for a in acts],
        'm': [a[3] for a in acts],
        'lat1': [int(round(a[4] * 1e5)) for a in acts],
        'lng1': [int(round(a[5] * 1e5)) for a in acts],
        'lat2': [int(round(a[6] * 1e5)) for a in acts],
        'lng2': [int(round(a[7] * 1e5)) for a in acts],
        'off': [a[8] for a in acts],
    },
    'path': {
        't': delta([p[0] for p in path]),
        'lat': delta([int(round(p[1] * 1e5)) for p in path]),
        'lng': delta([int(round(p[2] * 1e5)) for p in path]),
        'city': [remap[c] if c >= 0 else -1 for c in path_city],
    },
    'cities': gz_cities,
    'admin1': a1_used,
    'countries': countries,
    'world': json.load(open(os.path.join(GEO, 'countries-50m.json'), encoding='utf-8')),
}
blob = json.dumps(data, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
packed = base64.b64encode(gzip.compress(blob, 9)).decode('ascii')
log('data: %.1f MB json, %.1f MB packed' % (len(blob) / 1e6, len(packed) / 1e6))

# ---------------------------------------------------------------- assemble the page

# vendor/fonts.css is Google Fonts' own stylesheet; the woff2 files beside it were fetched from it.
WANT_FONTS = {'Fraunces': ('latin', 'latin-ext'), 'IBM Plex Sans': ('latin', 'latin-ext'), 'IBM Plex Mono': ('latin',)}
font_css = []
font_seen = {}
css_src = open(os.path.join(VENDOR, 'fonts.css'), encoding='utf-8').read()
for subset, body in re.findall(r'/\* ([a-z\-]+) \*/\s*@font-face \{(.*?)\}', css_src, re.S):
    fam = re.search(r"font-family: '([^']+)'", body).group(1)
    if subset not in WANT_FONTS.get(fam, ()):
        continue
    weight = re.search(r'font-weight: ([^;]+);', body).group(1).strip()
    url = re.search(r'url\((https[^)]+)\)', body).group(1)
    urange = re.search(r'unicode-range: ([^;]+);', body).group(1).strip()
    fn = os.path.join(VENDOR, re.sub(r'\W+', '', fam) + '-' + subset + '-' + url.rsplit('/', 1)[1][-12:])
    if not os.path.exists(fn):
        log('font missing:', fn)
        continue
    key = (fam, fn)
    if key in font_seen:
        font_seen[key][1].append(weight)
        continue
    font_seen[key] = (urange, [weight])
for (fam, fn), (urange, weights) in font_seen.items():
    nums = sorted(int(w) for ws in weights for w in ws.split())
    weight = str(nums[0]) if nums[0] == nums[-1] else '%d %d' % (nums[0], nums[-1])
    b64 = base64.b64encode(open(fn, 'rb').read()).decode('ascii')
    font_css.append("@font-face{font-family:'%s';font-style:normal;font-weight:%s;font-display:swap;"
                    "src:url(data:font/woff2;base64,%s) format('woff2');unicode-range:%s}" % (fam, weight, b64, urange))
log('fonts embedded:', len(font_css))

html = open(os.path.join(PAGE, 'app.html'), encoding='utf-8').read()
parts = {
    '/*@@FONTS@@*/': '\n'.join(font_css),
    '/*@@LEAFLET_CSS@@*/': open(os.path.join(VENDOR, 'leaflet.css'), encoding='utf-8').read(),
    '/*@@LEAFLET_JS@@*/': open(os.path.join(VENDOR, 'leaflet.js'), encoding='utf-8').read(),
    '/*@@APP_CSS@@*/': open(os.path.join(PAGE, 'app.css'), encoding='utf-8').read(),
    '/*@@APP_JS@@*/': '\n'.join(open(p, encoding='utf-8').read() for p in sorted(glob.glob(os.path.join(PAGE, 'app-*.js')))),
    '@@DATA@@': packed,
}
for k, v in parts.items():
    if k not in html:
        raise SystemExit('src/app.html is missing the %s marker' % k)
    html = html.replace(k, v)
open(OUT, 'w', encoding='utf-8').write(html)
log('wrote %s (%.1f MB)' % (OUT, os.path.getsize(OUT) / 1e6))

# ---------------------------------------------------------------- a summary to eyeball
days = collections.defaultdict(set)
for s, e, p, lvl, off in visits:
    if lvl:
        continue
    d = (s + off) // 1440
    while d <= (max(s, e - 1) + off) // 1440:
        days[place_city[p][0]].add(d)
        d += 1
top = sorted(days, key=lambda i: -len(days[i]))[:int(os.environ.get('TOP', '8'))]
for i in top:
    c = cities[i]
    print('%6d days  %s, %s' % (len(days[i]), c.name, countries.get(c.cc, c.cc)))
print('Open %s in a browser.' % OUT)
