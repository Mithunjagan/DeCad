"""Run the app's recognition path on wiring ground-truth cases and score the wiring.

One file at a time through ingestion.extract_image (intake + hybrid profile + GPU OCR
worker), exactly as an upload. Results are cached per case/variant; --force re-runs.
Scores: wiring_metric (raw and swap-tolerant pair F1, exact nets) and wiring_diagnose
error causes, plus raw pin-pair categories. Writes <out>/results.json and <out>/summary.md.

  backend/.venv/Scripts/python.exe tools/eval/wiring_run.py --cases tools/eval/wiring_gt/cases --group dev --variants raster300 vector --out evidence/wiring-20261130/baseline
"""
import argparse
import asyncio
import json
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(ROOT / 'tools/eval'))
VARIANTS = {'raster300': 'raster300.png', 'vector': 'vector.pdf', 'raster200': 'raster200.png', 'blur300': 'blur300.png'}


def recognize(path):
    from app.ingestion import extract_image
    return asyncio.run(extract_image(path, 'hybrid_max_accuracy')).model_dump()


def score_case(truth, recognized):
    from wiring_metric import wiring_scores
    from wiring_diagnose import diagnose
    scores = wiring_scores(truth, recognized)
    found = {c['ref'] for c in recognized['components']}
    parts = {'parts_truth': len(truth['components']), 'parts_found': len(found & set(truth['components'])),
             'parts_extra': len(found - set(truth['components']))}
    diag = diagnose(truth, recognized)
    diag.pop('detail')
    return {**parts, 'raw': scores['raw'], 'swap_tolerant': scores['swap_tolerant'],
            'fully_exact_graph': scores['fully_exact_graph'], 'diagnosis': diag,
            'pair_diagnosis': scores['pair_diagnosis']}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cases', type=Path, default=ROOT / 'tools/eval/wiring_gt/cases')
    ap.add_argument('--group', choices=['dev', 'heldout', 'separate', 'all'], default='dev')
    ap.add_argument('--variants', nargs='+', default=['raster300', 'vector'], choices=list(VARIANTS))
    ap.add_argument('--only', nargs='*', default=None, help='case ids')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--score-only', action='store_true', help='rescore cached recognitions')
    args = ap.parse_args()
    from app.pipeline_profile import configure
    config = configure()
    manifest = json.loads((args.cases / 'manifest.json').read_text(encoding='utf-8'))
    cases = [c for c in manifest['cases'] if (args.group == 'all' or c['group'] == args.group) and c.get('selected', True)]
    if args.only:
        cases = [c for c in cases if c['id'] in args.only]
    args.out.mkdir(parents=True, exist_ok=True)
    results = []
    for case in cases:
        truth = json.loads((args.cases / case['id'] / 'truth.json').read_text(encoding='utf-8'))
        for variant in args.variants:
            source = args.cases / case['id'] / VARIANTS[variant]
            if not source.exists():
                continue
            folder = args.out / case['id'] / variant
            folder.mkdir(parents=True, exist_ok=True)
            cached = folder / 'recognized.json'
            row = {'id': case['id'], 'group': case['group'], 'variant': variant}
            if args.force or not (cached.exists() or (folder / 'error.txt').exists()):
                if args.score_only:
                    continue
                (folder / 'error.txt').unlink(missing_ok=True)
                started = time.time()
                try:
                    cached.write_text(json.dumps(recognize(source)), encoding='utf-8')
                except Exception as exc:  # recorded as a failed case, never silently skipped
                    (folder / 'error.txt').write_text(f'{type(exc).__name__}: {exc}\n{traceback.format_exc()[-1500:]}', encoding='utf-8')
                (folder / 'seconds.txt').write_text(f'{time.time() - started:.1f}')
            if (folder / 'error.txt').exists():
                row['error'] = (folder / 'error.txt').read_text(encoding='utf-8').splitlines()[0][:300]
            else:
                row.update(score_case(truth, json.loads(cached.read_text(encoding='utf-8'))))
            row['seconds'] = float((folder / 'seconds.txt').read_text()) if (folder / 'seconds.txt').exists() else None
            results.append(row)
            raw = row.get('raw', {})
            print(f"{case['id']:42s} {variant:9s} F1 {raw.get('pair_f1')} P {raw.get('pair_precision')} R {raw.get('pair_recall')} "
                  f"parts {row.get('parts_found')}/{row.get('parts_truth')} {row.get('error', '')[:80]}", flush=True)
    (args.out / 'results.json').write_text(json.dumps({'profile': config['profile_sha256'], 'results': results}, indent=1), encoding='utf-8')
    write_summary(args.out, results)


def micro(rows, field='raw'):
    """Pooled pair F1 over rows (failed cases count as zero found pairs)."""
    correct = sum(r.get(field, {}).get('pin_pairs_correct', 0) for r in rows)
    found = sum(r.get(field, {}).get('pin_pairs_found', 0) for r in rows)
    truth = sum(r.get(field, {}).get('pin_pairs_truth', 0) or r.get('truth_pairs', 0) for r in rows)
    p = correct / found if found else 0.0
    rec = correct / truth if truth else 0.0
    return {'correct': correct, 'found': found, 'truth': truth, 'precision': round(p, 4), 'recall': round(rec, 4),
            'f1': round(2 * p * rec / (p + rec), 4) if p + rec else 0.0}


def write_summary(out, results):
    lines = ['| case | group | variant | parts | raw P | raw R | raw F1 | tolerant F1 | exact nets | errors (top causes) |',
             '|---|---|---|---|---|---|---|---|---|---|']
    for r in results:
        if 'error' in r:
            lines.append(f"| {r['id']} | {r['group']} | {r['variant']} | - | - | - | **failed** | - | - | {r['error'][:60]} |")
            continue
        raw, tol, d = r['raw'], r['swap_tolerant'], r['diagnosis']
        top = ', '.join(f'{k} {v}' for k, v in sorted(d['by_cause'].items(), key=lambda kv: -kv[1]) if v)[:80]
        lines.append(f"| {r['id']} | {r['group']} | {r['variant']} | {r['parts_found']}/{r['parts_truth']} (+{r['parts_extra']}) | "
                     f"{raw['pair_precision']} | {raw['pair_recall']} | {raw['pair_f1']} | {tol.get('pair_f1')} | "
                     f"{raw['multi_pin_nets_exact']}/{raw['nets_truth_multi_pin']} | {top} |")
    lines += ['', '| group | variant | cases | failed | pooled raw P | pooled raw R | pooled raw F1 | causes |', '|---|---|---|---|---|---|---|---|']
    groups = sorted({(r['group'], r['variant']) for r in results})
    for group, variant in groups:
        rows = [r for r in results if r['group'] == group and r['variant'] == variant]
        ok = [r for r in rows if 'error' not in r]
        m = micro(ok)
        causes = Counter()
        for r in ok:
            causes.update(r['diagnosis']['by_cause'])
        lines.append(f"| {group} | {variant} | {len(rows)} | {len(rows) - len(ok)} | {m['precision']} | {m['recall']} | {m['f1']} | "
                     + ', '.join(f'{k} {v}' for k, v in causes.most_common() if v) + ' |')
    scored = [row for row in results if 'pair_diagnosis' in row]
    if scored:
        categories = scored[0]['pair_diagnosis']['pair_counts']['missing']
        lines.extend(['', 'Raw pair diagnosis (missing / wrong)', '',
                      '| case | variant | ' + ' | '.join(categories) + ' |',
                      '|' + '|'.join(['---', '---', *['---:'] * len(categories)]) + '|'])
        for row in scored:
            counts = row['pair_diagnosis']['pair_counts']
            cells = [f"{counts['missing'][category]} / {counts['wrong'][category]}" for category in categories]
            lines.append(f"| {row['id']} | {row['variant']} | " + ' | '.join(cells) + ' |')
    (out / 'summary.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
