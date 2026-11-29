"""Evaluate a frozen, integrity-checked OCR fallback on real crops, without training.

One crop per inference matches desktop preprocessing. This evaluator never
searches thresholds or activates a candidate in the app.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np
import onnxruntime as ort

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'backend'))
from app.text_fallback import choose, decode, load
from train_real_ocr import load_dataset


def main(args):
    data = load_dataset(args.dataset)[args.split]
    config = json.loads(args.routing.read_text(encoding='utf-8'))
    characters = config['characters']
    os.environ['S2SDN_TEXT_FALLBACK_CONFIG'] = str(args.routing.resolve())
    fallback = load(args.baseline.resolve(), characters, False)
    if fallback is None:
        raise ValueError('Frozen candidate configuration failed integrity/runtime checks.')
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    primary = ort.InferenceSession(str(args.baseline), sess_options=options, providers=['CPUExecutionProvider'])
    cases = []
    for crop, truth, identity, domain in data:
        image = crop[None].astype(np.float32)
        image = np.pad(image, ((0,0),(0,0),(0,0),(0,(-image.shape[3])%4)))
        old = decode(primary.run(None, {'image':image})[0][0], characters)
        # This optional diagnostic reproduces the unscoped Kaggle rule. It does
        # not enable unrestricted fallback in the application.
        candidate = decode(fallback.session.run(None, {'image':image})[0][0], characters)
        if args.scope_policy == 'confidence_only':
            new = choose(old, candidate, fallback.baseline_max, fallback.candidate_min)
        else:
            # The app only accepts printed 74-series headers and quantities.
            # Other text in original PDFs remains on the baseline reader.
            new = fallback.read(image, old, scope='part' if domain=='printed' else 'quantity')
        old_text, new_text = old[0] if old else '', new[0] if new else ''
        cases.append({'sample_id':identity,'truth':truth,'domain':domain,
                      'baseline':old_text,'candidate':candidate[0] if candidate else '',
                      'ensemble':new_text,
                      'baseline_correct':old_text==truth,'ensemble_correct':new_text==truth})
    summary = {'protocol':'desktop_onnx_cpu_one_crop_at_a_time',
               'scope_policy':args.scope_policy,
               'split':args.split,'cases':len(cases),
               'baseline_exact':sum(row['baseline_correct'] for row in cases),
               'ensemble_exact':sum(row['ensemble_correct'] for row in cases),
               'changed_cases':sum(row['baseline']!=row['ensemble'] for row in cases),
               'changed_incorrect_to_incorrect':sum(
                   row['baseline']!=row['ensemble'] and not row['baseline_correct'] and not row['ensemble_correct']
                   for row in cases),
               'lost_correct_cases':[row['sample_id'] for row in cases if row['baseline_correct'] and not row['ensemble_correct']],
               'gained_correct_cases':[row['sample_id'] for row in cases if not row['baseline_correct'] and row['ensemble_correct']],
               'baseline_sha256':hashlib.sha256(args.baseline.read_bytes()).hexdigest(),
               'candidate_sha256':fallback.model_sha256,
               'routing_sha256':hashlib.sha256(args.routing.read_bytes()).hexdigest(),
               'routing':{'baseline_max':fallback.baseline_max,'candidate_min':fallback.candidate_min},
               'production_model_changed':False,'release_approved':False}
    summary['by_domain'] = {}
    for domain in sorted({row['domain'] for row in cases}):
        rows = [row for row in cases if row['domain']==domain]
        summary['by_domain'][domain] = {
            'cases':len(rows),
            'baseline_exact':sum(row['baseline_correct'] for row in rows),
            'ensemble_exact':sum(row['ensemble_correct'] for row in rows)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({'summary':summary,'checks':cases},indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2))
    if summary['lost_correct_cases']:
        raise SystemExit('Candidate lost previously correct real-crop readings.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, required=True)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--routing', type=Path, required=True)
    parser.add_argument('--split', choices=['validation','test'], default='test')
    parser.add_argument('--scope-policy', choices=['app_scoped','confidence_only'], default='app_scoped',
                        help='confidence_only reproduces Kaggle output for diagnosis; never activates it')
    parser.add_argument('--output', type=Path, required=True)
    main(parser.parse_args())
