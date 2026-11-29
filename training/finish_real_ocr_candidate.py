"""Freeze validation routing, evaluate held-out crops, and export an inactive candidate.

Called after train_real_ocr.py --defer-test. No training or threshold search uses
test labels. Both unrestricted diagnostic and existing app-scoped routes are
reported; neither route is activated by this script.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

import schematic_ocr as ocr
from train_real_ocr import load_dataset


def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def app_scope(text, domain):
    pattern = r'74[A-Z]{0,5}\d{1,4}[A-Z0-9]*' if domain == 'printed' else r'[+-]?(?:\d+(?:\.\d+)?|\.\d+)[VAFH]'
    return bool(re.fullmatch(pattern, text))


def compare(before, after, low, high, scoped):
    checks = []
    for old, new in zip(before, after):
        assert old['sample_id'] == new['sample_id'] and old['truth'] == new['truth']
        use = old['confidence'] < low and new['confidence'] >= high
        if scoped:
            use = use and app_scope(new['prediction'], old['domain'])
        prediction = new['prediction'] if use else old['prediction']
        checks.append({**old, 'baseline': old['prediction'], 'candidate': new['prediction'],
                       'candidate_confidence': new['confidence'], 'ensemble': prediction,
                       'baseline_correct': old['prediction'] == old['truth'],
                       'ensemble_correct': prediction == old['truth']})
    summary = {'cases': len(checks), 'baseline_exact': sum(r['baseline_correct'] for r in checks),
               'ensemble_exact': sum(r['ensemble_correct'] for r in checks),
               'lost_correct_cases': [r['sample_id'] for r in checks if r['baseline_correct'] and not r['ensemble_correct']],
               'gained_correct_cases': [r['sample_id'] for r in checks if not r['baseline_correct'] and r['ensemble_correct']],
               'changed_incorrect_to_incorrect': sum(r['baseline'] != r['ensemble'] and not r['baseline_correct'] and not r['ensemble_correct'] for r in checks),
               'scope_policy': 'app_scoped' if scoped else 'confidence_only',
               'routing': {'baseline_max': low, 'candidate_min': high},
               'production_model_changed': False, 'release_approved': False}
    summary['by_domain'] = {domain: {'cases': sum(r['domain'] == domain for r in checks),
                                    'baseline_exact': sum(r['domain'] == domain and r['baseline_correct'] for r in checks),
                                    'ensemble_exact': sum(r['domain'] == domain and r['ensemble_correct'] for r in checks)}
                            for domain in sorted({r['domain'] for r in checks})}
    return {'summary': summary, 'checks': checks}


def finish(dataset, baseline, output):
    import torch
    assert torch.cuda.is_available(), 'CUDA is required for this bounded evaluation.'
    torch.set_num_threads(2)
    data = load_dataset(dataset)
    model = ocr.build_model().cuda().eval()

    def predict(path, split):
        model.load_state_dict(torch.load(path, map_location='cuda:0', weights_only=True))
        rows = []
        with torch.inference_mode():
            for image, truth, identity, domain in data[split]:
                probability = model(ocr.batchify([image]).cuda())[0].softmax(-1)
                text, confidence, previous = [], [], 0
                for index, value in zip(probability.argmax(-1).tolist(), probability.max(-1).values.tolist()):
                    if index and index != previous:
                        text.append(ocr.CHARS[index - 1])
                        confidence.append(value)
                    previous = index
                rows.append({'sample_id': identity, 'truth': truth, 'domain': domain,
                             'prediction': ''.join(text), 'confidence': min(confidence) if confidence else 0.0})
        return rows

    old = predict(baseline / 'model.pt', 'validation')
    candidates = [output / 'last.pt']
    if (output / 'selected.pt').exists():
        candidates.append(output / 'selected.pt')
    evaluated = []
    for checkpoint in candidates:
        new = predict(checkpoint, 'validation')
        routes = []
        for scoped in (True, False):
            safe = []
            for low in (.2, .4, .6, .8, .9, .95):
                for high in (.9, .95, .98, .99, .995):
                    result = compare(old, new, low, high, scoped)['summary']
                    if not result['lost_correct_cases']:
                        safe.append(result)
            best = max(safe, key=lambda r: (len(r['gained_correct_cases']), -r['changed_incorrect_to_incorrect'],
                                           -r['routing']['baseline_max'], r['routing']['candidate_min'])) if safe else None
            routes.append(best)
        evaluated.append({'checkpoint': checkpoint.name, 'routes': routes})
    selected = max(evaluated, key=lambda r: (len(r['routes'][0]['gained_correct_cases']) if r['routes'][0] else -1,
                                            len(r['routes'][1]['gained_correct_cases']) if r['routes'][1] else -1))
    frozen = {'protocol': 'one_crop_at_a_time_desktop_greedy_decode', 'split': 'validation',
              'checkpoint': selected['checkpoint'], 'app_scoped': selected['routes'][0],
              'confidence_only': selected['routes'][1], 'evaluated_checkpoints': evaluated,
              'test_labels_used_to_select': False, 'production_model_changed': False}
    (output / 'routing-validation.json').write_text(json.dumps(frozen, indent=2))
    print(json.dumps({'stage': 'validation_routing_frozen', 'checkpoint': selected['checkpoint'],
                      'routes': [{k: v for k, v in r.items() if not k.endswith('_cases')} if r else None for r in selected['routes']]}), flush=True)
    # Freeze the route and selected checkpoint before touching test inference.
    checkpoint = output / selected['checkpoint']
    shutil.copy2(checkpoint, output / 'model.pt')
    old_test = predict(baseline / 'model.pt', 'test')
    new_test = predict(output / 'model.pt', 'test')
    for name in ('app_scoped', 'confidence_only'):
        route = frozen[name]
        if route is None:
            continue
        result = compare(old_test, new_test, route['routing']['baseline_max'], route['routing']['candidate_min'], name == 'app_scoped')
        (output / ('routing-test-' + name + '.json')).write_text(json.dumps(result, indent=2))
        summary = {k: v for k, v in result['summary'].items() if k not in ('gained_correct_cases', 'lost_correct_cases')}
        summary.update(lost_correct_count=len(result['summary']['lost_correct_cases']),
                       gained_correct_count=len(result['summary']['gained_correct_cases']))
        print(json.dumps({'stage': 'test', **summary}), flush=True)
    config = json.loads((baseline / 'config.json').read_text())
    config.update(candidate_only=True, real_data_audit_sha256=hash_file(dataset / 'audit.json'),
                  baseline_pt_sha256=hash_file(baseline / 'model.pt'),
                  synthetic_records_used=0, synthetic_augmentations_used=0, pseudo_labels_used=0,
                  inherited_pretraining_history_unchanged=True, production_model_changed=False,
                  release_approved=False, selected_checkpoint=selected['checkpoint'])
    (output / 'config.json').write_text(json.dumps(config, indent=2))
    model.cpu()
    torch.onnx.export(model, torch.zeros(1, 1, 32, 128), str(output / 'model.onnx'),
                      input_names=['image'], output_names=['logits'],
                      dynamic_axes={'image': {3: 'width'}, 'logits': {1: 'steps'}}, opset_version=17, dynamo=False)
    (output / 'export.json').write_text(json.dumps({'model_pt_sha256': hash_file(output / 'model.pt'),
                                                  'onnx_sha256': hash_file(output / 'model.onnx'),
                                                  'production_model_changed': False}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, required=True)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    finish(args.dataset, args.baseline, args.output)
