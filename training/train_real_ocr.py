"""Train a separate OCR candidate using only original real-image crops and source labels.

No rendered examples, augmentation, pseudo-labels or teacher-generated targets
are used. This command never activates a model in the app.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import random
import time

import cv2
import numpy as np
import schematic_ocr as ocr


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_dataset(root):
    root = root.resolve()
    audit = json.loads((root / 'audit.json').read_text())
    if not audit.get('source_archive_checksum_verified') or audit.get('synthetic_records') != 0:
        raise ValueError('A verified original archive and zero synthetic records are required.')
    if audit.get('manual_spot_review_pending', True):
        raise ValueError('Inspect the original real-image crop/label pairs before training.')
    datasets, groups, hashes, documents = {}, set(), set(), {}
    for split in ('train', 'validation', 'test'):
        rows = [json.loads(line) for line in (root / (split+'.jsonl')).read_text().splitlines() if line.strip()]
        current_groups = {row['group'] for row in rows}
        current_hashes = {row['image_sha256'] for row in rows}
        if groups & current_groups or hashes & current_hashes:
            raise ValueError('Source-image groups or identical crops cross dataset splits.')
        groups.update(current_groups); hashes.update(current_hashes)
        examples = []
        for row in rows:
            if row.get('synthetic') or row.get('ai_generated'):
                raise ValueError('Synthetic or AI-generated records are prohibited even if the origin tag says real.')
            if row.get('image_origin') not in ('real_scan', 'real_photo', 'real_document'):
                raise ValueError('Only real image crops are allowed.')
            annotation = row.get('annotation_source')
            if annotation not in ('dataset_author_ground_truth','visually_reviewed_existing_annotation','source_document_text'):
                raise ValueError('Pseudo-labels and unknown annotation sources are rejected.')
            if split=='train' and audit.get('training_annotation_policy')=='original_author_ground_truth_or_original_document_text' and \
                    annotation=='visually_reviewed_existing_annotation':
                raise ValueError('The stricter author-only training run excludes legacy labels without author provenance.')
            if annotation=='source_document_text':
                document=(root/row['source_document']).resolve()
                if not document.is_relative_to(root):raise ValueError('Unsafe original document path.')
                if document not in documents:
                    raw=document.read_bytes()
                    documents[document]=(hashlib.sha256(raw).hexdigest(),hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest())
                if documents[document]!=(row['source_document_sha256'],row['source_document_git_blob_sha1']):
                    raise ValueError('Original PDF does not match its verified source hash.')
            text = row['text']
            if not text or len(text)>50 or any(c not in ocr.CHARS for c in text):
                raise ValueError('Label cannot be represented exactly by this OCR alphabet.')
            path = (root / row['image']).resolve()
            if not path.is_relative_to(root) or sha(path) != row['image_sha256']:
                raise ValueError('Unsafe or changed crop image.')
            image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            if image is None: raise ValueError('Unreadable real crop.')
            examples.append((ocr.normalize(image), text, row['sample_id'], row.get('domain','handwritten')))
        if not examples: raise ValueError('Every dataset split must be nonempty.')
        datasets[split] = examples
    if len(datasets['train']) < 100: raise ValueError('At least 100 real training crops are required.')
    return datasets


def train(args):
    import torch
    import torch.nn.functional as F
    if not torch.cuda.is_available(): raise ValueError('CUDA required; CPU training is disabled.')
    if not 1 <= args.steps <= 10000: raise ValueError('Use a bounded run of at most 10,000 steps.')
    if args.output.exists() or args.output.resolve().is_relative_to(args.baseline.resolve()):
        raise ValueError('Use a new output folder outside the baseline model.')
    datasets = load_dataset(args.dataset)
    original_hash = sha(args.baseline / 'model.pt')
    torch.set_num_threads(2); cv2.setNumThreads(2)
    random.seed(213); np.random.seed(213); torch.manual_seed(213)
    model = ocr.build_model()
    model.load_state_dict(torch.load(args.baseline / 'model.pt', map_location='cpu', weights_only=True))
    model = model.to('cuda:0')
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-5, weight_decay=1e-4)
    args.output.mkdir(parents=True)

    def evaluate(split):
        model.eval(); predictions=[]
        with torch.inference_mode():
            for start in range(0, len(datasets[split]), 16):
                batch = datasets[split][start:start+16]
                guesses = ocr.decode(model(ocr.batchify([r[0] for r in batch]).to('cuda:0')).cpu())
                predictions.extend({'sample_id':row[2],'truth':row[1],'prediction':guess,'correct':row[1]==guess}
                                   for row,guess in zip(batch,guesses))
        return predictions

    before = evaluate('validation')
    (args.output / 'validation-before.json').write_text(json.dumps(before))
    started, log, selected = time.monotonic(), [], None
    rng = random.Random(213)
    printed=[row for row in datasets['train'] if row[3]=='printed']
    handwriting=[row for row in datasets['train'] if row[3]=='handwritten']
    for step in range(1,args.steps+1):
        batch = [rng.choice(printed if printed and handwriting and rng.random()<.2 else handwriting or printed)
                 for _ in range(32)]
        model.train()
        for module in model.modules():
            if isinstance(module, torch.nn.modules.batchnorm._BatchNorm): module.eval()
        logits = model(ocr.batchify([r[0] for r in batch]).to('cuda:0'))
        targets = torch.tensor([ocr.CHARS.index(c)+1 for row in batch for c in row[1]],dtype=torch.long)
        loss = F.ctc_loss(logits.log_softmax(-1).permute(1,0,2), targets,
                         torch.full((len(batch),),logits.shape[1],dtype=torch.long),
                         torch.tensor([len(r[1]) for r in batch]),zero_infinity=False)
        if not torch.isfinite(loss): raise ValueError('Nonfinite loss; real-only training stopped.')
        optimizer.zero_grad(); loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(),1.0); optimizer.step()
        if step % 200 == 0 or step == args.steps:
            after = evaluate('validation')
            losses = sum(a['correct'] and not b['correct'] for a,b in zip(before,after))
            gains = sum(not a['correct'] and b['correct'] for a,b in zip(before,after))
            entry = {'step':step,'loss':float(loss.detach()),'before_exact':sum(r['correct'] for r in before),
                     'after_exact':sum(r['correct'] for r in after),'cases':len(after),
                     'lost_correct_cases':losses,'gained_correct_cases':gains,
                     'elapsed_seconds':round(time.monotonic()-started,2)}
            log.append(entry); print(json.dumps(entry),flush=True)
            # Preserve bounded-run progress even if a remote session ends before
            # its final step. These are inactive candidate weights only.
            torch.save(model.state_dict(),args.output/'latest.pt')
            (args.output/'progress.json').write_text(json.dumps(entry,indent=2))
            if losses == 0 and gains > 0 and (selected is None or gains > selected['gained_correct_cases']):
                selected=entry
                torch.save(model.state_dict(),args.output/'selected.pt')
                (args.output/'validation-selected.json').write_text(json.dumps(after))
    torch.save(model.state_dict(),args.output/'last.pt')
    report={'training_completed':True,'steps':args.steps,'splits':{k:len(v) for k,v in datasets.items()},
            'baseline_sha256':original_hash,'selected_validation_candidate':selected,'log':log,
            'real_images_only':True,'synthetic_records_used':0,'synthetic_augmentations_used':0,
            'pseudo_labels_used':0,'production_model_changed':False,'release_approved':False}
    if selected and not args.defer_test:
        model.load_state_dict(torch.load(args.baseline/'model.pt',map_location='cuda:0',weights_only=True))
        old=evaluate('test')
        model.load_state_dict(torch.load(args.output/'selected.pt',map_location='cuda:0',weights_only=True))
        new=evaluate('test')
        report['test']={'cases':len(old),'before_exact':sum(r['correct'] for r in old),
                        'after_exact':sum(r['correct'] for r in new),
                        'lost_correct_cases':sum(a['correct'] and not b['correct'] for a,b in zip(old,new)),
                        'gained_correct_cases':sum(not a['correct'] and b['correct'] for a,b in zip(old,new))}
        (args.output/'test-before.json').write_text(json.dumps(old))
        (args.output/'test-after.json').write_text(json.dumps(new))
    assert sha(args.baseline/'model.pt')==original_hash
    (args.output/'report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!='log'}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',type=Path,required=True)
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--steps',type=int,default=1000)
    parser.add_argument('--defer-test',action='store_true',help='reserve test evaluation for the frozen routing stage')
    train(parser.parse_args())
