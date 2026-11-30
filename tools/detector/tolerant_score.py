"""Swap-tolerant wiring score, reported NEXT TO the raw wiring_metric score (which is unchanged).

Two-terminal symmetric parts (R, C, L, switches, fuses, ferrites, pots' end terminals are not
included) may have pins 1/2 swapped; diode/LED polarity stays strict. For each such part the swap
is chosen to maximise correct pin pairs (coordinate ascent, so it is never worse than raw).
Parts are recognised from the truth reference prefix.

  python tools/detector/tolerant_score.py <truth.json> <circuit.json>
"""
import itertools
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

SYMMETRIC = re.compile(r'^(R|C|L|SW|S|F|FB|FUSE|RN)\d+$', re.I)


def pairs_of(nets):
    return {tuple(sorted(p)) for net in nets for p in itertools.combinations(sorted(net), 2)}


def score(truth, circuit):
    truth_nets = [set(p) for p in truth['nets'].values()]
    truth_pairs = pairs_of(truth_nets)
    universe = set().union(*truth_nets) if truth_nets else set()
    found = [[f"{n['ref']}.{n['pin']}" for n in net['nodes']] for net in circuit['nets']]
    found = [[p for p in net if p in universe] for net in found]
    two_pin = defaultdict(set)
    for net in found:
        for p in net:
            ref, pin = p.rsplit('.', 1)
            if SYMMETRIC.match(ref) and pin in ('1', '2'):
                two_pin[ref].add(pin)
    swaps = set()

    def relabel(p):
        ref, pin = p.rsplit('.', 1)
        return f"{ref}.{'2' if pin == '1' else '1'}" if ref in swaps and pin in ('1', '2') else p

    def correct_for(ref):
        """Correct pairs touching this part's pins under the current swaps."""
        total = 0
        for net in found:
            labels = [relabel(p) for p in net]
            mine = [q for q, p in zip(labels, net) if p.rsplit('.', 1)[0] == ref]
            for a in mine:
                total += sum(1 for b in labels if b != a and tuple(sorted((a, b))) in truth_pairs)
        return total

    for _ in range(3):
        changed = False
        for ref in sorted(two_pin):
            before = correct_for(ref)
            swaps.symmetric_difference_update({ref})
            if correct_for(ref) > before:
                changed = True
            else:
                swaps.symmetric_difference_update({ref})
        if not changed:
            break
    found_pairs = pairs_of([[relabel(p) for p in net] for net in found])
    correct = len(found_pairs & truth_pairs)
    p = correct / len(found_pairs) if found_pairs else 0.0
    r = correct / len(truth_pairs) if truth_pairs else 0.0
    return {'correct': correct, 'found': len(found_pairs), 'truth': len(truth_pairs), 'swapped': len(swaps),
            'precision': round(p, 4), 'recall': round(r, 4), 'f1': round(2 * p * r / (p + r), 4) if p + r else 0.0}


if __name__ == '__main__':
    print(json.dumps(score(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')),
                           json.loads(Path(sys.argv[2]).read_text(encoding='utf-8')))))
