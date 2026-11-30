#!/usr/bin/env python3
"""Check that nothing personal is about to be published from this checkout.

    python3 tools/privacy_check.py              the files git tracks or has staged
    python3 tools/privacy_check.py --history    every file in every commit as well

Timeline Atlas works on location history, so a fork is one careless `git add`
away from publishing somebody's life. Run this before you push. It fails when a
file git knows about:

  - sits where location data lives (data/, sample/, geo/), is a built page, or
    is named like an export;
  - is larger than 2 MB, or carries a long run of embedded data;
  - names this computer's user, home folder or host, or any home folder path;
  - contains, when data/ holds your export, a coordinate within 5 km of a place
    in it or one of its Google place IDs.

With your export present it also runs the sample generator and reports how
close the made-up traveller ever comes to a place of yours. That is a warning,
not a failure: you may simply live where the sample goes.

A program cannot read a picture. Tracked images are listed so you can look at
them: screenshots belong to the sample page, the one with the "Sample data" tag.

To run it on every push:  git config core.hooksPath tools/hooks
Standard library only.
"""
import getpass
import glob
import math
import os
import re
import socket
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HISTORY = '--history' in sys.argv[1:]
NEAR_KM = 5.0
BIG = 2 * 1024 * 1024
FORBIDDEN = [
    (re.compile(r'^(data|sample|geo)/'), 'is inside a folder that holds location or downloaded data'),
    (re.compile(r'^[^/]+\.html?$'), 'looks like a built page'),
    (re.compile(r'(^|/)(Timeline|location-history|Records)[^/]*\.json$', re.I), 'is named like a location export'),
    (re.compile(r'(^|/)\.DS_Store$'), 'is a Finder file'),
]
IMAGES = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.mp4', '.mov', '.webm')
PAIR = re.compile(r'(-?\d{1,3}\.\d{3,})\s*\u00b0?\s*[,;]\s*(-?\d{1,3}\.\d{3,})')

problems, warnings = [], []


def git(*args):
    return subprocess.run(('git', '-C', ROOT) + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def km(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    x = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(x))


class Mine(object):
    """The places in your own export, for "is this point near one of them"."""

    def __init__(self):
        self.cells, self.ids, self.files = {}, set(), sorted(glob.glob(os.path.join(ROOT, 'data', '*.json')))
        seen = set()
        for path in self.files:
            text = open(path, encoding='utf-8', errors='replace').read()
            for a, b in re.findall(r'(-?\d+\.\d+)\u00b0, (-?\d+\.\d+)\u00b0', text) + re.findall(r'geo:(-?\d+\.\d+),(-?\d+\.\d+)', text):
                p = (round(float(a), 3), round(float(b), 3))
                if p not in seen:
                    seen.add(p)
                    self.cells.setdefault((math.floor(p[0] * 10), math.floor(p[1] * 10)), []).append(p)
            self.ids.update(x for x in re.findall(r'"placeI[dD]"\s*:\s*"([^"]{12,})"', text) if not x.startswith('SAMPLE'))
        self.count = len(seen)

    def nearest(self, lat, lng, reach=3):
        """Distance in km to the closest of your places, looking about `reach` tenths of a degree around."""
        best = None
        gy, gx = math.floor(lat * 10), math.floor(lng * 10)
        wide = min(40, int(reach / max(0.05, math.cos(math.radians(lat)))) + 1)
        for dy in range(-reach, reach + 1):
            for dx in range(-wide, wide + 1):
                for p in self.cells.get((gy + dy, gx + dx), ()):
                    d = km((lat, lng), p)
                    if best is None or d < best:
                        best = d
        return best


def tracked():
    """(path, bytes) for everything git would publish: the index, plus the working copy of untracked-but-added files."""
    if git('rev-parse', '--is-inside-work-tree').returncode:
        sys.exit('%s is not a git checkout.' % ROOT)
    out = {}
    for path in git('ls-files', '-z').stdout.decode('utf-8', 'replace').split('\0'):
        if path:
            blob = git('show', ':' + path)
            out[(path, None)] = blob.stdout if blob.returncode == 0 else b''
    if HISTORY:
        listing = git('rev-list', '--all', '--objects').stdout.decode('utf-8', 'replace')
        for line in listing.splitlines():
            sha, _, path = line.partition(' ')
            if path and git('cat-file', '-t', sha).stdout.strip() == b'blob':
                out[(path, sha)] = git('cat-file', 'blob', sha).stdout
    return out


def main():
    files = tracked()
    mine = Mine()
    user, home, host = getpass.getuser(), os.path.expanduser('~'), socket.gethostname()
    names = [n for n in {user, home, host, host.split('.')[0]} if n and len(n) > 3]
    images = set()
    for (path, sha), data in sorted(files.items(), key=lambda kv: kv[0][0]):
        where = path + (' (commit object %s)' % sha[:8] if sha else '')
        for pattern, why in FORBIDDEN:
            if pattern.search(path):
                problems.append('%s %s' % (where, why))
        if len(data) > BIG:
            problems.append('%s is %.1f MB: too big to be source code' % (where, len(data) / 1e6))
        if path.lower().endswith(IMAGES):
            images.add(path)
            if not path.lower().endswith('.svg'):
                continue
        if b'\0' in data[:8192]:
            continue                                        # fonts and other binary files
        text = data.decode('utf-8', 'replace')
        if re.search(r'[A-Za-z0-9+/]{100000,}', text):
            problems.append('%s carries a long run of embedded data' % where)
        for name in names:
            if re.search(r'(?<![A-Za-z0-9])%s(?![A-Za-z0-9])' % re.escape(name), text):
                problems.append('%s mentions "%s", a name from this computer' % (where, name))
        for m in set(re.findall(r'(?:/Users/|/home/|[A-Z]:\\Users\\)[A-Za-z0-9._-]+', text)):
            if not re.search(r'(/Users/|/home/)(you|me|name|user|username)$', m):
                problems.append('%s contains a home folder path: %s' % (where, m))
        if not path.startswith('vendor/'):
            for m in set(re.findall(r'[\w.+-]+@[\w-]+\.[\w.-]+\w', text)):
                if not m.endswith(('.png', '.jpg', '.json')) and 'world-atlas@' not in m:
                    warnings.append('%s contains what looks like an e-mail address: %s' % (where, m))
        for token in set(re.findall(r'[A-Za-z0-9_-]{20,}', text)) & mine.ids:
            problems.append('%s contains a Google place ID from your export: %s...' % (where, token[:8]))
        if mine.count:
            hits = set()
            for a, b in PAIR.findall(text):
                for lat, lng in ((float(a), float(b)), (float(b), float(a))):
                    if abs(lat) <= 90 and abs(lng) <= 180:
                        d = mine.nearest(lat, lng)
                        if d is not None and d < NEAR_KM:
                            hits.add((a, b))
            if hits and path.endswith('make_sample.py'):
                warnings.append('%s: %d coordinate pairs in the sample tables are within %g km of a place of yours' % (where, len(hits), NEAR_KM))
            elif hits:
                problems.append('%s contains %d coordinate pairs within %g km of a place in your export (first: %s, %s)' % (
                    (where, len(hits), NEAR_KM) + sorted(hits)[0]))

    print('Checked %d files%s.' % (len(files), ' across all commits' if HISTORY else ''))
    who = set(git('log', '--all', '--format=%an <%ae>').stdout.decode('utf-8', 'replace').split('\n')) - {''}
    if who:
        print('Commits carry these names, which are public once pushed: %s' % '; '.join(sorted(who)))
    if mine.count:
        print('Compared against your export in data/ (%s distinct places and route points, %s place IDs).' % (
            format(mine.count, ','), format(len(mine.ids), ',')))
        sys.path.insert(0, ROOT)
        try:
            import make_sample
            doc = make_sample.generate()
            closest = None
            seen = set()
            for a, b in re.findall(r'(-?\d+\.\d+)\u00b0, (-?\d+\.\d+)\u00b0', str(doc)):
                p = (round(float(a), 2), round(float(b), 2))
                if p in seen:
                    continue
                seen.add(p)
                d = mine.nearest(p[0], p[1], reach=12)
                if d is not None and (closest is None or d < closest):
                    closest = d
            if closest is None:
                print('The sample traveller never comes within 100 km of a place of yours.')
            else:
                line = 'The closest the sample traveller comes to a place of yours is %.0f km.' % closest
                print(line)
                if closest < NEAR_KM:
                    warnings.append(line + ' Fine if you live where the sample goes; not fine if the sample was edited to follow you.')
        except Exception as err:                            # the check should not die on a broken generator
            warnings.append('Could not run make_sample.py to check the sample: %s' % err)
    else:
        print('No export in data/, so nothing was compared against your own places.')
    if images:
        print('Look at these yourself, a program cannot: %s' % ', '.join(sorted(images)))
    for w in warnings:
        print('WARNING  ' + w)
    for p in problems:
        print('PROBLEM  ' + p)
    print('RESULT: %s' % ('%d problem(s). Do not push.' % len(problems) if problems else 'nothing personal found.'))
    sys.exit(1 if problems else 0)


if __name__ == '__main__':
    main()
