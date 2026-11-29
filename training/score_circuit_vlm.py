"""Compare complete graph predictions with locally retained original CAD targets.

Reference answers never go to the GPU inference job. Hidden CAD fields/pins
remain a documented limitation of image-versus-native-graph evaluation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools/eval'))
sys.path.insert(0, str(ROOT/'backend'))
from corpus_metrics import score
from native_recognition_gate import retained
from native_pairs import circuit_from_xml, graph_signature
from app.ingestion import Circuit


def evaluate(report, targets, baseline):
    rows = {row['id']: row for row in report['predictions']}
    if len(rows) != len(report['predictions']):
        raise ValueError('Duplicate inference case.')
    if rows.keys() - {t['id'] for t in targets}:
        raise ValueError('Unexpected inference case.')
    result = {'scope':'Complete graph coverage against original CAD; hidden pins/fields may be invisible.',
              'production_model_changed':False, 'release_approved':False,
              'task':report['task'], 'base_model':report['base_model'],
              'training_started':report['training_started'], 'cases':[], 'regressions':[]}
    for target in targets:
        original = ROOT/target['record']
        record = json.loads(original.read_text())
        folder = original.parent
        assert hashlib.sha256((folder/'source.kicad_sch').read_bytes()).hexdigest()==record['source_sha256']
        assert hashlib.sha256((folder/'image.png').read_bytes()).hexdigest()==record['image_sha256']
        native = circuit_from_xml(folder/'netlist.xml')
        truth = target['ground_truth']
        assert graph_signature(native)==graph_signature(Circuit.model_validate(truth))
        row = rows.get(target['id'], {})
        prediction = row.get('graph') if row.get('valid_json') else None
        if row:
            assert row['image_sha256']==record['image_sha256']
        if prediction and prediction['components']:
            Circuit.model_validate(prediction)
        prediction = prediction or {'components':[], 'nets':[]}
        old = json.loads((baseline/target['id']/'recognized.json').read_text())
        errors = retained(truth, old, prediction)
        result['regressions'].extend(target['id']+': '+error for error in errors)
        result['cases'].append({'id':target['id'], 'valid_json':bool(row.get('valid_json')),
                 'error':row.get('error'), 'baseline':score(truth, old),
                 'candidate':score(truth, prediction), 'lost_correct_fact_checks':errors,
                 'source_visual_review':target['visual_scope_review']})
    result['all_expected_cases_returned'] = len(rows)==len(targets)
    result['no_regression_on_evaluated_designs'] = not result['regressions']
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--targets',type=Path,required=True)
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    result=evaluate(json.loads(args.report.read_text()),json.loads(args.targets.read_text()),args.baseline)
    args.output.write_text(json.dumps(result,indent=2))
    for row in result['cases']:
        print(row['id'],json.dumps({name:row[name] for name in ('valid_json','baseline','candidate')}))
    print('REGRESSIONS',result['regressions'])
