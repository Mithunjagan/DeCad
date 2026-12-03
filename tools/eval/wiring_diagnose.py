"""Classify every wrong connection of a recognized sheet against full-netlist truth.

Errors are counted as minimum edits: a truth net split into k recognized pieces is k-1
"missing" errors, a recognized net joining k truth nets is k-1 "false merge" errors.
Each error gets one cause, using the recognizer's own geometry (pin anchors, traced
wires, labels, component bodies):

  unattached_end    a truth pin with no recognized pin anchor or no net (wire end not on a pin)
  wrong_pin         pin number misread: the ref carries a pin the truth does not have, or the
                    merge/split is explained by a neighbouring pin number of the same part
  net_label         split between two different printed names, or merge through a shared label
  junction_crossing split where the two pieces' wires touch (missed junction / T), or merge of
                    two truth nets on one traced conductor (crossing read as junction)
  text_outline      merge whose conductor runs through a part body or a text label box
  missing_segment   split where the pieces' wires never come close (a wire gap)
  other_merge       merge of different traced conductors by repair/healing rules

Scores are raw (no R/C/L terminal swaps). Pins outside the truth universe are reported
separately. In full mode, wiring_metric includes them when counting false pairs.

  backend/.venv/Scripts/python.exe tools/eval/wiring_diagnose.py <truth.json> <recognized.json>
"""
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_eval import norm_ref  # noqa: E402

AUTO = re.compile(r'^(N\$?\d+|N\d+_\d+|N_.*|NET_?\d+|SPLIT_\d+|REVIEW_\d+|UNCONNECTED.*|NET-.*|N_UNCLAIMED.*)$', re.I)
CAUSES = ('unattached_end', 'wrong_pin', 'net_label', 'junction_crossing', 'text_outline', 'missing_segment', 'other_merge')


def key(ref, pin):
    return f'{norm_ref(str(ref).upper())}.{pin}'


def real_label(name):
    return bool(name) and not AUTO.match(name)


def seg_distance(p, a, b):
    (x, y), (x0, y0), (x1, y1) = p, a, b
    dx, dy = x1 - x0, y1 - y0
    length = dx * dx + dy * dy
    t = 0 if not length else max(0, min(1, ((x - x0) * dx + (y - y0) * dy) / length))
    return math.hypot(x - x0 - t * dx, y - y0 - t * dy)


def segments_touch(sa, sb, tolerance):
    return any(seg_distance(p, *s2) <= tolerance for s1, s2 in ((sa, sb), (sb, sa)) for p in s1)


def crosses_box(segment, box, shrink):
    (x0, y0), (x1, y1) = segment
    bx0, by0, bx1, by1 = box[0] + shrink, box[1] + shrink, box[2] - shrink, box[3] - shrink
    if bx0 >= bx1 or by0 >= by1:
        return False
    if max(x0, x1) < bx0 or min(x0, x1) > bx1 or max(y0, y1) < by0 or min(y0, y1) > by1:
        return False
    return True  # wires are axis-aligned; bbox overlap means the conductor runs inside the box


def diagnose(truth, circuit):
    circuit = circuit.get('circuit', circuit)
    meta = circuit.get('image_metadata', {})
    ch = float(meta.get('character_height') or 30)
    truth_nets = {name: {key(*p.rsplit('.', 1)) for p in pins} for name, pins in truth['nets'].items()}
    universe = set().union(*truth_nets.values()) if truth_nets else set()
    t_of = {p: name for name, pins in truth_nets.items() for p in pins}
    truth_refs = {norm_ref(r.upper()) for r in truth['components']}
    r_nets = []
    for net in circuit['nets']:
        r_nets.append({'name': net['name'], 'source': net.get('source'), 'pins': {key(n['ref'], n['pin']) for n in net['nodes']}})
    r_of = {p: i for i, net in enumerate(r_nets) for p in net['pins'] if p in universe}
    outside = sorted({p for net in r_nets for p in net['pins'] if p not in universe})
    outside_refs = Counter('known_part' if p.rsplit('.', 1)[0] in truth_refs else 'unknown_part' for p in outside)
    anchors = {key(a['ref'], a['pin']): a for a in meta.get('pin_anchors', [])}
    wires_by_root = defaultdict(list)
    for w in meta.get('wires', []):
        if not w.get('bus') and w.get('traced_physical_net') is not None:
            wires_by_root[w['traced_physical_net']].append((tuple(w['p0']), tuple(w['p1'])))
    boxes = [b for b in meta.get('component_bodies', []) if isinstance(b, list) and len(b) == 4]
    boxes += [l['bbox'] for l in meta.get('external_labels', []) if l.get('bbox')]
    ref_pins = defaultdict(set)
    for net in r_nets:
        for p in net['pins']:
            ref_pins[p.rsplit('.', 1)[0]].add(p)

    def roots(pins):
        return {anchors[p].get('physical_net') for p in pins if p in anchors and anchors[p].get('physical_net') is not None}

    def misnumbered(pin):
        ref = pin.rsplit('.', 1)[0]
        return any(q not in universe for q in ref_pins.get(ref, ()))

    errors = []
    # Splits: a truth net spread over several recognized nets or left unassigned.
    for name, pins in truth_nets.items():
        if len(pins) < 2:
            continue
        groups = defaultdict(set)
        for p in pins:
            groups[r_of.get(p)].add(p)
        assigned = sorted((g for k, g in groups.items() if k is not None), key=len, reverse=True)
        main = assigned[0] if assigned else set()
        main_index = r_of.get(next(iter(main))) if main else None
        for p in sorted(groups.get(None, ())):
            cause = 'wrong_pin' if misnumbered(p) and p not in anchors else 'unattached_end'
            errors.append({'kind': 'missing', 'cause': cause, 'truth_net': name, 'pins': [p], 'pairs': len(pins) - 1})
        for piece in assigned[1:]:
            index = r_of[next(iter(piece))]
            a, b = r_nets[index]['name'], r_nets[main_index]['name']
            if real_label(a) and real_label(b) and a.upper() != b.upper():
                cause = 'net_label'
            elif all(misnumbered(p) for p in piece) and not (roots(piece) & roots(main)):
                cause = 'wrong_pin'
            else:
                segs_a = [s for r in roots(piece) for s in wires_by_root[r]]
                segs_b = [s for r in roots(main) for s in wires_by_root[r]]
                touch = any(segments_touch(s1, s2, 1.2 * ch) for s1 in segs_a for s2 in segs_b) if segs_a and segs_b else False
                cause = 'junction_crossing' if touch or (roots(piece) & roots(main)) else 'missing_segment'
            errors.append({'kind': 'missing', 'cause': cause, 'truth_net': name, 'pins': sorted(piece),
                           'found_nets': [a, b], 'pairs': len(piece) * (len(pins) - len(piece))})
    # Merges: a recognized net joining pins of several truth nets.
    for net in r_nets:
        inside = [p for p in net['pins'] if p in universe]
        parts = defaultdict(set)
        for p in inside:
            parts[t_of[p]].add(p)
        if len(parts) < 2:
            continue
        ordered = sorted(parts.items(), key=lambda kv: len(kv[1]), reverse=True)
        main_name, main = ordered[0]
        for tname, piece in ordered[1:]:
            shared = roots(piece) & roots(main)
            if all(misnumbered(p) or any(q in truth_nets[main_name] for q in ref_pins.get(p.rsplit('.', 1)[0], ())) and p not in anchors for p in piece):
                cause = 'wrong_pin'
            elif not shared and (net['source'] == 'net_label' or real_label(net['name'])):
                cause = 'net_label'
            elif shared:
                segs = [s for r in shared for s in wires_by_root[r]]
                cause = 'text_outline' if any(crosses_box(s, b, 0.6 * ch) for s in segs for b in boxes) else 'junction_crossing'
            else:
                cause = 'other_merge'
            errors.append({'kind': 'merge', 'cause': cause, 'found_net': net['name'], 'truth_nets': [main_name, tname],
                           'pins': sorted(piece), 'pairs': len(piece) * len(main)})
    counts = Counter(e['cause'] for e in errors)
    pairs = Counter()
    for e in errors:
        pairs[e['cause']] += e['pairs']
    return {'errors': len(errors), 'by_cause': {c: counts.get(c, 0) for c in CAUSES},
            'pairs_by_cause': {c: pairs.get(c, 0) for c in CAUSES},
            'pins_outside_truth': len(outside), 'pins_outside_truth_by_part': dict(outside_refs), 'detail': errors}


if __name__ == '__main__':
    result = diagnose(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')),
                      json.loads(Path(sys.argv[2]).read_text(encoding='utf-8')))
    detail = result.pop('detail')
    print(json.dumps(result, indent=1))
    if '-v' in sys.argv:
        for e in detail:
            print(e)
