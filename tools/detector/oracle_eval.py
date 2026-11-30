"""Oracle test: trace_wires with GROUND-TRUTH symbol boxes on the KiCad wiring dev pages.

Boxes come from each page's .kicad_sch (same geometry as make_dataset), references from the
symbol instance path of that sheet, power-symbol text from its Value. Two scores per case:
  heuristic - pin numbers inferred from position (what the detector path will do)
  gt_pins   - wire ends take the nearest true pin number (wire tracing alone)
Dev cases only; held-out cases are never run here.

  backend/.venv/Scripts/python.exe -I tools/detector/oracle_eval.py --out <dir>
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/detector'))
sys.path.insert(0, str(ROOT / 'tools/eval'))
import make_dataset as md  # noqa: E402
from trace_wires import trace  # noqa: E402


def page_tree(project_dir, sheet_path):
    """(tree, uuid of the sheet instance) for '/' or '/Name/'."""
    root_file = next(project_dir.glob('*.kicad_pro')).with_suffix('.kicad_sch')
    root = md.parse(root_file.read_text(encoding='utf-8'))
    root_uuid = str(md.kid(root, 'uuid')[1])
    name = sheet_path.strip('/')
    if not name:
        return root, root_uuid
    for sheet in md.kids(root, 'sheet'):
        if md.prop(sheet, 'Sheetname') == name:
            child = project_dir / md.prop(sheet, 'Sheetfile')
            return md.parse(child.read_text(encoding='utf-8')), str(md.kid(sheet, 'uuid')[1])
    raise KeyError(sheet_path)


def instance_ref(inst, sheet_uuid):
    for project in md.kids(md.kid(inst, 'instances') or [], 'project'):
        for path in md.kids(project, 'path'):
            if str(path[1]).rstrip('/').split('/')[-1] == sheet_uuid:
                ref = md.kid(path, 'reference')
                return str(ref[1]) if ref else None
    return md.prop(inst, 'Reference')


def oracle_boxes(tree, sheet_uuid, px):
    """GT boxes in pixels: class, bbox, ref, text (power value), true pin points."""
    libs = {str(s[1]): s for s in md.kids(md.kid(tree, 'lib_symbols') or [], 'symbol')}
    boxes = []
    for inst in md.kids(tree, 'symbol'):
        lib_id = str((md.kid(inst, 'lib_id') or [None, ''])[1])
        symbol = libs.get(lib_id)
        if symbol is None:
            continue
        cls = md.MERGE.get(md.classify(lib_id, symbol), md.classify(lib_id, symbol))
        if cls is None:
            continue
        unit = int(md.num(md.kid(inst, 'unit'), 1, 1))
        style = int(md.num(md.kid(inst, 'convert') or md.kid(inst, 'body_style'), 1, 1))
        at, mirror = md.kid(inst, 'at'), md.kid(inst, 'mirror')
        points, pins = md.symbol_geometry(symbol, unit, style)
        if not points:
            continue
        where = (md.num(at), md.num(at, 2), md.num(at, 3))
        m = str(mirror[1]) if mirror else None
        sheet = md.transform(points, where, m)
        xs, ys = [p[0] for p in sheet], [p[1] for p in sheet]
        bbox = [(min(xs) - 0.4) * px, (min(ys) - 0.4) * px, (max(xs) + 0.4) * px, (max(ys) + 0.4) * px]
        pin_xy = [{'number': p['number'], 'name': p['name'], 'xy': [c * px for c in md.transform([p['xy']], where, m)[0]]} for p in pins]
        boxes.append({'cls': cls, 'bbox': bbox, 'ref': instance_ref(inst, sheet_uuid),
                      'text': md.prop(inst, 'Value') if cls in ('power', 'ground') else None, 'pins': pin_xy})
    for j in md.kids(tree, 'junction'):
        at = md.kid(j, 'at')
        x, y = md.num(at) * px, md.num(at, 2) * px
        boxes.append({'cls': 'junction', 'bbox': [x - 0.8 * px, y - 0.8 * px, x + 0.8 * px, y + 0.8 * px]})
    return boxes


ROLE_NAMES = {'K': {'K'}, 'A': {'A'}, 'B': {'B'}, 'C': {'C'}, 'E': {'E'}, 'G': {'G'}, 'D': {'D'}, 'S': {'S'},
              '+': {'+'}, '-': {'-', '~'}}


def role_accuracy(boxes):
    """Per class: parts decided / flagged, and decided roles matching the true pin name of the nearest pin."""
    import math
    from collections import Counter
    out = {}
    for b in boxes:
        if b['cls'] not in ('diode', 'led', 'bjt', 'mosfet', 'opamp') or not b.get('gt_pins'):
            continue
        stats = out.setdefault(b['cls'], Counter())
        if b.get('_role_flag'):
            stats['flagged'] += 1
            continue
        if not b.get('_roles'):
            stats['no_wires'] += 1
            continue
        stats['decided'] += 1
        for role, (x, y, _) in b['_roles'].items():
            if role not in ROLE_NAMES:
                continue
            pin = min(b['gt_pins'], key=lambda p: math.hypot(p['xy'][0] - x, p['xy'][1] - y))
            name = str(pin.get('name', '')).upper().replace('−', '-')
            stats['role_checked'] += 1
            stats['role_correct'] += name in ROLE_NAMES[role]
    return {k: dict(v) for k, v in out.items()}


def main():
    import cv2
    from wiring_metric import wiring_scores
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cases', type=Path, default=ROOT / 'tools/eval/wiring_gt/cases')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--modes', nargs='+', default=['heuristic', 'gt_pins'])
    ap.add_argument('--tokens', type=Path, help='OCR token cache from ocr_tokens.py (for mode labels)')
    args = ap.parse_args()
    demos = Path(md.kicad_cli()).parents[1] / 'share' / 'kicad' / 'demos'
    manifest = json.loads((args.cases / 'manifest.json').read_text(encoding='utf-8'))
    args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for case in [c for c in manifest['cases'] if c['group'] == 'dev' and c.get('selected')]:
        truth = json.loads((args.cases / case['id'] / 'truth.json').read_text(encoding='utf-8'))
        gray = cv2.imread(str(args.cases / case['id'] / 'raster300.png'), cv2.IMREAD_GRAYSCALE)
        row = {'id': case['id']}
        try:
            tree, sheet_uuid = page_tree(demos / truth['source']['project'], truth['source']['sheet'])
            size_mm, _ = md.sheet_items(tree)
            px = gray.shape[1] / size_mm[0]
            boxes = oracle_boxes(tree, sheet_uuid, px)
            for mode in args.modes:
                use = boxes if mode == 'gt_pins' else [{**{k: v for k, v in b.items() if k != 'pins'}, 'gt_pins': b.get('pins')} for b in boxes]
                tokens = json.loads((args.tokens / f"{case['id']}.tokens.json").read_text(encoding='utf-8'))                     if mode == 'labels' and args.tokens else ()
                circuit = trace(gray, use, px_per_mm=px, roles=mode == 'roles', ocr_tokens=tokens, labels=mode == 'labels')
                if mode == 'roles':
                    row['role_check'] = role_accuracy(use)
                (args.out / f"{case['id']}.{mode}.json").write_text(json.dumps(circuit), encoding='utf-8')
                s = wiring_scores(truth, circuit)
                row[mode] = {'raw_f1': s['raw']['pair_f1'], 'raw_p': s['raw']['pair_precision'], 'raw_r': s['raw']['pair_recall'],
                             'tolerant_f1': s['swap_tolerant'].get('pair_f1'), 'correct': s['raw']['pin_pairs_correct'],
                             'found': s['raw']['pin_pairs_found'], 'truth': s['raw']['pin_pairs_truth']}
        except Exception as exc:
            row['error'] = f'{type(exc).__name__}: {exc}'[:200]
        rows.append(row)
        h, g = row.get('heuristic', {}), row.get('gt_pins', {})
        print(f"{case['id']:38s} heuristic F1 {h.get('raw_f1')} (tol {h.get('tolerant_f1')})  gt_pins F1 {g.get('raw_f1')}  "
              f"pairs {g.get('correct')}/{g.get('truth')} found {g.get('found')} {row.get('error', '')}", flush=True)
    pooled = {}
    for mode in args.modes:
        c = sum(r.get(mode, {}).get('correct', 0) or 0 for r in rows)
        f = sum(r.get(mode, {}).get('found', 0) or 0 for r in rows)
        t = sum(r.get(mode, {}).get('truth', 0) or 0 for r in rows)
        p, rec = (c / f if f else 0), (c / t if t else 0)
        pooled[mode] = {'correct': c, 'found': f, 'truth': t, 'precision': round(p, 4), 'recall': round(rec, 4),
                        'f1': round(2 * p * rec / (p + rec), 4) if p + rec else 0}
    (args.out / 'oracle.json').write_text(json.dumps({'cases': rows, 'pooled': pooled}, indent=1), encoding='utf-8')
    print('POOLED', json.dumps(pooled))


if __name__ == '__main__':
    main()
