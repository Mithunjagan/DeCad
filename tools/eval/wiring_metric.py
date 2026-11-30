"""DRAFT (proposal/wiring-metric, not used for acceptance): net-level wiring precision/recall/F1.

Nets are compared as partitions of pins. Two scores are reported separately:
  raw            literal pin numbers, exactly as recognized
  swap_tolerant  R/C/L two-terminal swaps allowed (terminal_equivalence.symmetric_mapping)

Ground truth comes in two forms:
  full        gt['nets'] = {net name: ["U1.3", ...]} - every pin of every net on the sheet
  restricted  gt['pins'] = {"U1.3": "NETNAME", ...} - only the selected checkpoints (S1-S5 today)
In restricted mode both truth and prediction are cut down to the checkpoint pins, so the score
says nothing about pins outside the checkpoints. The report labels the mode.

  python tools/eval/wiring_metric.py tools/eval/ground_truth/S1.json <run>/S1/recognized.json
"""
import argparse
from collections import defaultdict
import itertools
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(ROOT / 'tools/eval'))
from app.terminal_equivalence import symmetric_mapping
from run_eval import norm_ref


def pin_key(ref, pin):
    return f'{norm_ref(ref.upper())}.{pin}'


def truth_graph(gt):
    """(graph, universe, mode). graph uses the recognizer's {'components', 'nets'} shape."""
    if gt.get('nets'):
        nets = {name: sorted(set(pins)) for name, pins in gt['nets'].items()}
        mode = 'full'
    else:
        grouped = defaultdict(set)
        for key, net in gt.get('pins', {}).items():
            grouped[net.upper()].add(key)
        nets = {name: sorted(pins) for name, pins in grouped.items()}
        mode = 'restricted_to_checkpoints'
    universe = set().union(*map(set, nets.values())) if nets else set()
    graph = {'components': [{'ref': ref, 'value': value} for ref, value in gt.get('components', {}).items()],
             'nets': [{'name': name, 'nodes': [dict(zip(('ref', 'pin'), key.rsplit('.', 1))) for key in pins]}
                      for name, pins in nets.items()]}
    return graph, universe, mode


def partition(graph, universe=None):
    """Nets as frozensets of 'REF.PIN', optionally cut down to the universe; empty nets dropped."""
    nets = []
    for net in graph['nets']:
        pins = {pin_key(node['ref'], node['pin']) for node in net['nodes']}
        if universe is not None:
            pins &= universe
        if pins:
            nets.append(frozenset(pins))
    return nets


def pairs(nets):
    return {tuple(sorted(pair)) for net in nets for pair in itertools.combinations(sorted(net), 2)}


def f1(p, r):
    return 2 * p * r / (p + r) if p + r else 0.


def score(truth_nets, found_nets, universe):
    truth_pairs, found_pairs = pairs(truth_nets), pairs(found_nets)
    correct = truth_pairs & found_pairs
    # Undefined (None), not 0, when there is nothing to measure: e.g. checkpoints whose labels are all distinct.
    precision = len(correct) / len(found_pairs) if found_pairs else None
    recall = len(correct) / len(truth_pairs) if truth_pairs else None
    # A truth net counts as recovered when one recognized net, cut to the universe, equals it.
    found_set = set(found_nets)
    multi = [n for n in truth_nets if len(n) > 1]
    covered = set().union(*found_nets) if found_nets else set()
    return {'pin_pairs_truth': len(truth_pairs), 'pin_pairs_found': len(found_pairs),
            'pin_pairs_correct': len(correct), 'pin_pairs_wrong': len(found_pairs - truth_pairs),
            'pair_precision': None if precision is None else round(precision, 4),
            'pair_recall': None if recall is None else round(recall, 4),
            'pair_f1': None if precision is None or recall is None else round(f1(precision, recall), 4),
            'nets_truth': len(truth_nets), 'nets_truth_multi_pin': len(multi),
            'nets_exact': sum(n in found_set for n in truth_nets),
            'multi_pin_nets_exact': sum(n in found_set for n in multi),
            'pins_truth': len(universe), 'pins_assigned': len(universe & covered)}


def wiring_scores(gt, recognized):
    reference, universe, mode = truth_graph(gt)
    truth_nets = partition(reference)
    raw = score(truth_nets, partition(recognized, universe), universe)
    try:
        swapped, receipt = symmetric_mapping(reference, recognized)
        tolerant = score(truth_nets, partition(swapped, universe), universe)
        tolerant['swapped_refs'] = receipt['swapped_refs']
    except ValueError as error:      # more than twelve symmetric devices: not certified
        tolerant = {'error': str(error)}
    return {'mode': mode, 'raw': raw, 'swap_tolerant': tolerant,
            'fully_exact_graph': None if mode != 'full' else raw['nets_exact'] == raw['nets_truth'] and
            raw['pin_pairs_wrong'] == 0 and raw['pins_assigned'] == raw['pins_truth']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('ground_truth', type=Path)
    parser.add_argument('recognized', type=Path)
    args = parser.parse_args()
    print(json.dumps(wiring_scores(json.loads(args.ground_truth.read_text()), json.loads(args.recognized.read_text())), indent=1))
