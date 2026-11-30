"""Time one real schematic upload through the running app: upload -> recognition -> review proposal.

Fresh OCR (no replay, no cache). Nothing else should be running. The test project is removed after.

  python tools/eval/time_upload.py "samples/orcad/Sample 4.jpg.jpeg" --api http://127.0.0.1:8101 --out result.json
"""
import argparse
import json
import time
from pathlib import Path

import httpx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('image', type=Path)
    ap.add_argument('--api', default='http://127.0.0.1:8100')
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    with httpx.Client(base_url=args.api, timeout=1800) as client:
        client.get('/auth/dev').raise_for_status()
        project = f'timing-{int(time.time())}'
        client.post('/projects', json={'name': project}).raise_for_status()
        try:
            started = time.perf_counter()
            upload = client.post(f'/projects/{project}/attachments', params={'name': args.image.name.replace(' ', '_')},
                                 content=args.image.read_bytes())
            upload.raise_for_status()
            uploaded = time.perf_counter()
            reply = client.post('/ai/chat', json={'project': project, 'message': 'Analyze the attached schematic',
                                                  'attachments': [upload.json()['path']], 'create_new_on_conflict': True})
            finished = time.perf_counter()
            reply.raise_for_status()
            proposal = reply.json().get('proposal') or {}
            result = {'image': str(args.image), 'upload_seconds': round(uploaded - started, 1),
                      'recognition_seconds': round(finished - uploaded, 1), 'end_to_end_seconds': round(finished - started, 1),
                      'components': len(proposal.get('components', [])), 'nets': len(proposal.get('nets', [])),
                      'pins': sum(len(n['nodes']) for n in proposal.get('nets', []))}
            print(json.dumps(result))
            if args.out:
                args.out.write_text(json.dumps({**result, 'proposal': proposal}), encoding='utf-8')
        finally:
            client.delete(f'/projects/{project}')


if __name__ == '__main__':
    main()
