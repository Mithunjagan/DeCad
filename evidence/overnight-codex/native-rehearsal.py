"""Serialized upload/review/DSN/Capture/PCB rehearsal through the real app endpoints.

Uses FastAPI TestClient, with an isolated persistent workspace and no listening server.
Run from the repository root with backend/.venv/Scripts/python.exe.
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'backend'))
PS=['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass']
PROCESSES=r'''
$matched = @(Get-CimInstance Win32_Process | Where-Object {
  $_.Name -match '^(Capture|pstswp|tclsh|tesseract|uvicorn)\w*\.exe$' -or
  ($_.Name -match '^(python|node)' -and $_.CommandLine -match 'app\.ocr_worker|\buvicorn\b|recognition_gate|baseline_run|profile_eval|stress_run|wiring_run|claude_verify|\bnext(?:-server| dev| start)\b')
} | Select-Object ProcessId,Name,CommandLine)
ConvertTo-Json -Compress -InputObject $matched
'''


def active():
    return json.loads(subprocess.check_output([*PS,'-Command',PROCESSES],encoding='utf-8',timeout=20))


def idle(deadline,owned=()):
    while True:
        now=datetime.now(deadline.tzinfo)
        if now>=deadline:
            raise TimeoutError('Machine stayed busy until the rehearsal deadline.')
        blockers=[p for p in active() if p['ProcessId'] not in owned]
        if not blockers:return
        print(json.dumps({'blocked_at':now.isoformat(),'processes':[(p['ProcessId'],p['Name']) for p in blockers]}),flush=True)
        time.sleep(min(30,max(0,(deadline-now).total_seconds())))


def payload(response):
    if not response.is_success:
        raise RuntimeError(f'HTTP {response.status_code}: {response.text[:1800]}')
    return response.json()


def capture_pids(project):
    return [p['ProcessId'] for p in active() if p['Name'].lower()=='capture.exe' and project.casefold() in (p['CommandLine'] or '').casefold()]


def capture_check(project,*options):
    script=ROOT/'evidence/capture-snapshot-rehearsal-20261130/capture-open.ps1'
    return subprocess.check_output([*PS,'-File',str(script),'-ProjectPath',project,*options],encoding='utf-8',timeout=100).strip()


def run_case(client,mode,sample,source,deadline,rows,workspace):
    pid=f'{mode}-{source.stem.replace(" ","-")[:39]}-{sample}-{time.time_ns()}'
    base=f'/projects/{pid}'
    project_path=None
    label=source.name if mode=='robust' else f'S{sample}'

    def step(name,operation):
        started=time.perf_counter()
        row={'case':label,'step':name}
        try:
            value,detail=operation()
            row.update(status='passed',detail=detail)
            return value
        except Exception as exc:
            row.update(status='failed',detail=str(exc))
            raise
        finally:
            row['seconds']=round(time.perf_counter()-started,3)
            rows.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
            (workspace/'stages.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')

    def upload():
        data=payload(client.post(base+'/attachments',params={'name':source.name if mode in ('soak','robust') else 'review-'+source.name},content=source.read_bytes()))
        return data['path'],{'bytes':data['size']}

    def recognize():
        reply=payload(client.post('/ai/chat',json={'project':pid,'message':'Analyze the attached schematic and create a design',
                                                  'attachments':[attached],'create_new_on_conflict':False}))
        graph=reply.get('proposal')
        if graph is None:
            raise RuntimeError(reply.get('reply') or 'The app returned no review proposal.')
        return graph,{'parts':len(graph['components']),'nets':len(graph['nets']),
                      'assigned_pins':sum(len(n['nodes']) for n in graph['nets']),'warnings':graph.get('warnings',[])+reply.get('warnings',[])}

    payload(client.post('/projects',json={'name':pid}))
    attached=step('upload',upload)
    try:
        if mode in ('soak','robust'):
            idle(deadline)
            graph=step('fresh recognition',recognize)
        else:
            graph=json.loads((ROOT/f'evidence/fresh-20261130-step1/original/S{sample}/recognized.json').read_bytes())
        if mode=='robust':return  # Degraded proposals remain in review.
        name=graph.get('image_metadata',{}).get('prepared_source') or attached.split('/')[-1]
        from urllib.parse import quote
        graph.setdefault('image_metadata',{})['review_source']={'name':name,'path':base+'/file?name='+quote('references/'+name,safe='')}
        if mode=='saved' and sample==2:
            for part in graph['components']:
                if part['ref']=='U76':part['value']='TC514100'
        def save():
            response=(client.post(base+'/review/load',json=graph) if mode in ('audit','saved')
                      else client.put(base+'/review',json={'circuit':graph}))
            payload(response)
            saved=payload(client.get(base+'/review'))['circuit']
            return saved,{'parts':len(saved['components']),'nets':len(saved['nets'])}
        graph=step('save review',save)

        def export():
            response=client.post(base+'/export/orcad-dsn',json={'circuit':graph,'preserve_connections':True})
            if not response.is_success:payload(response)
            design=payload(client.get(base+'/orcad'))['design']
            return design,{'verification':response.headers.get('X-Verification'),'footprints':design.get('footprints'),
                           'routing_ends':design.get('routing',{}).get('endpoint_verification',{}).get('free_end_count'),
                           'preview_error':design.get('preview_error')}
        idle(deadline)
        step('DSN export and readback',export)
        if mode in ('saved','soak'):
            def open_design():
                nonlocal project_path
                project_path=payload(client.post(base+'/orcad/open'))['path']
                capture_check(project_path)
                return None,Path(project_path).name
            idle(deadline)
            step('open Capture',open_design)

        def netlist():
            result=payload(client.post(base+'/orcad/netlist/generate'))
            from app.capture_netlist import audit_native
            physical=payload(client.get(base+'/orcad/netlist'))
            comparison=audit_native(graph['nets'],result['nets'],physical['nets'])
            if not comparison['passed']:raise RuntimeError(json.dumps(comparison))
            path=base+'/orcad/netlist/'+result['revision']+'/file'
            for format in ('native','kicad-xml'):
                response=client.get(path,params={'format':format})
                if not response.is_success:payload(response)
            return None,{'audit':comparison,'native_seconds':result['seconds'],'warnings':result['warnings']}
        idle(deadline,capture_pids(project_path) if project_path else ())
        step('native PCB netlist and graph audit',netlist)
    finally:
        if project_path:
            try:capture_check(project_path,'-Close')
            finally:
                for pid in capture_pids(project_path):
                    subprocess.run(['taskkill.exe','/PID',str(pid),'/T','/F'],capture_output=True,timeout=20)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['saved','audit','soak','robust'])
    parser.add_argument('--until',required=True,help='ISO finish time with offset, e.g. 2026-12-01T07:00:00+05:30')
    args=parser.parse_args()
    deadline=datetime.fromisoformat(args.until)
    if deadline.tzinfo is None:deadline=deadline.replace(tzinfo=ZoneInfo('Asia/Kolkata'))
    idle(deadline)
    workspace=HERE/(args.mode+'-'+str(time.time_ns()))
    workspace.mkdir()
    os.environ.update(WORKSPACE_ROOT=str(workspace/'projects'),STATE_ROOT=str(workspace/'state'),VISION_FALLBACK_API_KEY='')
    from fastapi.testclient import TestClient
    from app.main import app
    rows=[];failures=0
    samples=[1,4,2] if args.mode=='saved' else [1,3,4,5]
    cases=([(int(row['sample'][1:]),HERE/row['file']) for row in json.loads((HERE/'variants.json').read_bytes())]
           if args.mode=='robust' else [(n,ROOT/'samples/orcad'/f'Sample {n}.jpg.jpeg') for n in samples])
    with TestClient(app) as client:
        payload(client.get('/auth/dev'))
        for sample,source in cases:
            try:run_case(client,args.mode,sample,source,deadline,rows,workspace)
            except (RuntimeError,subprocess.SubprocessError) as error:
                print(f'{args.mode} {source.name}: {error}',file=sys.stderr,flush=True);failures+=1
    return bool(failures)


if __name__=='__main__':
    try:
        sys.exit(main())
    except TimeoutError as error:
        sys.exit(str(error))
