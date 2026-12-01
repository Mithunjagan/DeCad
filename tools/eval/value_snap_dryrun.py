"""Dry run of IC value snapping against a catalog snapshot: no recognition, no scoring changes.

For every IC (U/IC reference) in saved recognized.json files, applies recognition_catalog.snap_marking with
the pins read on that part, with deletions only and with deletions-then-one-substitution, and compares each
changed value with ground truth. A snap is RIGHT when it turns the value into the truth, WRONG when it
changes a value into anything else (including changing an already correct value).

  python tools/eval/value_snap_dryrun.py --catalog <sqlite> --runs <dir with S1/S3/... recognized.json> S1 S3 S4 S5
"""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(ROOT / 'tools/eval'))
from app.recognition_catalog import snap_marking
from run_eval import GT_DIR, norm_ref


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--catalog', type=Path, required=True)
    ap.add_argument('--runs', type=Path, required=True)
    ap.add_argument('samples', nargs='+')
    args = ap.parse_args()
    totals = {}
    rows = []
    for name in args.samples:
        graph = json.loads((args.runs / name / 'recognized.json').read_text())
        truth = json.loads((GT_DIR / f'{name.partition("-")[0]}.json').read_text()).get('components', {})
        pins = {}
        for net in graph['nets']:
            for node in net['nodes']:
                if str(node['pin']).isdigit():
                    pins.setdefault(node['ref'], []).append(int(node['pin']))
        for c in graph['components']:
            ref, value = c['ref'], c.get('value', '')
            if not re.fullmatch(r'(?:U|IC)[A-Za-z0-9_]*', ref, re.I) or value.upper() in ('', 'UNKNOWN'):
                continue
            gt = truth.get(norm_ref(ref))
            for mode, subs in (('deletion', False), ('deletion+substitution', True)):
                snapped = snap_marking(value, max(pins[ref]) if pins.get(ref) else None, args.catalog, substitutions=subs)
                if not snapped:
                    continue
                verdict = 'RIGHT' if gt and snapped == gt.upper() else 'WRONG' if gt else 'NO_TRUTH'
                totals.setdefault(mode, {'RIGHT': 0, 'WRONG': 0, 'NO_TRUTH': 0})[verdict] += 1
                rows.append({'sample': name, 'ref': ref, 'read': value, 'snapped': snapped, 'truth': gt, 'mode': mode, 'verdict': verdict})
    print(json.dumps({'catalog': str(args.catalog), 'totals': totals, 'snaps': rows}, indent=1))


if __name__ == '__main__':
    main()
