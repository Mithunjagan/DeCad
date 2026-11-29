"""Prepare a bounded real-text transcription task, never a full-netlist dataset.

Uses only already-reviewed original author annotations/document text. Splits,
source groups and exact source labels are inherited without modification.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import random
import re
import shutil
import zipfile


def prepare(source, output):
    if output.exists():
        raise ValueError('Use a new output directory.')
    audit = json.loads((source / 'audit.json').read_text())
    if audit.get('manual_spot_review_pending', True) or audit.get('synthetic_records') != 0:
        raise ValueError('Original reviewed real data is required.')
    output.mkdir(parents=True)
    records = {}
    rng = random.Random(2210)
    for split, limit in [('train', 1200), ('validation', 96), ('test', 96)]:
        buckets = defaultdict(list)
        for line in (source / (split + '.jsonl')).read_text().splitlines():
            row = json.loads(line)
            if row.get('annotation_source') not in ('dataset_author_ground_truth', 'source_document_text'):
                continue
            if row.get('ai_generated') or row.get('synthetic'):
                raise ValueError('Generated data prohibited.')
            text = row['text']
            if not 2 <= len(text) <= 18:
                continue
            kind = ('numeric' if text.isdigit() else 'alphanumeric' if re.fullmatch(r'[A-Z]{2,}\d{2,}[A-Z0-9]*', text)
                    else 'quantity' if re.fullmatch(r'[+\-]?[\d.]+[A-Z]+', text) else 'other')
            buckets[kind].append(row)
        for values in buckets.values():
            rng.shuffle(values)
        chosen = []
        while len(chosen) < limit and any(buckets.values()):
            for kind in sorted(buckets):
                if buckets[kind] and len(chosen) < limit:
                    chosen.append({**buckets[kind].pop(), 'task': 'literal_text_transcription', 'stratum': kind})
        if len(chosen) != limit:
            raise ValueError('Insufficient real source examples for the bounded task.')
        records[split] = chosen
        for row in chosen:
            raw = (source / row['image']).read_bytes()
            if hashlib.sha256(raw).hexdigest() != row['image_sha256']:
                raise ValueError('Source crop changed.')
            target = output / row['image']
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(raw)
            if row.get('source_document'):
                doc = source / row['source_document']
                target = output / row['source_document']
                target.parent.mkdir(exist_ok=True, parents=True)
                shutil.copy2(doc, target)
                license_path = doc.with_name(doc.stem + '-LICENSE.txt')
                if not license_path.is_file():
                    raise ValueError('Original document license missing.')
                shutil.copy2(license_path, target.with_name(license_path.name))
        (output / (split + '.jsonl')).write_text(''.join(json.dumps(row) + '\n' for row in chosen))
    groups = [{row['group'] for row in values} for values in records.values()]
    hashes = [{row['image_sha256'] for row in values} for values in records.values()]
    if any(groups[i] & groups[j] or hashes[i] & hashes[j] for i in range(3) for j in range(i)):
        raise ValueError('Source group/crop leakage.')
    for name in ('CGHD-README.md', 'CGHD-LICENSE-NOTICE.txt'):
        shutil.copy2(source / name, output / name)
    result = {'task': 'literal_text_transcription', 'source_audit': audit,
              'source_audit_sha256': hashlib.sha256((source / 'audit.json').read_bytes()).hexdigest(),
              'splits': {split: len(rows) for split, rows in records.items()},
              'source_groups': {split: sorted({row['group'] for row in rows}) for split, rows in records.items()},
              'image_processing': 'Unchanged real crop bytes; no new augmentation or text labels.',
              'target_processing': 'Exact original source transcription, no rewriting.',
              'synthetic_records': 0, 'pseudo_labels': 0,
              'full_netlist_training': False, 'production_model_changed': False}
    (output / 'audit.json').write_text(json.dumps(result, indent=2))
    print(json.dumps({key: result[key] for key in ('task', 'splits', 'full_netlist_training')}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    prepare(args.source, args.output)
