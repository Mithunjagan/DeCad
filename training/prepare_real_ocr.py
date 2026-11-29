"""Crop author-annotated real handwriting from the checksum-verified Digitize-HCD archive.

Original pixels and exact source labels are retained. Unsupported characters
are reported and excluded, never silently rewritten to another SI unit/case.
"""
from collections import Counter
import argparse
import hashlib
import io
import json
from pathlib import Path
import zipfile
from PIL import Image
from schematic_ocr import CHARS, H, MAX_W


def sha(data): return hashlib.sha256(data).hexdigest()


def prepare(source, output):
    if output.exists(): raise ValueError('Use a new prepared dataset directory.')
    audit=json.loads((source/'download-audit.json').read_text(encoding='utf-8'))
    if not audit.get('upstream_checksum_verified') or audit.get('real_scanned_handwritten_images') is not True:
        raise ValueError('The original real-image archive must pass its published checksum first.')
    archive_path=source/audit['archive']
    # Recheck before trusting the archive; a cached flag alone is insufficient.
    checksum=hashlib.sha256()
    with archive_path.open('rb') as stream:
        while block:=stream.read(2**20): checksum.update(block)
    if checksum.hexdigest()!=audit['sha256']: raise ValueError('Source archive changed after verification.')
    output.mkdir(parents=True); (output/'images').mkdir()
    records, exclusions, seen_crops=[],Counter(),{}
    source_hashes=set()
    prefix='Digitize-HCD Dataset/Component Symbol and Text Label Data/'
    with zipfile.ZipFile(archive_path) as archive:
        annotation_bytes=archive.read(prefix+'text_annotations.json')
        annotation_hash=sha(annotation_bytes)
        annotation=json.loads(annotation_bytes.decode('utf-8-sig'))
        for page in annotation['data_list']:
            filename=page['file_name']
            if Path(filename).name!=filename: raise ValueError('Unexpected source image path.')
            raw=archive.read(prefix+'Circuit Diagram Images/'+filename)
            source_hash=sha(raw); source_hashes.add(source_hash)
            group='digitize-image-'+source_hash
            bucket=int(source_hash[:8],16)%10
            split='test' if bucket==0 else 'validation' if bucket==1 else 'train'
            with Image.open(io.BytesIO(raw)) as original:
                original=original.convert('RGB')
                if original.size!=(page['width'],page['height']):
                    raise ValueError('Image dimensions disagree with source annotations.')
                for index, instance in enumerate(page['instances']):
                    text=instance['text']
                    if not text or len(text)>50 or any(c not in CHARS for c in text):
                        exclusions['unsupported_exact_label']+=1; continue
                    x0,y0,x1,y1=instance['bbox']
                    if any(int(v)!=v for v in (x0,y0,x1,y1)) or not (0<=x0<x1<=original.width and 0<=y0<y1<=original.height):
                        exclusions['invalid_source_bbox']+=1; continue
                    crop=original.crop((x0,y0,x1,y1))
                    normalized_width=max(8,min(MAX_W,round(crop.width*H/crop.height)))
                    required_steps=len(text)+sum(a==b for a,b in zip(text,text[1:]))
                    if normalized_width//4<required_steps:
                        exclusions['ctc_geometry_cannot_represent_label']+=1; continue
                    encoded=io.BytesIO(); crop.save(encoded,format='PNG')
                    image_bytes=encoded.getvalue(); image_hash=sha(image_bytes)
                    if image_hash in seen_crops:
                        if seen_crops[image_hash]!=text: raise ValueError('Identical crop has conflicting source labels.')
                        exclusions['identical_crop_duplicate']+=1; continue
                    seen_crops[image_hash]=text
                    name=image_hash+'.png'
                    (output/'images'/name).write_bytes(image_bytes)
                    records.append({'sample_id':filename+':'+str(index),'image':'images/'+name,
                                    'image_sha256':image_hash,'text':text,'group':group,'split':split,
                                    'image_origin':'real_scan','annotation_source':'dataset_author_ground_truth',
                                    'source_image':filename,'source_image_sha256':source_hash,
                                    'source_bbox':[x0,y0,x1,y1],'source_annotation_sha256':annotation_hash,
                                    'source':audit['source'],'synthetic':False,'ai_generated':False})
    for split in ('train','validation','test'):
        rows=[r for r in records if r['split']==split]
        (output/(split+'.jsonl')).write_text(''.join(json.dumps(row)+'\n' for row in rows),encoding='utf-8')
    result={'source':audit['source'],'license':audit['license'],'attribution':audit['attribution'],
            'source_archive_sha256':audit['sha256'],'source_archive_checksum_verified':True,
            'source_annotations_sha256':annotation_hash,'source_images':len(source_hashes),
            'source_text_instances':sum(len(p['instances']) for p in annotation['data_list']),
            'accepted_real_crops':len(records),'exclusions':dict(exclusions),
            'splits':dict(Counter(r['split'] for r in records)),
            'synthetic_records':0,'ai_generated_records':0,'synthetic_augmentations':0,
            'pixel_processing':'Lossless bounding-box crop only; model normalization resizes inputs.',
            'label_processing':'Exact author text; unsupported case/Unicode is excluded, not transliterated.',
            'split_scope':'Original-image hash groups. Writer/family independence is not established.',
            'manual_spot_review_pending':True,'production_model_changed':False}
    (output/'audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    prepare(args.source,args.output)
