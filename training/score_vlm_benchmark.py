"""Score held-local partial ground truth; no predictions become training targets."""
import argparse
import json
from pathlib import Path
from benchmark_vlm import parse_response


def score(report, targets):
    assert targets and len({row['id'] for row in targets})==len(targets)
    assert all(row['review']!='pending' and not row['training_allowed'] for row in targets)
    part_total=sum(row['part_text'] is not None for row in targets)
    pin_total=sum(len(row['pin_nets']) for row in targets)
    result={'scope':'requested component markings and annotated physical-pin net labels only',
            'whole_netlist_accuracy':None,'blind_component_detection_tested':False,
            'production_model_changed':False,'models':[]}
    normalize=lambda value: ''.join(value.upper().split()) if isinstance(value,str) else None
    for model in report['models']:
        rows={row['id']:row for row in model['predictions']}
        checks=[];extra=0
        for target in targets:
            row=rows.get(target['id'],{})
            valid=bool(row.get('valid_json'))
            value=row.get('prediction',{}) if valid else {}
            # Revalidate the retained raw response with the local strict parser;
            # older GPU runtimes may have accepted duplicate pin keys.
            if 'raw' in row:
                try:value=parse_response(row['raw']);valid=True
                except (ValueError,TypeError):value={};valid=False
            predicted=value.get('pin_nets',{})
            pins={pin:normalize(predicted.get(pin))==normalize(truth)
                  for pin,truth in target['pin_nets'].items()}
            extra+=len(set(predicted)-set(target['pin_nets']))
            checks.append({'id':target['id'],'valid_json':valid,
                           'part_correct':normalize(value.get('part_text'))==normalize(target['part_text'])
                             if target['part_text'] is not None else None,
                           'labelled_pin_checks':pins})
        result['models'].append({'model':model['model'],'revision':model['revision'],
                'runtime_status':model['status'],'completed_cases':len(rows),
                'expected_cases':len(targets),'valid_json_cases':sum(row['valid_json'] for row in checks),
                'part_matches':sum(row['part_correct'] is True for row in checks),'part_cases':part_total,
                'labelled_pin_matches':sum(sum(row['labelled_pin_checks'].values()) for row in checks),
                'labelled_pin_cases':pin_total,'additional_unverified_pin_claims':extra,'checks':checks})
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--targets',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    result=score(json.loads(args.report.read_text()),json.loads(args.targets.read_text()))
    args.output.write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
