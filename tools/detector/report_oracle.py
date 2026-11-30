"""Raw vs swap-tolerant wiring F1 per dev case from saved oracle circuits; small (<100 truth pairs) vs large.

  python tools/detector/report_oracle.py --oracle <dir> --cases <wiring_gt cases> [--modes heuristic gt_pins roles]
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'eval'))
from tolerant_score import score as tolerant  # noqa: E402


def pooled(rows):
    c, f, t = (sum(r[k] for r in rows) for k in ('correct', 'found', 'truth'))
    p, r = (c / f if f else 0), (c / t if t else 0)
    return round(2 * p * r / (p + r), 4) if p + r else 0.0


def main():
    from wiring_metric import wiring_scores
    ap = argparse.ArgumentParser()
    ap.add_argument('--oracle', type=Path, required=True)
    ap.add_argument('--cases', type=Path, required=True)
    ap.add_argument('--modes', nargs='+', default=['heuristic', 'gt_pins'])
    args = ap.parse_args()
    report = json.loads((args.oracle / 'oracle.json').read_text(encoding='utf-8'))
    table = {m: {'small': {'raw': [], 'tol': []}, 'large': {'raw': [], 'tol': []}} for m in args.modes}
    lines = ['| case | truth pairs | ' + ' | '.join(f'{m} raw | {m} tolerant' for m in args.modes) + ' |',
             '|---|---|' + '---|---|' * len(args.modes)]
    for row in report['cases']:
        truth = json.loads((args.cases / row['id'] / 'truth.json').read_text(encoding='utf-8'))
        cells, size = [], None
        for m in args.modes:
            path = args.oracle / f"{row['id']}.{m}.json"
            if not path.exists():
                cells += ['-', '-']
                continue
            circuit = json.loads(path.read_text(encoding='utf-8'))
            raw = wiring_scores(truth, circuit)['raw']
            tol = tolerant(truth, circuit)
            size = 'small' if raw['pin_pairs_truth'] < 100 else 'large'
            table[m][size]['raw'].append({'correct': raw['pin_pairs_correct'], 'found': raw['pin_pairs_found'], 'truth': raw['pin_pairs_truth']})
            table[m][size]['tol'].append(tol)
            cells += [str(raw['pair_f1'] or 0), str(tol['f1'])]
        lines.append(f"| {row['id']} | {tol['truth'] if size else '-'} | " + ' | '.join(cells) + ' |')
    lines += ['', '| group | ' + ' | '.join(f'{m} raw | {m} tolerant' for m in args.modes) + ' |', '|---|' + '---|---|' * len(args.modes)]
    for size in ('small', 'large'):
        n = len(table[args.modes[0]][size]['raw'])
        lines.append(f'| {size} ({n} cases) | ' + ' | '.join(f"{pooled(table[m][size]['raw'])} | {pooled(table[m][size]['tol'])}" for m in args.modes) + ' |')
    lines.append('| all | ' + ' | '.join(f"{pooled(table[m]['small']['raw'] + table[m]['large']['raw'])} | "
                                       f"{pooled(table[m]['small']['tol'] + table[m]['large']['tol'])}" for m in args.modes) + ' |')
    text = '\n'.join(lines) + '\n'
    (args.oracle / 'report.md').write_text(text, encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
