"""Offline data/bundle checks and isolated GPU adapter evaluation for Kaggle.

Evaluation uses the training request format, not the desktop's combined OCR/VLM
pipeline. No function here activates or replaces a production model.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SPLITS = ('train', 'validation', 'test')


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dataset_audit(root):
    from finetune import read_records
    root = Path(root).resolve()
    rows = {split: read_records(root / f'{split}.jsonl', root) for split in SPLITS}
    groups, images, ids = set(), set(), set()
    prefixes = Counter()
    counts = {}
    for split, records in rows.items():
        if not records:
            raise ValueError(f'{split} is empty.')
        split_groups = {r['group'] for r in records}
        if split_groups & groups:
            raise ValueError('Circuit-family groups overlap splits.')
        groups.update(split_groups)
        ic_records = 0
        for record in records:
            if record['sample_id'] in ids or record['image_sha256'] in images:
                raise ValueError('Duplicate sample ID or image across the dataset.')
            ids.add(record['sample_id'])
            images.add(record['image_sha256'])
            refs = [c['ref'] for c in record['circuit']['components']]
            current = Counter(re.sub(r'\d.*$', '', ref) for ref in refs)
            prefixes.update(current)
            ic_records += bool(current['U'] or current['IC'])
        counts[split] = {'records': len(records), 'records_with_U_or_IC_references': ic_records}
    fingerprint = hashlib.sha256(b'\n'.join((root / f'{s}.jsonl').read_bytes() for s in SPLITS)).hexdigest()
    return {
        'dataset_sha256': fingerprint, 'splits': counts,
        'component_reference_prefixes': dict(prefixes),
        'note': 'U/IC prefix counts are a coverage warning, not a universal IC classifier. '
                'Hashes and review flags cannot prove image/label correctness. Inspect the sources. '
                'No claim of general circuit accuracy follows from this audit.'}


def set_scores(truth, guess):
    return count_scores(len(truth & guess), len(truth), len(guess))


def count_scores(matched, truth_count, guess_count):
    precision = matched / guess_count if guess_count else float(not truth_count)
    recall = matched / truth_count if truth_count else float(not guess_count)
    return {'matched': matched, 'expected': truth_count, 'predicted': guess_count,
            'precision': precision, 'recall': recall,
            'f1': 2 * precision * recall / (precision + recall) if precision + recall else 0.0}


def graph_scores(truth, guess):
    # Circuit.model_validate must run first: duplicate refs, repeated pins and
    # orphan pin references must fail instead of disappearing in set operations.
    from evaluate import metrics
    result = metrics(truth, guess)
    expected = {(p.ref, p.pin): i for i, net in enumerate(truth.nets) for p in net.nodes}
    predicted = {(p.ref, p.pin): i for i, net in enumerate(guess.nets) for p in net.nodes}
    result['physical_pin_presence'] = set_scores(set(expected), set(predicted))
    choose2 = lambda n: n * (n - 1) // 2
    truth_pairs = sum(choose2(n) for n in Counter(expected.values()).values())
    guess_pairs = sum(choose2(n) for n in Counter(predicted.values()).values())
    common = Counter((expected[p], predicted[p]) for p in expected.keys() & predicted.keys())
    result['connected_pin_pairs'] = count_scores(sum(choose2(n) for n in common.values()), truth_pairs, guess_pairs)
    return result


def compare_reports(before, after):
    if before.get('dataset_sha256') != after.get('dataset_sha256') or before.get('split') != after.get('split'):
        raise ValueError('Compare the same dataset fingerprint and split.')
    if before.get('profile') != after.get('profile') or before.get('protocol') != after.get('protocol'):
        raise ValueError('Compare the same profile and evaluation protocol.')
    old = {r['sample_id']: r for r in before['checks']}
    new = {r['sample_id']: r for r in after['checks']}
    if len(old) != len(before['checks']) or len(new) != len(after['checks']) or old.keys() != new.keys():
        raise ValueError('Evaluation reports must have the same unique sample IDs.')
    regressions, improvements = [], []
    for sample_id in old:
        a, b = old[sample_id], new[sample_id]
        if b.get('failed'):
            regressions.append({'sample_id': sample_id, 'reason': 'Candidate extraction failed; inspect it.'})
            continue
        if a.get('failed'):
            improvements.append(sample_id)
            continue
        lower, higher = [], []
        for key in a['metrics']:
            if key == 'exact_graph_match':
                if a['metrics'][key] and not b['metrics'][key]: lower.append(key)
                if b['metrics'][key] and not a['metrics'][key]: higher.append(key)
            else:
                for field in ('precision', 'recall', 'f1'):
                    x, y = a['metrics'][key][field], b['metrics'][key][field]
                    if y + 1e-12 < x: lower.append(f'{key}.{field}')
                    if y > x + 1e-12: higher.append(f'{key}.{field}')
        if lower: regressions.append({'sample_id': sample_id, 'metrics': lower})
        if higher: improvements.append(sample_id)
    return {'regressions': regressions, 'improved_samples': improvements,
            'measured_gate_passed': not regressions and bool(improvements),
            'release_approved': False,
            'note': 'Only these samples and metrics were compared. Desktop OCR, named nets, '
                    'footprints/package pinouts and native export need independent regression checks.'}


def evaluate_adapter(args):
    # Run as a separate process so weights are released before training/evaluation.
    import base64
    sys.path.insert(0, str(ROOT / 'backend'))
    from app.ingestion import Circuit
    from prompts import USER
    import serve
    dataset = Path(args.dataset).resolve()
    audit = dataset_audit(dataset)
    profiles = json.loads((ROOT / 'training/profiles.json').read_text())
    if args.profile not in profiles: raise ValueError('Unknown training profile.')
    serve.ADAPTER = Path(args.adapter).resolve()
    serve.KEEP_LOADED = True
    os.environ['S2SDN_PROFILE'] = args.profile
    records = [json.loads(line) for line in (dataset / f'{args.split}.jsonl').read_text().splitlines() if line.strip()]
    checks = []
    for record in records:
        truth = Circuit.model_validate(record['circuit'])
        started = time.monotonic()
        try:
            encoded = base64.b64encode((dataset / record['image']).read_bytes()).decode('ascii')
            response = serve.infer(serve.Chat(model=serve.TAG, messages=[serve.Message(role='user', content=USER, images=[encoded])]))
            text = response['message']['content'].strip()
            if text.startswith('```') and text.endswith('```'):
                text = '\n'.join(text.splitlines()[1:-1])
            predicted = Circuit.model_validate_json(text)
            check = {'sample_id': record['sample_id'], 'metrics': graph_scores(truth, predicted),
                     'prediction': predicted.model_dump()}
        except Exception as exc:
            check = {'sample_id': record['sample_id'], 'failed': True, 'reason': f'{type(exc).__name__}: {exc}'}
        check['elapsed_seconds'] = round(time.monotonic() - started, 2)
        checks.append(check)
        exact = sum(r.get('metrics', {}).get('exact_graph_match', False) for r in checks)
        report = {'protocol': 'training-prompt-single-image-serve-v1', 'profile': args.profile,
                  'adapter': str(serve.ADAPTER), 'split': args.split,
                  'dataset_sha256': audit['dataset_sha256'], 'samples': len(checks),
                  'failed': sum(bool(r.get('failed')) for r in checks),
                  'exact_graph_matches': exact, 'exact_graph_match_rate': exact / len(checks),
                  'complete': len(checks) == len(records), 'release_approved': False,
                  'note': 'Exact match checks refs, normalized values, libraries, physical pin partitions and ground. '
                          'It excludes other net names, footprints, geometry and the desktop OCR/VLM pipeline. '
                          'The current serving profile caps output at 1200 tokens; invalid/truncated JSON counts as failure.',
                  'checks': checks}
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(f"{len(checks)}/{len(records)} exact={exact} failures={report['failed']}", flush=True)
    print(json.dumps({k: v for k, v in report.items() if k != 'checks'}, indent=2))
    if report['failed'] == report['samples']:
        raise SystemExit('All predictions failed. Inspect reports; do not start training until the baseline works.')


def build_bundle(dataset, output):
    dataset, output = Path(dataset).resolve(), Path(output).resolve()
    audit = dataset_audit(dataset)
    files = {}
    def add(path, archive_name):
        path = Path(path).resolve()
        if Path(archive_name).is_absolute() or '..' in Path(archive_name).parts or '\\' in archive_name or ':' in archive_name:
            raise ValueError('Unsafe archive path.')
        if not path.is_file(): raise ValueError(f'Missing bundle file: {path}')
        files[archive_name] = path
    for name in ('finetune.py', 'serve.py', 'prompts.py', 'profiles.json', 'evaluate.py',
                 'kaggle_tools.py', 'dataset_tools.py', 'requirements-kaggle.txt',
                 'Train_Schematic2SDN_Kaggle.ipynb', 'KAGGLE.md'):
        add(ROOT / 'training' / name, 'training/' + name)
    # Source only: never include .env files, state, credentials, caches or GGUFs.
    for path in (ROOT / 'backend/app').glob('*.py'):
        add(path, 'backend/app/' + path.name)
    for split in SPLITS:
        add(dataset / f'{split}.jsonl', f'training/dataset/{split}.jsonl')
        for line in (dataset / f'{split}.jsonl').read_text().splitlines():
            if line.strip():
                rel = json.loads(line)['image']
                add(dataset / rel, 'training/dataset/' + Path(rel).as_posix())
    adapter = ROOT / 'checkpoints/circuit-lora/adapter'
    for name in ('adapter_model.safetensors', 'adapter_config.json', 'processor_config.json',
                 'chat_template.jinja', 'tokenizer.json', 'tokenizer_config.json',
                 'preprocessor_config.json', 'special_tokens_map.json', 'added_tokens.json',
                 'vocab.json', 'merges.txt'):
        if (adapter / name).is_file(): add(adapter / name, 'checkpoints/baseline-adapter/' + name)
    if 'checkpoints/baseline-adapter/adapter_model.safetensors' not in files:
        raise ValueError('Baseline training adapter is missing.')
    if output.exists(): raise ValueError('Bundle output exists; choose a new name.')
    manifest = {name: sha256(path) for name, path in sorted(files.items())}
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, path in sorted(files.items()): archive.write(path, 'Schematic2SDN/' + name)
        archive.writestr('Schematic2SDN/bundle-manifest.json', json.dumps(manifest, indent=2))
        archive.writestr('Schematic2SDN/dataset-audit.json', json.dumps(audit, indent=2))
    return {'bundle': str(output), 'bytes': output.stat().st_size, 'files': len(files), 'audit': audit}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    audit = commands.add_parser('audit'); audit.add_argument('--dataset', type=Path, required=True)
    bundle = commands.add_parser('bundle'); bundle.add_argument('--dataset', type=Path, required=True); bundle.add_argument('--output', type=Path, required=True)
    evaluate = commands.add_parser('evaluate')
    for name in ('dataset', 'adapter', 'output'): evaluate.add_argument('--' + name, type=Path, required=True)
    evaluate.add_argument('--split', choices=('validation', 'test'), required=True)
    evaluate.add_argument('--profile', choices=('7b', '7b-t4'), required=True)
    compare = commands.add_parser('compare')
    for name in ('before', 'after', 'output'): compare.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'audit': result = dataset_audit(args.dataset)
    elif args.command == 'bundle': result = build_bundle(args.dataset, args.output)
    elif args.command == 'evaluate': evaluate_adapter(args); return
    else:
        before, after = json.loads(args.before.read_text()), json.loads(args.after.read_text())
        if not before.get('complete') or not after.get('complete'): raise ValueError('Incomplete evaluation cannot pass a gate.')
        result = compare_reports(before, after)
        args.output.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
