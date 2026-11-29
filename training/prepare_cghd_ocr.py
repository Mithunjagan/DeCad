"""Prepare original CGHD text crops, with whole drafters kept in one split.

Only each drawing's first original photograph is used. Labels remain exact author
transcriptions. This prepares review material; it does not approve or train data.
"""
import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import xml.etree.ElementTree as ET
import zipfile

from PIL import Image, ImageOps
from schematic_ocr import CHARS, H, MAX_W


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def prepare(source, baseline, output):
    if output.exists():
        raise ValueError('Use a new review directory.')
    audit = json.loads((source / 'download-audit.json').read_text())
    if not audit.get('upstream_checksum_verified') or audit['license']['id'] != 'cc-by-4.0':
        raise ValueError('Verified, licensed original archive required.')
    archive_path = source / audit['archive']
    checksum = hashlib.sha256()
    with archive_path.open('rb') as stream:
        while block := stream.read(2**20):
            checksum.update(block)
    if checksum.hexdigest() != audit['sha256']:
        raise ValueError('Original archive changed.')
    old_audit = json.loads((baseline / 'audit.json').read_text())
    if old_audit.get('manual_spot_review_pending', True):
        raise ValueError('Existing dataset has not passed its review.')
    output.mkdir(parents=True)
    rows = []
    seen = {}
    for split in ('train', 'validation', 'test'):
        for line in (baseline / (split + '.jsonl')).read_text().splitlines():
            row = json.loads(line)
            image = baseline / row['image']
            if sha(image.read_bytes()) != row['image_sha256']:
                raise ValueError('Existing crop changed.')
            target = output / row['image']
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.copy2(image, target)
            if row.get('source_document'):
                target_doc = output / row['source_document']
                target_doc.parent.mkdir(parents=True, exist_ok=True)
                if not target_doc.exists():
                    shutil.copy2(baseline / row['source_document'], target_doc)
                license_path = (baseline / row['source_document']).with_name(target_doc.stem + '-LICENSE.txt')
                if license_path.is_file():
                    shutil.copy2(license_path, target_doc.with_name(license_path.name))
            row['split'] = split
            rows.append(row)
            seen[row['image_sha256']] = (split, row['text'])
    # All drawings and capture conditions by one person stay together. The
    # corpus does not establish independent underlying circuit-family labels.
    split_for = {d: 'validation' if d in (5, 14, 23) else 'test' if d in (8, 17, 26)
                 else 'train' for d in range(1, 29)}
    exclusions = Counter()
    new_rows = []
    with zipfile.ZipFile(archive_path) as archive:
        (output / 'CGHD-README.md').write_bytes(archive.read('README.md'))
        files = set(archive.namelist())
        annotations = sorted(n for n in files if n.endswith('.xml') and '/annotations/' in n)
        for name in annotations:
            match = re.fullmatch(r'drafter_(\d+)/annotations/(C\d+_D\d+)_P(\d+)\.xml', name)
            if not match:
                exclusions['unrecognized_annotation_path'] += 1
                continue
            drafter, drawing, picture = int(match[1]), match[2], int(match[3])
            if drafter == 0 or picture != 1:
                exclusions['non_original_drawing_or_additional_capture'] += 1
                continue
            raw_annotation = archive.read(name)
            xml = ET.fromstring(raw_annotation)
            image_name = xml.findtext('path').removeprefix('./')
            if image_name not in files or Path(image_name).is_absolute() or '..' in Path(image_name).parts:
                raise ValueError('Unsafe or missing original image.')
            raw = archive.read(image_name)
            original_hash = sha(raw)
            split = split_for[drafter]
            with Image.open(io.BytesIO(raw)) as image:
                # Respect the original camera's orientation metadata. This is
                # the photograph's intended presentation, not augmentation.
                image = ImageOps.exif_transpose(image).convert('RGB')
                expected = tuple(int(xml.findtext('size/' + k)) for k in ('width', 'height'))
                if image.size != expected:
                    exclusions['image_dimensions_disagree_with_author_annotation'] += 1
                    print(json.dumps({'excluded_image': image_name, 'annotation_size': expected,
                                      'actual_size': image.size}), flush=True)
                    continue
                for index, obj in enumerate(xml.findall('object')):
                    if obj.findtext('name') != 'text':
                        continue
                    text = obj.findtext('text') or ''
                    if not text or len(text) > 50 or any(c not in CHARS for c in text):
                        exclusions['unsupported_or_missing_exact_transcription'] += 1
                        continue
                    if obj.findtext('truncated') == '1' or obj.findtext('difficult') == '1':
                        exclusions['author_marked_difficult_or_truncated'] += 1
                        continue
                    box = tuple(int(obj.findtext('bndbox/' + k)) for k in ('xmin', 'ymin', 'xmax', 'ymax'))
                    x0, y0, x1, y1 = box
                    if not (0 <= x0 < x1 <= image.width and 0 <= y0 < y1 <= image.height):
                        exclusions['invalid_original_bbox'] += 1
                        continue
                    if len(text) >= 2 and x1 - x0 < .9 * (y1 - y0):
                        exclusions['vertical_or_tall_text_without_author_orientation'] += 1
                        continue
                    width = max(8, min(MAX_W, round((x1 - x0) * H / (y1 - y0))))
                    steps = len(text) + sum(a == b for a, b in zip(text, text[1:]))
                    if width // 4 < steps:
                        exclusions['ctc_geometry_cannot_represent_label'] += 1
                        continue
                    encoded = io.BytesIO()
                    image.crop(box).save(encoded, format='PNG')
                    content = encoded.getvalue()
                    image_hash = sha(content)
                    if image_hash in seen:
                        if seen[image_hash][1] != text:
                            raise ValueError('Identical source crop has conflicting labels.')
                        exclusions['identical_crop_duplicate'] += 1
                        continue
                    seen[image_hash] = (split, text)
                    relative = 'images/' + image_hash + '.png'
                    (output / relative).write_bytes(content)
                    new_rows.append({'sample_id': 'cghd:' + name + ':' + str(index),
                                     'image': relative, 'image_sha256': image_hash, 'text': text,
                                     'group': 'cghd-drafter-' + str(drafter), 'split': split,
                                     'domain': 'handwritten', 'image_origin': 'real_photo',
                                     'annotation_source': 'dataset_author_ground_truth',
                                     'source': audit['source'], 'source_image': image_name,
                                     'source_image_sha256': original_hash, 'source_bbox': list(box),
                                     'source_annotation_sha256': sha(raw_annotation),
                                     'synthetic': False, 'ai_generated': False})
            if len(new_rows) % 500 < 35:
                print(json.dumps({'annotation': name, 'new_crops': len(new_rows)}), flush=True)
    rows.extend(new_rows)
    for split in ('train', 'validation', 'test'):
        (output / (split + '.jsonl')).write_text(''.join(json.dumps(r) + '\n' for r in rows if r['split'] == split))
    result = {**old_audit, 'manual_spot_review_pending': True,
              'prior_review_covers_only': str(baseline),
              'training_annotation_policy': 'original_author_ground_truth_or_original_document_text',
              'additional_source': {'source': audit['source'], 'archive_sha256': audit['sha256'],
                                    'license': 'CC BY 4.0', 'accepted_crops': len(new_rows),
                                    'attribution': 'Thoma, Bayer, Li and Dengel, ICDAR 2021; CGHD version 13.',
                                    'drafter_splits': split_for, 'exclusions': dict(exclusions),
                                    'capture_selection': 'Only original P1 photographs; no augmentation.',
                                    'split_scope': 'Drafter-disjoint. Circuit-family independence is not established.'},
              'accepted_real_crops': len(rows), 'splits': dict(Counter(r['split'] for r in rows)),
              'new_cghd_splits': dict(Counter(r['split'] for r in new_rows)),
              'additional_pixel_processing': 'Original camera EXIF presentation and lossless bounding-box crops only.',
              'synthetic_records': 0, 'ai_generated_records': 0, 'synthetic_augmentations': 0,
              'production_model_changed': False}
    (output / 'audit.json').write_text(json.dumps(result, indent=2))
    print(json.dumps({k: result[k] for k in ('splits', 'new_cghd_splits', 'additional_source')}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    prepare(args.source, args.baseline, args.output)
