"""New recognition-catalog snapshot = an existing snapshot + Capture part aliases.

Capture stores aliases (74F161 beside 74F161A, 74BCT2244 in BusDriverTransceiver.olb) inside packages;
orcad_index.tcl lists package names only, so they never reached the catalog. This copies the existing
snapshot (left untouched) and adds each alias as another name of its own package, with the same pin facts.

  python tools/build_alias_catalog.py --base backend/.state/recognition-catalog.sqlite \
      --output backend/.state/recognition-catalog-aliases.sqlite [--aliases <tsv>]

Without --aliases the alias list is exported first with orcad_alias_index.tcl from every installed .olb
(only when no Capture process is running).
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))


def export_aliases(out):
    from app.orcad_capture import _run, orcad_root
    root = orcad_root()
    libs = sorted(str(p) for p in (root / 'tools/capture/library').rglob('*') if p.suffix.lower() == '.olb')
    _run(root, 'orcad_alias_index.tcl', out, *libs)
    return out


def build(base, output, aliases):
    if output.exists():
        raise ValueError('Use a new catalog path; preserve the existing snapshot.')
    temporary = output.with_suffix(output.suffix + '.building')
    if temporary.exists():
        raise ValueError('A prior partial build exists; use a new snapshot path.')
    shutil.copyfile(base, temporary)
    db = sqlite3.connect(temporary)
    packages = {}
    for identity, source, name in db.execute('SELECT id, source, name FROM packages'):
        packages.setdefault((source.lower(), name.upper()), []).append(identity)
    added = linked = unmatched = 0
    new_names = set()
    for line in aliases.read_text(encoding='utf-8', errors='replace').splitlines():
        fields = line.split('\t')
        if len(fields) < 3 or not fields[2].strip():
            continue
        library, package, alias = fields[0], fields[1], fields[2].strip().upper()
        ids = packages.get((str(Path(library).resolve()).lower(), package.upper()))
        if not ids:
            unmatched += 1
            continue
        for identity in ids:
            known = db.execute('SELECT 1 FROM names WHERE normalized=? LIMIT 1', (alias,)).fetchone()
            cursor = db.execute('INSERT OR IGNORE INTO names VALUES(?,?)', (alias, identity))
            linked += cursor.rowcount
            if cursor.rowcount and not known:
                new_names.add(alias)
    added = len(new_names)
    db.execute("INSERT OR REPLACE INTO metadata VALUES('capture_aliases', ?)",
               (json.dumps({'source': str(aliases.resolve()), 'sha256': hashlib.sha256(aliases.read_bytes()).hexdigest(),
                            'alias_links': linked, 'new_names': added, 'unmatched_rows': unmatched}),))
    db.commit()
    unique = db.execute('SELECT COUNT(DISTINCT normalized) FROM names').fetchone()[0]
    db.close()
    temporary.rename(output)
    audit = {'base': str(base.resolve()), 'base_sha256': hashlib.sha256(base.read_bytes()).hexdigest(),
             'aliases': str(aliases.resolve()), 'alias_links': linked, 'new_names': added, 'unmatched_rows': unmatched,
             'unique_names': unique, 'catalog_sha256': hashlib.sha256(output.read_bytes()).hexdigest()}
    output.with_suffix('.audit.json').write_text(json.dumps(audit, indent=2))
    print(json.dumps(audit, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--aliases', type=Path, help='existing alias TSV; default: export it now')
    args = parser.parse_args()
    aliases = args.aliases or export_aliases(args.output.with_suffix('.aliases.tsv'))
    build(args.base, args.output, aliases)
