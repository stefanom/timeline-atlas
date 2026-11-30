#!/usr/bin/env python3
"""Make a cut-off Google Maps Timeline export parse as ordinary JSON.

    python3 repair_export.py [path/to/export.json] [--check]

With no path it works on data/Timeline.json beside this file.

An export that was cut off on its way to you (a download or a copy that stopped
early) ends in the middle of a record, and JSON parsers reject the whole file.
This keeps every byte up to the end of the last whole record, drops the partial
record after it, and closes the file. Nothing before the cut is changed and
nothing is invented: a section the file never reached stays absent.

It only repairs a file that is cut off. A file that is whole but invalid for
another reason is reported and left alone. --check reports and writes nothing.
build.py reads cut-off files without this; use it when you want the file itself
to be valid, for other tools. Standard library only.
"""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


class NotCut(Exception):
    """The text is not valid JSON, and not because it stops early."""


def no_constants(name):
    raise ValueError('%s is not JSON' % name)   # Python would otherwise accept NaN and Infinity


def strict(s):
    return json.loads(s, parse_constant=no_constants)


def read(path):
    """The file as text. A cut can fall inside a multi-byte character: that last fragment is dropped."""
    raw = open(path, 'rb').read()
    try:
        return raw, raw.decode('utf-8')
    except UnicodeDecodeError as err:
        if err.start < len(raw) - 4:
            raise NotCut('it is not UTF-8 at byte %d' % err.start)
        return raw, raw[:err.start].decode('utf-8')


def repair(text):
    """How to make a cut-off export valid.

    Returns None when the text already parses. Otherwise a dict: 'keep' (how many characters survive),
    'closers' (what to append), 'sections' [(name, records or None, 'whole' | 'cut' | 'dropped')],
    'error' (what the parser said). Raises NotCut when the damage is something else.
    """
    try:
        strict(text)
        return None
    except ValueError as err:
        first_error = str(err)
    dec = json.JSONDecoder(parse_constant=no_constants)
    n = len(text)

    def ws(i):
        while i < n and text[i] in ' \t\r\n':
            i += 1
        return i

    def closes(p):
        """Does the value that starts at p end before the text does? Then it is whole, not cut."""
        depth, in_str, i = 0, False, p
        while i < n:
            c = text[i]
            if in_str:
                if c == '\\':
                    i += 2
                    continue
                if c == '"':
                    in_str = False
            elif c == '"':
                in_str = True
            elif c in '{[':
                depth += 1
            elif c in '}]':
                depth -= 1
                if depth <= 0:
                    return True
            elif c == ',' and depth == 0:
                return True
            i += 1
        return False

    def whole_records(v, name):
        """Walk the list that opens at v: (how many whole records, where the last one ends)."""
        p, good, count = ws(v + 1), None, 0
        while p < n:
            if text[p] == ']':
                raise NotCut('%s closes, so the damage is after it' % name)
            try:
                el, e = dec.raw_decode(text, p)
            except ValueError:
                if closes(p):
                    raise NotCut('record %d of %s is whole but invalid' % (count + 1, name))
                break
            if e == n and not isinstance(el, (dict, list, str)):
                break                               # a bare number touching the end may be cut short
            count, good = count + 1, e
            q = ws(e)
            if q < n and text[q] == ',':
                p = ws(q + 1)
            elif q < n and text[q] == ']':
                raise NotCut('%s closes, so the damage is after it' % name)
            else:
                break
        return count, good

    def result(keep, closers, sections):
        candidate = text[:keep] + closers
        try:
            strict(candidate)
        except ValueError as err:
            raise NotCut('closing it after the last whole record still does not parse: %s' % err)
        return {'keep': keep, 'closers': closers, 'sections': sections, 'error': first_error}

    i = ws(0)
    if i < n and text[i] == '[':                    # the iPhone export is one bare list
        count, good = whole_records(i, 'the list')
        return result(good if count else i + 1, '\n]\n' if count else ']\n', [('(list)', count, 'cut')])
    if i >= n or text[i] != '{':
        raise NotCut('it does not start like a Timeline export')
    start = i + 1
    sections, last_end = [], None
    i = ws(start)
    while True:
        between = (last_end, '\n}\n') if last_end is not None else (start, '}\n')
        if i >= n:
            return result(between[0], between[1], sections)
        if text[i] == '}':
            raise NotCut('its outer object closes, so the damage is elsewhere')
        try:
            name, end = dec.raw_decode(text, i)
        except ValueError:
            if closes(i):
                raise NotCut('a section name is malformed')
            return result(between[0], between[1], sections)
        j = ws(end)
        if j < n and text[j] != ':':
            raise NotCut('a section name is not followed by a colon')
        v = ws(j + 1) if j < n else n
        if not isinstance(name, str) or v >= n:
            return result(between[0], between[1], sections)
        try:
            value, end = dec.raw_decode(text, v)
            if end == n and not isinstance(value, (dict, list, str)):
                raise ValueError('a bare value touching the end may be cut short')
        except ValueError:
            if closes(v):
                raise NotCut('section "%s" is whole but invalid' % name)
            if text[v] != '[':
                sections.append((name, None, 'dropped'))
                return result(between[0], between[1], sections)
            count, good = whole_records(v, '"%s"' % name)
            sections.append((name, count, 'cut'))
            return result(good if count else v + 1, '\n  ]\n}\n' if count else ']\n}\n', sections)
        sections.append((name, len(value) if isinstance(value, list) else None, 'whole'))
        last_end = end
        k = ws(end)
        if k >= n:
            return result(end, '\n}\n', sections)
        if text[k] != ',':
            raise NotCut('unexpected text after section "%s"' % name)
        i = ws(k + 1)


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    check = '--check' in argv
    path = os.path.expanduser(args[0]) if args else os.path.join(HERE, 'data', 'Timeline.json')
    if not os.path.isfile(path):
        sys.exit('No file at %s' % path)
    try:
        raw, text = read(path)
        fix = repair(text)
    except NotCut as why:
        sys.exit('%s does not parse, and not because it was cut off: %s.\nLeft alone.' % (path, why))
    if fix is None:
        print('%s is already valid JSON (%s bytes): nothing to do.' % (path, format(len(raw), ',')))
        return
    kept_bytes = len(text[:fix['keep']].encode('utf-8'))
    closers = fix['closers'].encode('utf-8')
    new_bytes = raw[:kept_bytes] + closers
    dropped = text[fix['keep']:]
    kind = re.search(r'"(\w+)"\s*:', dropped)
    when = re.search(r'"(\d{4}-\d\d-\d\dT[^"]*)"', dropped)
    print(path)
    print('  was: %s bytes, cut off; the parser stopped with: %s' % (format(len(raw), ','), fix['error']))
    for name, count, state in fix['sections']:
        what = '' if count is None else '%s records, ' % format(count, ',')
        print('  %-22s %s%s' % (name, what, {'whole': 'whole', 'cut': 'whole up to the cut',
                                              'dropped': 'cut before any of it was usable: left out'}[state]))
    print('  dropped: the last %s bytes, a partial record%s%s' % (
        format(len(raw) - kept_bytes, ','), ' of kind "%s"' % kind.group(1) if kind else '', ' stamped %s' % when.group(1) if when else ''))
    print('  kept: the first %s bytes unchanged, plus %d closing bytes' % (format(kept_bytes, ','), len(closers)))
    if check:
        print('  --check: nothing written.')
        return
    with open(path, 'r+b') as f:        # in place, so the file keeps its identity and attributes
        f.seek(kept_bytes)
        f.write(closers)
        f.truncate()
        f.flush()
        os.fsync(f.fileno())
    on_disk = open(path, 'rb').read()
    if hashlib.sha256(on_disk).digest() != hashlib.sha256(new_bytes).digest():
        sys.exit('The file on disk is not what was meant to be written: check %s' % path)
    strict(on_disk.decode('utf-8'))
    print('  now: %s bytes, valid JSON.' % format(len(on_disk), ','))


if __name__ == '__main__':
    main(sys.argv[1:])
