"""Read-only comparison of the installed GGUF circuit adapter on real crops."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import time
import requests
from benchmark_vlm import prompt, parse_response


def main(args):
    session=requests.Session();session.trust_env=False
    session.headers['Authorization']='Bearer '+args.key.read_text().strip()
    endpoint='http://127.0.0.1:11436'
    models=session.get(endpoint+'/v1/models',timeout=5);models.raise_for_status()
    assert 'schematic2sdn-qwen-vl' in {r['id'] for r in models.json()['data']}
    adapters=session.get(endpoint+'/lora-adapters',timeout=5);adapters.raise_for_status()
    assert any(r.get('scale',0)>0 and 'circuit-adapter.gguf' in r.get('path','') for r in adapters.json())
    result={'model':'existing Qwen2.5-VL-7B GGUF + circuit adapter','revision':'local-installed-quantized-runtime',
            'status':'running','predictions':[]}
    report={'purpose':'same requested-component benchmark on the existing local adapter',
            'production_model_changed':False,'models':[result],
            'runtime_difference':'Existing GGUF Q4_K_M/Vulkan versus NF4/Transformers on Kaggle; identical crops and prompts, not identical runtimes.'}
    args.output.mkdir(parents=True,exist_ok=False)
    start=time.monotonic()
    for case in [json.loads(line) for line in (args.input/'cases.jsonl').read_text().splitlines()]:
        if time.monotonic()-start>900:break
        row={'id':case['id']};tick=time.monotonic()
        raw=(args.input/case['image']).read_bytes();assert hashlib.sha256(raw).hexdigest()==case['image_sha256']
        payload={'model':'schematic2sdn-qwen-vl','temperature':0,'max_tokens':512,'stream':False,
                 'messages':[{'role':'user','content':[{'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(raw).decode()}},
                                                     {'type':'text','text':prompt(case)}]}]}
        try:
            response=session.post(endpoint+'/v1/chat/completions',json=payload,timeout=(5,100));response.raise_for_status()
            data=response.json();choice=data['choices'][0];row['raw']=choice['message']['content']
            row['finish_reason']=choice.get('finish_reason');row['prediction']=parse_response(row['raw']);row['valid_json']=True
        except Exception as error:
            row.update(valid_json=False,error=type(error).__name__+': '+str(error)[:500])
        row['seconds']=round(time.monotonic()-tick,2);result['predictions'].append(row)
        (args.output/'report.json').write_text(json.dumps(report,indent=2))
        print(json.dumps({'id':row['id'],'valid_json':row['valid_json'],'seconds':row['seconds']}),flush=True)
    result['status']='complete' if len(result['predictions'])==9 else 'partial_budget'
    report['seconds']=round(time.monotonic()-start,2)
    (args.output/'report.json').write_text(json.dumps(report,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--key',type=Path,required=True)
    main(parser.parse_args())
