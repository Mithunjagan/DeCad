"""Read-only names and physical-pin facts for schematic recognition.

The catalog contains local library metadata, never circuit instance connections.
It is reference knowledge, not generated training data. Missing/ambiguous facts
leave the image reading unchanged.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[2]


def recover_marking(text):
    """Unambiguous catalog identity within one substitution, no family guesses."""
    import re
    value=text.strip().upper()
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9_-]{3,}',value):return None
    try:
        with connect() as db:
            if db is None:return None
            if db.execute('SELECT 1 FROM names WHERE normalized=? LIMIT 1',(value,)).fetchone():return value
            # Only logic/memory-shaped captions qualify for fuzzy matching.
            if not re.search(r'\d{2}',value):return None
            matches=set()
            for i in range(len(value)):
                pattern=value[:i]+'_'+value[i+1:]
                for row in db.execute('SELECT DISTINCT normalized FROM names WHERE length(normalized)=? AND normalized LIKE ?',(len(value),pattern)):
                    if sum(a!=b for a,b in zip(value,row[0]))==1:matches.add(row[0])
            return next(iter(matches)) if len(matches)==1 else None
    except (OSError,sqlite3.Error):return None


@contextmanager
def connect(path=None):
    path = Path(path or os.getenv('S2SDN_COMPONENT_CATALOG') or ROOT/'backend/.state/recognition-catalog.sqlite')
    connection = None
    try:
        if path.is_file():
            connection = sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=1)
            try:
                complete = connection.execute("SELECT value FROM metadata WHERE key='complete'").fetchone()
            except sqlite3.Error:
                complete = None
            if complete != ('1',):
                connection.close(); connection = None
        yield connection
    finally:
        if connection is not None:
            connection.close()


def correct_literal(value, path=None):
    """One O/0 or I/L/1 slip, only if the full alternative name is unique.

    Exact known names, numeric substitutions, insertions, deletions and multiple
    alternatives are never corrected. Original casing of other glyphs survives.
    """
    try:
        with connect(path) as connection:
            if connection is None:
                return value
            known = lambda name: connection.execute('SELECT 1 FROM names WHERE normalized=? LIMIT 1', (name,)).fetchone() is not None
            upper = value.upper()
            if known(upper):
                return value
            confusable = {'0':'O', 'O':'0', '1':'IL', 'I':'1', 'L':'1'}
            matches = set()
            for index, char in enumerate(upper):
                for alternative in confusable.get(char, ''):
                    candidate = upper[:index]+alternative+upper[index+1:]
                    if known(candidate):
                        matches.add((index, alternative))
            if len(matches) == 1:
                index, alternative = matches.pop()
                return value[:index]+alternative+value[index+1:]
    except (OSError, sqlite3.Error, ValueError):
        pass
    return value


def pin_tables(value, path=None):
    """All exact-name package alternatives; physical numbers retain their names.

    Callers must resolve package ambiguity from image evidence. No alternative
    is silently selected. KiCad inheritance stays within its original library.
    """
    try:
        with connect(path) as connection:
            if connection is None:
                return []
            rows = connection.execute('SELECT p.id,p.source,p.name,p.pins,p.parent FROM packages p JOIN names n ON n.package=p.id WHERE n.normalized=?', (value.upper(),)).fetchall()
            def inherited(row, seen=()):
                identity, source, name, pins, parent = row
                if identity in seen or len(seen) > 32:
                    raise ValueError('Invalid symbol inheritance.')
                result = {}
                if parent:
                    ancestor = connection.execute('SELECT id,source,name,pins,parent FROM packages WHERE source=? AND name=?', (source,parent)).fetchone()
                    if ancestor is None:
                        return {}
                    result.update(inherited(ancestor, (*seen,identity)))
                result.update(json.loads(pins))
                return result
            return [{'source': row[1], 'package': row[2], 'pins': inherited(row)} for row in rows]
    except (OSError, sqlite3.Error, ValueError, TypeError):
        return []


def search_names(query, limit=12, path=None):
    """Catalog part names starting with query, with the pin count of each name's first package.

For the review screen's add-part picker; read-only and never used by recognition.
"""
    import re
    value = re.sub(r'\s+', '', str(query or '')).upper()
    if not 2 <= len(value) <= 60:
        return []
    try:
        with connect(path) as connection:
            if connection is None:
                return []
            # Prefix match without LIKE wildcards, so _ and % in part names stay literal.
            rows = connection.execute("SELECT normalized, MIN(package) FROM names WHERE substr(normalized, 1, ?) = ? "
                                      "GROUP BY normalized ORDER BY length(normalized), normalized LIMIT ?",
                                      (len(value), value, max(1, min(int(limit), 50)))).fetchall()
            names = [name for name, _ in rows]
    except (OSError, sqlite3.Error, ValueError):
        return []
    found = []
    for name in names:
        tables = pin_tables(name, path)  # resolves KiCad symbol inheritance
        counts = sorted({len(t['pins']) for t in tables if t['pins']})
        found.append({'name': name, 'pins': counts[0] if len(counts) == 1 else None, 'pin_options': counts[:6]})
    return found


def snap_marking(value, max_pin=None, path=None, substitutions=False):
    """Remove one extra character from an IC marking when that yields exactly one catalog part
    whose known package holds the highest pin number read (74F103 with pins up to 6 -> 74F10).

    Only deletions: OCR adds fused strokes (as in pin numbers, 113 -> 13). Substitutions and
    insertions were tried and rejected: the catalog lacks real parts such as 74F161/74F163, and
    one-substitution snapping turned six correct S3 values into 74F181/74S163. Exact catalog
    names are never changed.

    substitutions=True (off; for a catalog snapshot that includes Capture package aliases) also allows
    one substituted character when no deletion fits, again only for a unique name whose package fits.
    """
    import re
    text = str(value or '').strip().upper()
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9-]{4,}', text) or not re.search(r'\d{2}', text):
        return None
    try:
        with connect(path) as db:
            if db is None:
                return None
            known = lambda name: db.execute('SELECT 1 FROM names WHERE normalized=? LIMIT 1', (name,)).fetchone() is not None
            if known(text):
                return None
            options = {text[:i] + text[i + 1:] for i in range(len(text)) if known(text[:i] + text[i + 1:])}
            substituted = set()
            if substitutions and not options:
                for i in range(len(text)):
                    pattern = text[:i] + '_' + text[i + 1:]
                    for (name,) in db.execute('SELECT DISTINCT normalized FROM names WHERE length(normalized)=? AND normalized LIKE ?',
                                              (len(text), pattern)):
                        if sum(a != b for a, b in zip(text, name)) == 1:
                            substituted.add(name)
    except (OSError, sqlite3.Error):
        return None
    fitting = []
    for name in options or substituted:
        counts = {len(t['pins']) for t in pin_tables(name, path) if t['pins']}
        if counts and (max_pin is None or max(counts) >= max_pin):
            fitting.append(name)
    return fitting[0] if len(fitting) == 1 else None
