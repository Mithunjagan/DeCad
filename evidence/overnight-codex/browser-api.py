"""Handle intercepted browser API calls with FastAPI's in-process TestClient."""
import base64
import json
import os
from pathlib import Path
import sys
import tempfile

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'backend'))


def main():
    with tempfile.TemporaryDirectory(prefix='decad-browser-review-') as folder:
        os.environ.update(WORKSPACE_ROOT=str(Path(folder)/'projects'),STATE_ROOT=str(Path(folder)/'state'))
        from fastapi.testclient import TestClient
        from app.main import app
        with TestClient(app) as client:
            client.get('/auth/dev')
            for line in sys.stdin:
                request=json.loads(line)
                try:
                    response=client.request(request['method'],request['url'],
                                            content=base64.b64decode(request.get('body','')),
                                            headers=request.get('headers',{}))
                    result={'status':response.status_code,'contentType':response.headers.get('content-type','application/octet-stream'),
                            'body':base64.b64encode(response.content).decode('ascii')}
                except Exception as exc:
                    result={'error':str(exc)}
                print(json.dumps({'id':request['id'],**result}),flush=True)


if __name__=='__main__':
    main()
