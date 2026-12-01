"""DRAFT tests for tools/eval/wiring_metric.py (proposal/wiring-metric)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wiring_metric import wiring_scores


def graph(*nets, components=()):
    return {'components': [{'ref': r, 'value': 'X'} for r in components],
            'nets': [{'name': f'N{i}', 'nodes': [dict(zip(('ref', 'pin'), p.split('.'))) for p in net]}
                     for i, net in enumerate(nets)]}


FULL = {'components': {'U1': '74F00', 'R1': '1K00', 'R2': '1K00'},
        'nets': {'A': ['U1.1', 'R1.1'], 'B': ['R1.2', 'R2.1'], 'C': ['R2.2', 'U1.2']}}


def test_identical_full_graph_is_exact():
    result = wiring_scores(FULL, graph(['U1.1', 'R1.1'], ['R1.2', 'R2.1'], ['R2.2', 'U1.2']))
    assert result['mode'] == 'full' and result['fully_exact_graph']
    assert result['raw']['pair_f1'] == 1.0


def test_merged_nets_lose_precision_not_recall():
    result = wiring_scores(FULL, graph(['U1.1', 'R1.1', 'R1.2', 'R2.1'], ['R2.2', 'U1.2']))
    raw = result['raw']
    assert raw['pair_recall'] == 1.0 and raw['pin_pairs_wrong'] == 4 and not result['fully_exact_graph']


def test_resistor_swap_counts_only_in_tolerant_score():
    swapped = graph(['U1.1', 'R1.2'], ['R1.1', 'R2.1'], ['R2.2', 'U1.2'], components=('U1', 'R1', 'R2'))
    result = wiring_scores(FULL, swapped)
    assert result['raw']['pin_pairs_correct'] == 1
    assert result['swap_tolerant']['pair_f1'] == 1.0 and result['swap_tolerant']['swapped_refs'] == ['R1']


def test_distinct_checkpoint_labels_leave_pair_scores_undefined():
    gt = {'components': {'U1': '74F00'}, 'pins': {'U1.1': 'DD1', 'U1.2': 'DD2'}}
    result = wiring_scores(gt, graph(['U1.1'], ['U1.2']))
    assert result['raw']['pair_f1'] is None and result['raw']['nets_exact'] == 2


def test_checkpoint_ground_truth_is_restricted_and_ignores_other_pins():
    gt = {'components': {'U1': '74F00'}, 'pins': {'U1.1': 'DD1', 'U1.2': 'DD1', 'U1.3': 'DD2'}}
    found = graph(['U1.1', 'U1.2', 'U9.9'], ['U1.3', 'U8.1'])
    result = wiring_scores(gt, found)
    assert result['mode'] == 'restricted_to_checkpoints' and result['fully_exact_graph'] is None
    assert result['raw']['pair_precision'] == 1.0 and result['raw']['nets_exact'] == 2


def test_full_graph_charges_pairs_with_unexpected_pins_and_classifies_identities():
    found = graph(['U1.1', 'R1.1', 'U9.9', 'R1.7'], ['R1.2', 'R2.1', 'R2.2'])
    result = wiring_scores(FULL, found)
    raw = result['raw']
    assert raw['pin_pairs_found'] == 9 and raw['pin_pairs_correct'] == 2
    assert raw['pin_pairs_wrong'] == 7 and raw['pin_pairs_missing'] == 1
    assert raw['wrongly_merged_nets'] == 1 and raw['pins_missing'] == 1
    assert raw['absent_part_pins'] == ['U9.9']
    assert raw['unlisted_number_pins'] == ['R1.7']
    assert not result['fully_exact_graph']


def test_extra_singleton_keeps_pair_score_but_prevents_full_graph_match():
    found = graph(['U1.1', 'R1.1'], ['R1.2', 'R2.1'], ['R2.2', 'U1.2'], ['U9.9'])
    result = wiring_scores(FULL, found)
    assert result['raw']['pair_f1'] == 1.0
    assert not result['fully_exact_graph']
