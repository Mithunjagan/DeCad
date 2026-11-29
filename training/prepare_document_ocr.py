"""Add text crops from original licensed schematic PDFs; no designs or labels are generated.

Targets are exact text objects already present in the authors' PDF documents.
Rasterization preserves the original page; there is no augmentation or OCR labelling.
Review crops before training. All sheets from one repository stay in one split.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import shutil

import fitz
import numpy as np
from PIL import Image
from schematic_ocr import CHARS


def digest(data): return hashlib.sha256(data).hexdigest()


def prepare(args):
    if args.output.exists(): raise ValueError('Use a new prepared directory.')
    previous=json.loads((args.handwriting/'audit.json').read_text())
    if not previous.get('source_archive_checksum_verified'): raise ValueError('Unverified handwriting source.')
    args.output.mkdir();(args.output/'images').mkdir();(args.output/'sources').mkdir()
    records={};seen={};excluded=Counter();source_docs=[]
    for split in ('train','validation','test'):
        records[split]=[]
        for line in (args.handwriting/(split+'.jsonl')).read_text().splitlines():
            row=json.loads(line)
            # Existing printed labels lack original author provenance. Retain
            # reviewed evaluation cases, but exclude them from gradient training.
            if split=='train' and row['annotation_source']!='dataset_author_ground_truth':
                excluded['legacy_printed_training_label_origin_unestablished']+=1;continue
            raw=(args.handwriting/row['image']).read_bytes()
            if digest(raw)!=row['image_sha256']:raise ValueError('Changed previous real crop.')
            (args.output/row['image']).write_bytes(raw)
            records[split].append(row);seen[row['image_sha256']]=split
    documents=json.loads((args.documents/'original-documents.json').read_text())
    for source in documents:
        if not source.get('git_blob_verified') or source.get('generated_by_this_project') is not False:
            raise ValueError('Only upstream-verified original documents accepted.')
        path=(args.documents/source['file']).resolve()
        if not path.is_relative_to(args.documents.resolve()):raise ValueError('Unsafe source PDF path.')
        raw=path.read_bytes()
        if digest(raw)!=source['sha256']:raise ValueError('Original PDF changed.')
        blob=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
        if blob!=source['git_blob_sha1']:raise ValueError('Original Git blob does not match.')
        license_path=args.documents/source['repository'].replace('/','--')/'SOURCE-LICENSE.txt'
        license_text=license_path.read_text(encoding='utf-8')
        if 'MIT License' not in license_text:raise ValueError('This bounded collection requires reviewed MIT source licenses.')
        document_name=source['sha256']+'.pdf'
        shutil.copyfile(path,args.output/'sources'/document_name)
        (args.output/'sources'/(source['sha256']+'-LICENSE.txt')).write_text(license_text,encoding='utf-8')
        # Two original boards from the CM4 project stay together. All related
        # test circuits from the other author are held out, never mixed by page.
        split='train' if source['repository']=='will127534/Miniature-CM4-Cluster' else 'test'
        group='original-project-'+source['repository']
        count=0
        with fitz.open(path) as document:
            for page in document:
                words=[(span,line['dir']) for block in page.get_text('dict')['blocks'] if 'lines' in block
                       for line in block['lines'] for span in line['spans']]
                bounds=np.asarray([span['bbox'] for span,_ in words],dtype=float).reshape(-1,4)
                areas=(bounds[:,2]-bounds[:,0])*(bounds[:,3]-bounds[:,1])
                scale=450/72
                pixmap=page.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csGRAY,alpha=False)
                original=Image.frombytes('L',(pixmap.width,pixmap.height),pixmap.samples)
                for index,(span,direction) in enumerate(words):
                    x0,y0,x1,y1=span['bbox'];text=span['text']
                    vertical=abs(direction[1])>.5
                    height=x1-x0 if vertical else y1-y0
                    if height>1.5*span['size']:
                        excluded['merged_multiple_text_baselines']+=1;continue
                    cx,cy=(x0+x1)/2,(y0+y1)/2
                    if not (.025*page.rect.width<cx<.975*page.rect.width and .025*page.rect.height<cy<.975*page.rect.height):
                        excluded['drawing_sheet_grid_text']+=1;continue
                    if not text or len(text)>50 or any(c not in CHARS for c in text):
                        excluded['unsupported_exact_document_label']+=1;continue
                    along,cross=.8*height,.15*height
                    dx,dy=(cross,along) if vertical else (along,cross)
                    rect=fitz.Rect(x0-dx,y0-dy,x1+dx,y1+dy)
                    # KiCad's searchable-text metrics understate some visible
                    # stroke-font widths. Preserve the complete word, but reject
                    # crops that would include another authored text field.
                    overlaps=np.maximum(0,np.minimum(rect.x1,bounds[:,2])-np.maximum(rect.x0,bounds[:,0])) * \
                             np.maximum(0,np.minimum(rect.y1,bounds[:,3])-np.maximum(rect.y0,bounds[:,1]))
                    enters=overlaps>.05*areas;enters[index]=False
                    if enters.any():
                        excluded['neighbour_text_would_enter_crop']+=1;continue
                    box=(max(0,math.floor(rect.x0*scale)),max(0,math.floor(rect.y0*scale)),
                         min(original.width,math.ceil(rect.x1*scale)),min(original.height,math.ceil(rect.y1*scale)))
                    if box[2]<=box[0] or box[3]<=box[1]:excluded['invalid_document_bbox']+=1;continue
                    crop=original.crop(box)
                    if vertical:
                        crop=crop.transpose(Image.Transpose.ROTATE_270 if direction[1]<0 else Image.Transpose.ROTATE_90)
                    elif direction[0]<0:
                        crop=crop.transpose(Image.Transpose.ROTATE_180)
                    width=max(8,min(256,round(crop.width*32/crop.height)))
                    if width//4 < len(text)+sum(a==b for a,b in zip(text,text[1:])):
                        excluded['unalignable_document_label']+=1;continue
                    import io
                    encoded=io.BytesIO();crop.save(encoded,format='PNG');data=encoded.getvalue();sha=digest(data)
                    if sha in seen:
                        excluded['duplicate_original_crop']+=1;continue
                    seen[sha]=split
                    image='images/'+sha+'.png';(args.output/image).write_bytes(data)
                    records[split].append({'sample_id':source['repository']+':'+Path(source['file']).name+':'+str(page.number)+':'+str(index),
                        'image':image,'image_sha256':sha,'text':text,'group':group,'split':split,
                        'image_origin':'real_document','annotation_source':'source_document_text',
                        'source_document':'sources/'+document_name,'source_document_sha256':source['sha256'],
                        'source_document_git_blob_sha1':blob,'source_page':page.number,
                        'source_bbox_points':[x0,y0,x1,y1],'source_url':source['source_url'],
                        'source_text_direction':direction,'crop_bbox_points':list(rect),
                        'domain':'printed','synthetic':False,'ai_generated':False})
                    count+=1
        source_docs.append({**source,'split':split,'accepted_unique_crops':count})
    for split,rows in records.items():
        (args.output/(split+'.jsonl')).write_text(''.join(json.dumps(row)+'\n' for row in rows),encoding='utf-8')
    audit={**previous,'accepted_real_crops':sum(map(len,records.values())),
           'splits':{split:len(rows) for split,rows in records.items()},
           'original_pdf_sources':source_docs,'document_exclusions':dict(excluded),
           'training_annotation_policy':'original_author_ground_truth_or_original_document_text',
           'manual_spot_review_pending':True,'synthetic_records':0,'ai_generated_records':0,
           'synthetic_augmentations':0,'pixel_processing':'Original PDF rasterization, lossless crops, canonical text orientation and ordinary model resize only.',
           'printed_training_origin':'Exact text objects from original upstream Git-verified PDF documents.',
           'production_model_changed':False}
    (args.output/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    print(json.dumps({'splits':audit['splits'],'document_exclusions':audit['document_exclusions'],'review_pending':True},indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--documents',type=Path,required=True)
    parser.add_argument('--handwriting',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    prepare(parser.parse_args())
