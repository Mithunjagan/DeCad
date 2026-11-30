"""Stage-2 wiring: schematic image + symbol boxes -> netlist in the app's Circuit schema (CPU only).

Steps: binarise; keep only long horizontal/vertical strokes (wires; text strokes are short);
blank the inside of every symbol box; turn the wire mask into straight segments; join segments that
touch (T, L, end-to-end); a crossing joins only where a junction dot (detected box or a filled dot
outside symbols) sits on it. Pins are the wire ends that reach a symbol box: two-terminal classes
are numbered 1/2 along their long axis, others counter-clockwise from the top-left (DIP order).
Ground symbols join one GND net; power symbols with the same text join one named net.

Boxes: [{'cls', 'bbox': [x0,y0,x1,y1] px, optional 'ref', 'text', 'pins': [{'number','xy'}]}].
If a box carries true pin points (oracle runs), a wire end takes the nearest true pin number.
Confidence is capped at 0.5: this is a geometry proposal for review.

  python tools/detector/trace_wires.py <image> <boxes.json> [--out circuit.json]
"""
import argparse
import json
import math
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

TWO_TERMINAL = {'resistor', 'capacitor', 'inductor', 'diode', 'led'}
RAILS = {'ground', 'power'}
PREFIX = {'resistor': 'R', 'capacitor': 'C', 'inductor': 'L', 'diode': 'D', 'led': 'D', 'bjt': 'Q', 'mosfet': 'Q',
          'opamp': 'U', 'ic': 'U', 'switch': 'SW', 'connector': 'J'}
CONFIDENCE = 0.5


class DSU:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, i):
        while self.p[i] != i:
            self.p[i] = self.p[self.p[i]]
            i = self.p[i]
        return i

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def binarise(gray):
    import cv2
    _, ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return ink


def stroke_width(ink):
    import cv2
    dist = cv2.distanceTransform((ink > 0).astype(np.uint8), cv2.DIST_L2, 3)
    values = dist[dist > 0]
    return max(1.0, float(np.median(values)) * 2) if values.size else 2.0


def segments(mask, horizontal):
    """Connected runs of a 1-D-opened mask as straight segments (x0, y0, x1, y1)."""
    import cv2
    n, labels, stats, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8), 8)
    out = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if horizontal:
            out.append((float(x), y + h / 2, float(x + w - 1), y + h / 2))
        else:
            out.append((x + w / 2, float(y), x + w / 2, float(y + h - 1)))
    return out


def junction_dots(ink, boxes, stroke):
    """Centres of filled round dots outside symbol boxes (KiCad junctions are ~1 mm discs)."""
    import cv2
    dist = cv2.distanceTransform((ink > 0).astype(np.uint8), cv2.DIST_L2, 5)
    core = (dist >= max(2.5, 1.6 * stroke)).astype(np.uint8)
    n, _, stats, centroids = cv2.connectedComponentsWithStats(core, 8)
    dots = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if w > 6 * stroke or h > 6 * stroke or abs(w - h) > 0.6 * max(w, h):
            continue
        cx, cy = centroids[i]
        if any(b['cls'] not in ('junction',) and b['bbox'][0] < cx < b['bbox'][2] and b['bbox'][1] < cy < b['bbox'][3] for b in boxes):
            continue
        dots.append((float(cx), float(cy)))
    return dots


def point_on(p, s, tol):
    (x, y), (x0, y0, x1, y1) = p, s
    if y0 == y1:      # horizontal
        return min(x0, x1) - tol <= x <= max(x0, x1) + tol and abs(y - y0) <= tol
    return min(y0, y1) - tol <= y <= max(y0, y1) + tol and abs(x - x0) <= tol


def trace(gray, boxes, *, px_per_mm=None, ocr_tokens=(), roles=False, labels=False):
    import cv2
    h, w = gray.shape
    px_per_mm = px_per_mm or w / 297.0
    ink = binarise(gray)
    stroke = stroke_width(ink)
    tol = max(3.0, 1.5 * stroke + 2)
    run = max(8, int(round(1.8 * px_per_mm)))          # shortest wire kept; text strokes are shorter
    parts = [b for b in boxes if b['cls'] != 'junction']
    wires = ink.copy()
    for b in parts:
        x0, y0, x1, y1 = (int(round(v)) for v in b['bbox'])
        wires[max(0, y0 + 1):max(0, y1 - 1), max(0, x0 + 1):max(0, x1 - 1)] = 0
    hmask = cv2.morphologyEx(wires, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (run, 1)))
    vmask = cv2.morphologyEx(wires, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, run)))
    segs = segments(hmask, True) + segments(vmask, False)
    dots = [((b['bbox'][0] + b['bbox'][2]) / 2, (b['bbox'][1] + b['bbox'][3]) / 2) for b in boxes if b['cls'] == 'junction']
    dots += junction_dots(ink, boxes, stroke)
    dsu = DSU(len(segs))
    cell, grid = 64, defaultdict(list)                       # only nearby segments are compared
    for i, s in enumerate(segs):
        for gx in range(int((min(s[0], s[2]) - tol) // cell), int((max(s[0], s[2]) + tol) // cell) + 1):
            for gy in range(int((min(s[1], s[3]) - tol) // cell), int((max(s[1], s[3]) + tol) // cell) + 1):
                grid[gx, gy].append(i)
    pairs = {(i, j) for members in grid.values() for i in members for j in members if i < j}
    for i, j in sorted(pairs):
        a, b = segs[i], segs[j]
        ends_a, ends_b = [(a[0], a[1]), (a[2], a[3])], [(b[0], b[1]), (b[2], b[3])]
        if any(point_on(p, b, tol) for p in ends_a) or any(point_on(p, a, tol) for p in ends_b):
            dsu.union(i, j)                              # T, L or end-to-end contact
            continue
        ha, hb = a[1] == a[3], b[1] == b[3]
        if ha != hb:                                     # interior crossing: joined only at a dot
            hs, vs = (a, b) if ha else (b, a)
            cross = (vs[0], hs[1])
            if point_on(cross, hs, tol) and point_on(cross, vs, tol) and \
                    any(math.hypot(d[0] - cross[0], d[1] - cross[1]) <= 3 * tol for d in dots):
                dsu.union(i, j)
    merged_labels = merge_labels(segs, parts, ocr_tokens, dsu) if labels else {}
    # Wire ends that reach a symbol box are its pins.
    attach = defaultdict(list)                              # box index -> [(x, y, segment)]
    for k, s in enumerate(segs):
        for x, y in ((s[0], s[1]), (s[2], s[3])):
            for bi, b in enumerate(parts):
                x0, y0, x1, y1 = b['bbox']
                if x0 - tol <= x <= x1 + tol and y0 - tol <= y <= y1 + tol:
                    attach[bi].append((x, y, k))
    names, refs = {}, assign_refs(parts, ocr_tokens)
    rail_roots = defaultdict(set)
    nodes = defaultdict(list)                               # root -> [(ref, pin)]
    for bi, b in enumerate(parts):
        points = dedupe(attach.get(bi, []), tol * 2)
        if b['cls'] in RAILS:
            key = 'GND' if b['cls'] == 'ground' else (b.get('text') or f'PWR_{bi}')
            for x, y, k in points:
                rail_roots[key].add(dsu.find(k))
            continue
        for number, (x, y, k) in number_pins(b, points, ink, roles):
            nodes[dsu.find(k)].append((refs[bi], number))
    for key, roots in rail_roots.items():
        roots = list(roots)
        for r in roots[1:]:
            dsu.union(r, roots[0])
        if roots:
            names[dsu.find(roots[0])] = key
    merged = defaultdict(list)
    for root, members in nodes.items():
        merged[dsu.find(root)].extend(members)
    for key, roots in rail_roots.items():
        for r in roots:
            merged.setdefault(dsu.find(r), [])
    nets, seen_pins = [], set()
    for i, (root, members) in enumerate(sorted(merged.items())):
        unique = []
        for ref, pin in members:
            if (ref, pin) not in seen_pins:
                seen_pins.add((ref, pin))
                unique.append({'ref': ref, 'pin': pin, 'confidence': CONFIDENCE, 'source': 'wire_trace'})
        if unique:
            nets.append({'name': names.get(root, f'N{i + 1}'), 'nodes': unique, 'confidence': CONFIDENCE, 'source': 'wire_trace'})
    names_used = set()
    for net in nets:                                        # rail names can repeat after merging; keep unique
        base, n = net['name'], 1
        while net['name'] in names_used:
            n += 1
            net['name'] = f'{base}_{n}'
        names_used.add(net['name'])
    components = [{'ref': refs[bi], 'value': b.get('text') or b['cls'].upper(), 'x': round(((b['bbox'][0] + b['bbox'][2]) / 2) / w, 4),
                   'y': round(((b['bbox'][1] + b['bbox'][3]) / 2) / h, 4)} for bi, b in enumerate(parts) if b['cls'] not in RAILS]
    return {'components': components, 'nets': nets, 'sheet_aspect': round(w / h, 4),
            'warnings': ['Stage-2 geometry trace: symbol boxes + wire skeleton; pin numbers are inferred from position. '
                         'Confidence capped at 0.5; review every connection.'],
            'review_flags': [f"{refs[bi]}: pin roles not decided from the drawing; numbers inferred from position."
                             for bi, b in enumerate(parts) if b.get('_role_flag')],
            'image_metadata': {'recognizer': 'stage2_trace', 'label_merges': merged_labels, 'segments': len(segs), 'junction_dots': len(dots),
                               'stroke_px': round(stroke, 2)}}


def seg_distance(box, s):
    """Gap between a text box and an axis-aligned segment (0 when they overlap)."""
    x0, y0, x1, y1 = box
    sx0, sx1, sy0, sy1 = min(s[0], s[2]), max(s[0], s[2]), min(s[1], s[3]), max(s[1], s[3])
    dx = max(0.0, sx0 - x1, x0 - sx1)
    dy = max(0.0, sy0 - y1, y0 - sy1)
    return math.hypot(dx, dy)


def merge_labels(segs, parts, tokens, dsu):
    """Same-text net labels are one net: join the wires each label sits on. Returns {text: labels joined}."""
    by_text = defaultdict(list)
    for t in tokens or ():
        text = re.sub(r'\s+', '', str(t.get('text', ''))).upper()
        if len(text) < 2 or text.isdigit() or t.get('conf', 1) < 0.6:
            continue
        x0, y0, x1, y1 = t['bbox']
        height = max(4.0, min(x1 - x0, y1 - y0))
        grow = 0.25
        if any(b['bbox'][0] - grow * (b['bbox'][2] - b['bbox'][0]) < x1 and x0 < b['bbox'][2] + grow * (b['bbox'][2] - b['bbox'][0]) and
               b['bbox'][1] - grow * (b['bbox'][3] - b['bbox'][1]) < y1 and y0 < b['bbox'][3] + grow * (b['bbox'][3] - b['bbox'][1])
               for b in parts):
            continue                                          # text beside a part is its reference/value, not a label
        near = sorted((seg_distance(t['bbox'], s), k) for k, s in enumerate(segs))
        near = [k for d, k in near[:2] if d <= 0.8 * height]
        if near:
            by_text[text].append(near[0])
    joined = {}
    for text, members in by_text.items():
        if len(members) < 2:
            continue
        for k in members[1:]:
            dsu.union(k, members[0])
        joined[text] = len(members)
    return joined


def dedupe(points, radius):
    out = []
    for p in points:
        if all(math.hypot(p[0] - q[0], p[1] - q[1]) > radius for q in out):
            out.append(p)
    return out


# Role -> pin number by the usual KiCad conventions (diode K=1 A=2; Q_*_BCE; Q_*MOS_GDS; 8-pin op-amp unit A).
ROLE_NUMBER = {'diode': {'K': '1', 'A': '2'}, 'led': {'K': '1', 'A': '2'}, 'bjt': {'B': '1', 'C': '2', 'E': '3'},
               'mosfet': {'G': '1', 'D': '2', 'S': '3'}, 'opamp': {'OUT': '1', '-': '2', '+': '3', 'V-': '4', 'V+': '8'}}


def _crop(ink, box):
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    return ink[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] > 0, max(0, x0), max(0, y0)


def _side(box, p):
    x0, y0, x1, y1 = box
    d = {'left': abs(p[0] - x0), 'right': abs(p[0] - x1), 'top': abs(p[1] - y0), 'bottom': abs(p[1] - y1)}
    return min(d, key=d.get)


def pin_roles(cls, box, points, ink):
    """{role: point} from the symbol's own ink, or None when the drawing does not decide it (flagged)."""
    patch, ox, oy = _crop(ink, box)
    if patch.size == 0:
        return None
    if cls in ('diode', 'led') and len(points) == 2:
        horizontal = patch.shape[1] >= patch.shape[0]
        body = patch if horizontal else patch.T                    # axis along columns
        centre = body.shape[0] // 2
        rows = np.arange(body.shape[0])[:, None]
        off_axis = body & (np.abs(rows - centre) > 2)              # ignore the lead on the centre line
        cols = np.where(off_axis.any(0))[0]
        if len(cols) < 6:
            return None
        extent = np.array([np.ptp(np.where(off_axis[:, c])[0]) if off_axis[:, c].any() else 0 for c in range(body.shape[1])])
        full = np.where(extent >= 0.8 * extent.max())[0]
        if len(full) < 2 or full[-1] - full[0] < 4:
            return None
        a, b = full[0], full[-1]
        span = max(2, int(0.3 * (b - a)))
        near_a, near_b = extent[a + 1:a + span].mean(), extent[b - span:b].mean()
        if abs(near_a - near_b) < 0.15 * max(near_a, near_b, 1):
            return None
        anode_low = near_a > near_b                                 # triangle base (wide) side is the anode
        ordered = sorted(points, key=lambda p: p[0] if horizontal else p[1])
        return {'A': ordered[0], 'K': ordered[-1]} if anode_low else {'K': ordered[0], 'A': ordered[-1]}
    if cls in ('bjt', 'mosfet') and len(points) == 3:
        sides = [_side(box, p) for p in points]
        opposite = {'left': 'right', 'right': 'left', 'top': 'bottom', 'bottom': 'top'}
        lone = []
        for i in range(3):
            j, k = [n for n in range(3) if n != i]
            # The other two leave on one side, or on opposite sides (C/E or D/S at top and bottom).
            if (sides[j] == sides[k] or sides[j] == opposite[sides[k]]) and sides[i] not in (sides[j], sides[k]):
                lone.append(i)
        if len(lone) != 1:
            return None
        control, pair = points[lone[0]], [p for i, p in enumerate(points) if i != lone[0]]
        # The arrowhead (emitter / source) adds ink to its half of the symbol: split the box between the pair.
        along_y = abs(pair[0][1] - pair[1][1]) >= abs(pair[0][0] - pair[1][0])
        cut = (pair[0][1] + pair[1][1]) / 2 if along_y else (pair[0][0] + pair[1][0]) / 2
        margin = 0.06 * ((box[3] - box[1]) if along_y else (box[2] - box[0]))   # skip the base/gate lead on the cut line
        ink_near = []
        for p in pair:
            low = (p[1] if along_y else p[0]) < cut
            lo, hi = (box[1], cut - margin) if along_y and low else (cut + margin, box[3]) if along_y else \
                     (box[0], cut - margin) if low else (cut + margin, box[2])
            half = patch[int(lo - oy):int(hi - oy), :] if along_y else patch[:, int(lo - ox):int(hi - ox)]
            ink_near.append(int(half.sum()))
        if max(ink_near) < 1.08 * max(1, min(ink_near)):
            return None
        heavy, light = (pair[0], pair[1]) if ink_near[0] > ink_near[1] else (pair[1], pair[0])
        return {'B': control, 'E': heavy, 'C': light} if cls == 'bjt' else {'G': control, 'S': heavy, 'D': light}
    if cls == 'opamp' and len(points) >= 3:
        sides = [_side(box, p) for p in points]
        flat = max(('left', 'right', 'top', 'bottom'), key=sides.count)
        if sides.count(flat) != 2:
            return None
        opposite = {'left': 'right', 'right': 'left', 'top': 'bottom', 'bottom': 'top'}[flat]
        inputs = [p for p, s in zip(points, sides) if s == flat]
        outputs = [p for p, s in zip(points, sides) if s == opposite]
        if len(outputs) != 1:
            return None
        horizontal = flat in ('left', 'right')
        x0, y0, x1, y1 = box
        depth = (x1 - x0) if horizontal else (y1 - y0)
        votes = []
        for p in inputs:                                            # '+' has a stroke across the axis, '-' does not
            if horizontal:
                inner = (x0 + 0.12 * depth, x0 + 0.38 * depth) if flat == 'left' else (x1 - 0.38 * depth, x1 - 0.12 * depth)
                win = ink[int(p[1] - 0.08 * (y1 - y0)):int(p[1] + 0.08 * (y1 - y0)), int(inner[0]):int(inner[1])]
                across = win.any(1).sum() if win.size else 0
            else:
                inner = (y0 + 0.12 * depth, y0 + 0.38 * depth) if flat == 'top' else (y1 - 0.38 * depth, y1 - 0.12 * depth)
                win = ink[int(inner[0]):int(inner[1]), int(p[0] - 0.08 * (x1 - x0)):int(p[0] + 0.08 * (x1 - x0))]
                across = win.any(0).sum() if win.size else 0
            votes.append(int(across))
        if votes[0] == votes[1]:
            return None
        plus, minus = (inputs[0], inputs[1]) if votes[0] > votes[1] else (inputs[1], inputs[0])
        roles = {'+': plus, '-': minus, 'OUT': outputs[0]}
        rails = [p for p, s in zip(points, sides) if s not in (flat, opposite)]
        for p in rails:                                             # supply nearer the '+' input is V+
            near_plus = math.hypot(p[0] - plus[0], p[1] - plus[1]) < math.hypot(p[0] - minus[0], p[1] - minus[1])
            roles['V+' if near_plus and 'V+' not in roles else 'V-'] = p
        return roles
    return None


def number_pins(box, points, ink=None, roles=False):
    """[(pin number, point)] for one symbol box."""
    if not points:
        return []
    if roles and ink is not None and box['cls'] in ROLE_NUMBER and not box.get('pins'):
        found = pin_roles(box['cls'], box['bbox'], points, ink)
        box['_roles'] = found
        if found:
            return [(ROLE_NUMBER[box['cls']][role], point) for role, point in found.items()]
        box['_role_flag'] = True                                    # undecided: fall back, flagged for review
    if box.get('pins'):                                     # oracle: nearest true pin point
        out = []
        for x, y, k in points:
            best = min(box['pins'], key=lambda p: math.hypot(p['xy'][0] - x, p['xy'][1] - y))
            out.append((str(best['number']), (x, y, k)))
        return out
    x0, y0, x1, y1 = box['bbox']
    if box['cls'] in TWO_TERMINAL:
        axis = 0 if (x1 - x0) >= (y1 - y0) else 1
        ordered = sorted(points, key=lambda p: p[axis])
        return [('1', ordered[0]), ('2', ordered[-1])] if len(ordered) > 1 else [('1', ordered[0])]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

    def side(p):
        d = {'left': abs(p[0] - x0), 'bottom': abs(p[1] - y1), 'right': abs(p[0] - x1), 'top': abs(p[1] - y0)}
        return min(d, key=d.get)
    order = {'left': 0, 'bottom': 1, 'right': 2, 'top': 3}
    key = {'left': lambda p: p[1], 'bottom': lambda p: p[0], 'right': lambda p: -p[1], 'top': lambda p: -p[0]}
    ordered = sorted(points, key=lambda p: (order[side(p)], key[side(p)](p)))
    return [(str(i + 1), p) for i, p in enumerate(ordered)]


def assign_refs(parts, ocr_tokens):
    """Reference per box: given ref, else nearest OCR designator text, else PREFIX_n (schema-valid placeholder)."""
    refs, used, counters = {}, set(), defaultdict(int)
    for bi, b in enumerate(parts):
        ref = b.get('ref')
        if not ref and ocr_tokens:
            x0, y0, x1, y1 = b['bbox']
            cx, cy, reach = (x0 + x1) / 2, (y0 + y1) / 2, 1.5 * math.hypot(x1 - x0, y1 - y0)
            options = [(math.hypot((t['bbox'][0] + t['bbox'][2]) / 2 - cx, (t['bbox'][1] + t['bbox'][3]) / 2 - cy), t['text'].upper())
                       for t in ocr_tokens if re.fullmatch(r'[A-Z]{1,3}\d{1,4}', t['text'].upper())]
            options = [o for o in options if o[0] <= reach and o[1] not in used]
            ref = min(options)[1] if options else None
        if not ref or not re.fullmatch(r'[A-Z][A-Z0-9_]*\d+', ref) or ref in used:
            prefix = PREFIX.get(b['cls'], 'X')
            counters[prefix] += 1
            while f'{prefix}_{counters[prefix]}' in used:
                counters[prefix] += 1
            ref = f'{prefix}_{counters[prefix]}'
        used.add(ref)
        refs[bi] = ref
    return refs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('image', type=Path)
    ap.add_argument('boxes', type=Path)
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    import cv2
    gray = cv2.imread(str(args.image), cv2.IMREAD_GRAYSCALE)
    circuit = trace(gray, json.loads(args.boxes.read_text(encoding='utf-8')))
    text = json.dumps(circuit, indent=1)
    (args.out.write_text(text, encoding='utf-8') if args.out else print(text))


if __name__ == '__main__':
    main()
