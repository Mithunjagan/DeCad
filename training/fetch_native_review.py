"""Collect bounded native-source review candidates, preserving original license/provenance.

This fetcher never executes source files, generates circuits, or approves them
for training. The collector's license does not replace each source project's.
"""
from concurrent.futures import ThreadPoolExecutor,as_completed
import argparse
import hashlib
import json
from pathlib import Path
import re
import requests

DATASET='bshada/open-schematics'


def fetch_row(index, output):
    response=requests.get('https://datasets-server.huggingface.co/rows',
        params={'dataset':DATASET,'config':'default','split':'train','offset':index,'length':1},
        timeout=(10,45),stream=True)
    response.raise_for_status()
    content=bytearray()
    for block in response.iter_content(2**20):
        content.extend(block)
        if len(content)>24*2**20:
            response.close();raise ValueError('Row exceeds the bounded review download size.')
    document=json.loads(content)
    item=document['rows'][0];row=item['row'];source=row['schematic'] or ''
    if 'schematic' in item.get('truncated_cells',[]):raise ValueError('Truncated native source rejected.')
    if not source.lstrip().startswith('(kicad_sch'):raise ValueError('Only native modern KiCad schematics accepted.')
    name=row['name']
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',name):raise ValueError('Unexpected source repository identity.')
    description=row.get('description') or ''
    if re.search(r'(?:ai|llm)[ -]generated|synthetic (?:circuit|schematic)',description,re.I):
        raise ValueError('Potential generated-design provenance requires separate review; excluded.')
    folder=output/f'row-{index:05d}';folder.mkdir()
    native=source.encode('utf-8')
    (folder/'source.kicad_sch').write_bytes(native)
    license_name=None
    for filename in ('LICENSE','LICENSE.md','LICENSE.txt'):
        try:
            result=requests.get(f'https://raw.githubusercontent.com/{name}/HEAD/{filename}',timeout=12)
            if result.status_code==200 and len(result.content)<200_000:
                (folder/'SOURCE-LICENSE.txt').write_bytes(result.content);license_name=filename;break
        except requests.RequestException: pass
    metadata={'dataset':DATASET,'dataset_row':index,'source_repository':'https://github.com/'+name,
              'source_name':name,'description':description,'source_sha256':hashlib.sha256(native).hexdigest(),
              'source_license_file':license_name,'source_license_review':'required',
              'image_origin':'native_source_design_pending_real_hardware_provenance_review',
              'training_ready':False,'ai_generated_images_used':False,
              'note':'Native source only. Verify original license, real-design provenance, all sheets and exported pin/image fidelity.'}
    (folder/'provenance.json').write_text(json.dumps(metadata,indent=2))
    return {'row':index,'source':name,'native_bytes':len(native),'source_license_found':bool(license_name)}


def main(args):
    if args.output.exists():raise ValueError('Use a new review directory.')
    if not 1<=args.count<=200:raise ValueError('Use at most 200 candidates per bounded review batch.')
    args.output.mkdir(parents=True)
    accepted,rejected=[],[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs={pool.submit(fetch_row,i,args.output):i for i in range(args.count)}
        for job in as_completed(jobs):
            index=jobs[job]
            try: accepted.append(job.result())
            except Exception as error:rejected.append({'row':index,'reason':str(error)[:300]})
            if (len(accepted)+len(rejected))%20==0:
                print(json.dumps({'processed':len(accepted)+len(rejected),'native_sources':len(accepted)}),flush=True)
    report={'source':'https://huggingface.co/datasets/'+DATASET,'requested':args.count,
            'native_sources':len(accepted),'source_licenses_found':sum(r['source_license_found'] for r in accepted),
            'records':sorted(accepted,key=lambda r:r['row']),'rejected':rejected,'training_ready':False,
            'images_generated':0,'source_code_executed':False,'production_model_changed':False}
    (args.output/'audit.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k not in ('records','rejected')},indent=2),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--count',type=int,default=100)
    main(parser.parse_args())
