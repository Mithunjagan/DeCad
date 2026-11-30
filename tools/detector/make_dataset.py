"""Symbol-detector dataset from KiCad schematics (kicad-cli renders; boxes from symbol geometry).

Every .kicad_sch file is rendered on its own with kicad-cli (vector PDF -> raster), and each
placed symbol's box is computed from its embedded library graphics and pins, transformed by the
instance position, rotation and mirror. Pin connection points are exported too (for wiring).
Junction dots become their own class. Images are augmented (scan noise, blur, low dpi, JPEG,
slight skew, phone-photo warp) and tiled, in YOLO format.

Split by PROJECT: every project in tools/eval/wiring_gt held-out (and Sallen-Key) goes to test;
a seeded handful of others to val; the rest to train.

  backend/.venv/Scripts/python.exe -I tools/detector/make_dataset.py --out <dir> [--sources DIR ...] [--variants 4]
"""
import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
from app.sexpr import parse  # noqa: E402

CLASSES = ['resistor', 'capacitor', 'inductor', 'diode', 'led', 'npn', 'pnp', 'nmos', 'pmos', 'opamp', 'ic',
           'switch', 'connector', 'ground', 'power', 'junction']
PAPER = {'A5': (210, 148), 'A4': (297, 210), 'A3': (420, 297), 'A2': (594, 420), 'A1': (841, 594), 'A0': (1189, 841),
         'A': (279.4, 215.9), 'B': (431.8, 279.4), 'C': (558.8, 431.8), 'D': (863.6, 558.8), 'E': (1117.6, 863.6),
         'USLetter': (279.4, 215.9), 'USLegal': (355.6, 215.9), 'USLedger': (431.8, 279.4)}
SEED = 'decad-detector-20261130'
TILE = 1024
DPI = 300


# ------------------------------------------------------------------ s-expression helpers
def kids(node, name):
    return [n for n in node if isinstance(n, list) and n and n[0] == name]


def kid(node, name):
    found = kids(node, name)
    return found[0] if found else None


def num(node, i=1, default=0.0):
    try:
        return float(node[i])
    except (TypeError, IndexError, ValueError):
        return default


def prop(node, name):
    for p in kids(node, 'property'):
        if len(p) > 2 and p[1] == name:
            return str(p[2])
    return ''


# ------------------------------------------------------------------ classification
def classify(lib_id, symbol):
    """Class from library id, description/keywords and pin count; None = not labelled."""
    name = lib_id.split(':', 1)[-1].upper()
    lib = lib_id.split(':', 1)[0].upper()
    text = ' '.join([lib_id, prop(symbol, 'Description'), prop(symbol, 'ki_description'),
                     prop(symbol, 'ki_keywords')]).upper()
    pins = sum(len(kids(s, 'pin')) for s in kids(symbol, 'symbol')) + len(kids(symbol, 'pin'))
    if kid(symbol, 'power') is not None or lib == 'POWER':
        if 'PWR_FLAG' in name or 'FLAG' in name:
            return None
        return 'ground' if re.search(r'GND|EARTH|VSS|CHASSIS', name) else 'power'
    if re.search(r'\bLED\b|^LED|LIGHT EMITTING', text) or name.startswith('LED'):
        return 'led'
    if re.match(r'^(Q_|.*MOSFET|.*TRANSISTOR)', name) or 'TRANSISTOR' in text or lib.startswith('TRANSISTOR'):
        if re.search(r'PNP', text):
            return 'pnp'
        if re.search(r'NPN', text):
            return 'npn'
        if re.search(r'PMOS|P-CHANNEL|P-MOS|_P_|PFET', text + name):
            return 'pmos'
        if re.search(r'NMOS|N-CHANNEL|N-MOS|_N_|NFET|MOSFET', text + name):
            return 'nmos'
    if re.search(r'OPAMP|OP-AMP|OPERATIONAL AMPLIFIER|COMPARATOR', text) or lib.startswith('AMPLIFIER_OPERATIONAL'):
        return 'opamp'
    if re.match(r'^(R|R_SMALL|R_US|R_POT.*|RESISTOR.*|R_PACK.*|R_NETWORK.*)$', name) or (lib == 'DEVICE' and name.startswith('R_')):
        return 'resistor'
    if re.match(r'^(C|CP|C_SMALL|CP_SMALL|C_POLARIZED.*|CAPACITOR.*|C_.*|CP_.*)$', name):
        return 'capacitor'
    if re.match(r'^(L|L_SMALL|INDUCTOR.*|L_.*|FERRITE.*)$', name):
        return 'inductor'
    if re.match(r'^(D|D_.*|DIODE.*|ZENER.*|.*SCHOTTKY.*|1N\d+.*|BAT\d+.*|BAV\d+.*|D_ZENER.*)$', name) or lib == 'DIODE':
        return 'diode'
    if re.match(r'^(SW_|SWITCH|SW\b|BUTTON|PUSH)', name) or lib == 'SWITCH':
        return 'switch'
    if lib.startswith('CONNECTOR') or re.match(r'^(CONN_|CONNECTOR|USB_|BARREL_JACK|SCREW_TERMINAL|HEADER)', name):
        return 'connector'
    if re.match(r'^(TESTPOINT|TP|MOUNTINGHOLE|FIDUCIAL|LOGO|NETTIE|SOLDERJUMPER|JUMPER)', name):
        return None
    if pins >= 3:
        return 'ic'
    return None  # other two-terminal parts (fuse, crystal, battery, ...) stay unlabelled


# ------------------------------------------------------------------ geometry
def graphic_points(item):
    """Points that bound one library graphic item (lib coordinates, y up)."""
    kind = item[0]
    if kind == 'rectangle':
        s, e = kid(item, 'start'), kid(item, 'end')
        return [(num(s), num(s, 2)), (num(e), num(e, 2))]
    if kind in ('polyline', 'bezier'):
        pts = kid(item, 'pts')
        return [(num(p), num(p, 2)) for p in kids(pts, 'xy')] if pts else []
    if kind == 'circle':
        c, r = kid(item, 'center'), num(kid(item, 'radius'))
        return [(num(c) - r, num(c, 2) - r), (num(c) + r, num(c, 2) + r)]
    if kind == 'arc':
        return [(num(kid(item, k)), num(kid(item, k), 2)) for k in ('start', 'mid', 'end') if kid(item, k)]
    return []


def unit_parts(symbol, unit, style):
    """Sub-symbols drawn for this unit/body style: NAME_<unit>_<style>, unit 0 is shared."""
    out = []
    for sub in kids(symbol, 'symbol'):
        m = re.search(r'_(\d+)_(\d+)$', str(sub[1]))
        if not m:
            continue
        u, s = int(m.group(1)), int(m.group(2))
        if u in (0, unit) and s in (0, style):
            out.append(sub)
    return out


def symbol_geometry(symbol, unit, style):
    points, pins = [], []
    for sub in unit_parts(symbol, unit, style):
        for item in sub:
            if not isinstance(item, list) or not item:
                continue
            if item[0] == 'pin':
                at, length = kid(item, 'at'), num(kid(item, 'length'))
                x, y, a = num(at), num(at, 2), num(at, 3)
                inner = (x + length * math.cos(math.radians(a)), y + length * math.sin(math.radians(a)))
                hidden = kid(item, 'hide') is not None or 'hide' in item
                if not hidden:
                    points += [(x, y), inner]
                number = kid(item, 'number')
                name = kid(item, 'name')
                pins.append({'number': str(number[1]) if number else '', 'name': str(name[1]) if name else '',
                             'xy': (x, y), 'hidden': hidden})
            else:
                points += graphic_points(item)
    return points, pins


def transform(points, at, mirror):
    """Library (y up) -> sheet mm (y down): mirror, rotate by the instance angle, translate."""
    x0, y0, angle = at
    a = math.radians(angle)
    ca, sa = math.cos(a), math.sin(a)
    out = []
    for x, y in points:
        y = -y                                  # library y up -> sheet y down
        if mirror == 'x':
            y = -y
        elif mirror == 'y':
            x = -x
        # KiCad rotates counter-clockwise on screen: (x, y) -> (x cos + y sin, -x sin + y cos)
        out.append((x0 + x * ca + y * sa, y0 - x * sa + y * ca))
    return out


def sheet_items(path):
    """(paper mm, [(class, box_mm, pins_mm, lib_id)]) for one schematic file."""
    tree = parse(path.read_text(encoding='utf-8'))
    paper = kid(tree, 'paper')
    size = PAPER.get(str(paper[1]) if paper else 'A4', (297, 210))
    if paper and str(paper[1]) == 'User':
        size = (num(paper, 2), num(paper, 3))
    if paper and 'portrait' in paper[1:]:
        size = (size[1], size[0])
    libs = {str(s[1]): s for s in kids(kid(tree, 'lib_symbols') or [], 'symbol')}
    items = []
    for inst in kids(tree, 'symbol'):
        lib_id = str((kid(inst, 'lib_id') or [None, ''])[1])
        symbol = libs.get(lib_id)
        if symbol is None:
            continue
        cls = classify(lib_id, symbol)
        unit = int(num(kid(inst, 'unit'), 1, 1))
        style = int(num(kid(inst, 'convert') or kid(inst, 'body_style'), 1, 1))
        at = kid(inst, 'at')
        mirror = kid(inst, 'mirror')
        points, pins = symbol_geometry(symbol, unit, style)
        if not points:
            continue
        where = (num(at), num(at, 2), num(at, 3))
        sheet = transform(points, where, str(mirror[1]) if mirror else None)
        xs, ys = [p[0] for p in sheet], [p[1] for p in sheet]
        pad = 0.4
        box = (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)
        pin_xy = [{**p, 'xy': transform([p['xy']], where, str(mirror[1]) if mirror else None)[0]} for p in pins]
        items.append((cls, box, pin_xy, lib_id, prop(inst, 'Reference')))
    for j in kids(tree, 'junction'):
        at = kid(j, 'at')
        x, y = num(at), num(at, 2)
        items.append(('junction', (x - 0.8, y - 0.8, x + 0.8, y + 0.8), [], 'junction', ''))
    return size, items


# ------------------------------------------------------------------ rendering + augmentation
def kicad_cli():
    for line in (ROOT / 'backend/.env').read_text(encoding='utf-8').splitlines() if (ROOT / 'backend/.env').exists() else []:
        if line.startswith('S2SDN_KICAD_DIR='):
            return str(Path(line.split('=', 1)[1].strip()) / 'bin' / 'kicad-cli.exe')
    return shutil.which('kicad-cli') or 'kicad-cli'


def render(sch, out_png, colour):
    """Vector PDF of one sheet (no drawing-sheet frame), rasterised at DPI. Returns gray array or None."""
    import fitz
    pdf = out_png.with_suffix('.pdf')
    args = [kicad_cli(), 'sch', 'export', 'pdf', '--exclude-drawing-sheet', '--no-background-color', '--exclude-pdf-property-popups',
            '--exclude-pdf-hierarchical-links', '--exclude-pdf-metadata', '-o', str(pdf), str(sch)]
    if not colour:
        args.insert(4, '--black-and-white')
    r = subprocess.run(args, capture_output=True, text=True, timeout=180)
    if r.returncode or not pdf.exists():
        return None
    with fitz.open(pdf) as doc:
        if not len(doc):
            return None
        page = doc[0]
        pix = page.get_pixmap(dpi=DPI, colorspace=fitz.csGRAY, alpha=False)
        gray = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width).copy()
        width_mm = page.rect.width / 72 * 25.4
    pdf.unlink(missing_ok=True)
    return gray, width_mm


def augment(gray, boxes, rng):
    """Random scan/photo degradation. boxes: Nx4 pixel array; returns image, boxes, description."""
    import cv2
    img, b, tags = gray.astype(np.float32), boxes.copy(), []
    h, w = img.shape
    scale = rng.choice([1.0, 1.0, 0.75, 0.6, 0.5])           # 300 / 225 / 180 / 150 dpi
    if scale < 1:
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        b *= scale; tags.append(f'dpi{int(DPI * scale)}')
    h, w = img.shape
    if rng.random() < 0.35:                                    # phone-photo perspective
        d = 0.06 * min(w, h)
        src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
        dst = src + np.float32(rng.uniform(-d, d, (4, 2)))
        m = cv2.getPerspectiveTransform(src, dst)
        img = cv2.warpPerspective(img, m, (w, h), borderValue=255)
        b = warp_boxes(b, lambda p: cv2.perspectiveTransform(p[None], m)[0]); tags.append('warp')
        yy, xx = np.mgrid[0:h, 0:w]
        img = img * (1 - 0.35 * rng.random() * xx / w)          # uneven light
    elif rng.random() < 0.5:                                   # slight skew
        angle = rng.uniform(-2.5, 2.5)
        m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
        img = cv2.warpAffine(img, m, (w, h), borderValue=255)
        b = warp_boxes(b, lambda p: p @ m[:, :2].T + m[:, 2]); tags.append(f'skew{angle:+.1f}')
    if rng.random() < 0.6:
        sigma = rng.uniform(0.4, 1.6)
        img = cv2.GaussianBlur(img, (0, 0), sigma); tags.append(f'blur{sigma:.1f}')
    if rng.random() < 0.6:
        img = img + rng.normal(0, rng.uniform(3, 14), img.shape); tags.append('noise')
    if rng.random() < 0.3:                                     # yellowed paper / faded ink
        img = 40 + img * rng.uniform(0.7, 0.85); tags.append('faded')
    img = np.clip(img, 0, 255).astype(np.uint8)
    quality = int(rng.choice([95, 85, 70, 55]))
    tags.append(f'jpeg{quality}')
    return img, b, quality, tags


def warp_boxes(boxes, fn):
    out = []
    for x0, y0, x1, y1 in boxes:
        p = fn(np.float32([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]))
        out.append([p[:, 0].min(), p[:, 1].min(), p[:, 0].max(), p[:, 1].max()])
    return np.array(out, np.float32).reshape(-1, 4)


def tiles(w, h, size):
    xs = list(range(0, max(1, w - size) + 1, int(size * 0.75))) or [0]
    ys = list(range(0, max(1, h - size) + 1, int(size * 0.75))) or [0]
    if xs[-1] + size < w:
        xs.append(w - size)
    if ys[-1] + size < h:
        ys.append(h - size)
    return [(max(0, x), max(0, y)) for y in ys for x in xs]


def write_example(out, split, name, img, boxes, classes, quality, meta):
    import cv2
    (out / 'images' / split).mkdir(parents=True, exist_ok=True)
    (out / 'labels' / split).mkdir(parents=True, exist_ok=True)
    h, w = img.shape
    cv2.imwrite(str(out / 'images' / split / f'{name}.jpg'), img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    lines = []
    for (x0, y0, x1, y1), c in zip(boxes, classes):
        lines.append(f'{CLASSES.index(c)} {(x0 + x1) / 2 / w:.6f} {(y0 + y1) / 2 / h:.6f} {(x1 - x0) / w:.6f} {(y1 - y0) / h:.6f}')
    (out / 'labels' / split / f'{name}.txt').write_text('\n'.join(lines) + ('\n' if lines else ''), encoding='utf-8')
    (out / 'meta' / split).mkdir(parents=True, exist_ok=True)
    (out / 'meta' / split / f'{name}.json').write_text(json.dumps(meta), encoding='utf-8')


def crop_boxes(boxes, classes, pins, x, y, size, w, h):
    """Boxes inside a tile window (kept if >= 60% visible), clipped and shifted; pins likewise."""
    kb, kc, kp = [], [], []
    for (x0, y0, x1, y1), c, p in zip(boxes, classes, pins):
        cx0, cy0, cx1, cy1 = max(x0, x), max(y0, y), min(x1, x + size), min(y1, y + size)
        if cx1 <= cx0 or cy1 <= cy0:
            continue
        if (cx1 - cx0) * (cy1 - cy0) < 0.6 * (x1 - x0) * (y1 - y0):
            continue
        kb.append([cx0 - x, cy0 - y, cx1 - x, cy1 - y]); kc.append(c)
        kp.append([{**q, 'xy': [q['xy'][0] - x, q['xy'][1] - y]} for q in p])
    return kb, kc, kp


# ------------------------------------------------------------------ main
def heldout_projects():
    manifest = ROOT / 'tools/eval/wiring_gt/cases/manifest.json'
    if not manifest.exists():
        return set()
    cases = json.loads(manifest.read_text(encoding='utf-8'))['cases']
    return {c['project'] for c in cases if c['group'] in ('heldout', 'separate')}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--sources', type=Path, nargs='*', default=None, help='folders searched for .kicad_sch (default: KiCad demos)')
    ap.add_argument('--variants', type=int, default=4, help='augmented copies per sheet')
    ap.add_argument('--val-projects', type=int, default=4)
    ap.add_argument('--limit', type=int, default=0, help='debug: only this many sheets')
    args = ap.parse_args()
    demos = Path(kicad_cli()).parents[1] / 'share' / 'kicad' / 'demos'
    sources = args.sources or [demos]
    sheets = []
    for src in sources:
        for sch in sorted(src.rglob('*.kicad_sch')):
            project = next((p for p in sch.parents if list(p.glob('*.kicad_pro'))), sch.parent)
            rel = project.relative_to(demos).as_posix() if demos in project.parents or project == demos else f'{src.name}/{project.relative_to(src).as_posix()}'
            sheets.append((sch, rel))
    test = heldout_projects()
    others = sorted({p for _, p in sheets if p not in test}, key=lambda p: hashlib.sha256((SEED + p).encode()).hexdigest())
    val = set(others[:args.val_projects])
    split_of = lambda p: 'test' if p in test else 'val' if p in val else 'train'
    if args.limit:
        sheets = sheets[:args.limit]
    rng = np.random.default_rng(7)
    counts, images, skipped = defaultdict(Counter), Counter(), Counter()
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='detector-') as td:
        for index, (sch, project) in enumerate(sheets):
            split = split_of(project)
            try:
                size_mm, items = sheet_items(sch)
            except Exception as exc:
                skipped['parse'] += 1; print('skip parse', sch.name, type(exc).__name__, flush=True); continue
            labelled = [i for i in items if i[0]]
            skipped['unlabelled_symbols'] += sum(1 for i in items if not i[0])
            if len([i for i in labelled if i[0] != 'junction']) < 2:
                skipped['few_symbols'] += 1; continue
            colour = index % 3 == 0
            local = Path(td) / f'{index}.png'
            shutil.copytree(sch.parent, Path(td) / f'p{index}', dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns('*.kicad_pcb', '*.step', '*.wrl', '*.zip', '3d*', '*-backups', '*.pdf'))
            rendered = render(Path(td) / f'p{index}' / sch.name, local, colour)
            if rendered is None:
                skipped['render'] += 1; print('skip render', sch.name, flush=True); continue
            gray, width_mm = rendered
            px = gray.shape[1] / width_mm                       # pixels per mm on this page
            boxes = np.array([[v * px for v in i[1]] for i in labelled], np.float32)
            classes = [i[0] for i in labelled]
            pins = [[{'number': p['number'], 'name': p['name'], 'xy': [p['xy'][0] * px, p['xy'][1] * px]} for p in i[2]] for i in labelled]
            stem = re.sub(r'[^A-Za-z0-9]+', '_', f'{project}_{sch.stem}')[:80]
            for v in range(args.variants + 1):
                if v == 0:
                    img, b, quality, tags = gray, boxes.copy(), 92, ['clean']
                else:
                    img, b, quality, tags = augment(gray, boxes, rng)
                h, w = img.shape
                factor = img.shape[1] / gray.shape[1]
                vpins = [[{**q, 'xy': [q['xy'][0] * factor, q['xy'][1] * factor]} for q in p] for p in pins]
                windows = tiles(w, h, TILE)
                if v == 0 or rng.random() < 0.5:
                    windows = windows + [None]                  # whole page, letterboxed by YOLO
                for t, window in enumerate(windows):
                    if window is None:
                        kb, kc, kp, crop = b.tolist(), classes, vpins, img
                    else:
                        x, y = window
                        kb, kc, kp = crop_boxes(b, classes, vpins, x, y, TILE, w, h)
                        crop = img[y:y + TILE, x:x + TILE]
                        if not kb and rng.random() > 0.1:
                            continue
                    name = f'{stem}_v{v}_t{t}'
                    write_example(args.out, split, name, crop, kb, kc, quality,
                                  {'source': project, 'sheet': sch.name, 'aug': tags, 'pins': kp, 'classes': kc})
                    images[split] += 1
                    counts[split].update(kc)
            print(f'[{index + 1}/{len(sheets)}] {split:5s} {project}/{sch.name}: {len(labelled)} boxes, images so far {sum(images.values())}', flush=True)
    (args.out / 'data.yaml').write_text('path: .\ntrain: images/train\nval: images/val\ntest: images/test\n'
                                        f'names: {json.dumps(CLASSES)}\n', encoding='utf-8')
    stats = {'images': dict(images), 'instances': {s: dict(c) for s, c in counts.items()}, 'skipped': dict(skipped),
             'test_projects': sorted(test), 'val_projects': sorted(val), 'classes': CLASSES, 'tile': TILE, 'dpi': DPI}
    (args.out / 'stats.json').write_text(json.dumps(stats, indent=1), encoding='utf-8')
    print(json.dumps(stats['images']), json.dumps(stats['skipped']))


if __name__ == '__main__':
    main()
