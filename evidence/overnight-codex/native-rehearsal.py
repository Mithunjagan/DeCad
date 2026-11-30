"""Serialized upload/review/DSN/Capture/PCB rehearsal through the real app endpoints.

Uses FastAPI TestClient, with an isolated persistent workspace and no listening server.
Run from the repository root with backend/.venv/Scripts/python.exe.
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import quote
import xml.etree.ElementTree as ET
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


def idle(deadline):
    while True:
        now=datetime.now(deadline.tzinfo)
        if now>=deadline:
            raise TimeoutError('Machine stayed busy until the rehearsal deadline.')
        blockers=active()
        if not blockers:return
        print(json.dumps({'blocked_at':now.isoformat(),'processes':[(p['ProcessId'],p['Name']) for p in blockers]}),flush=True)
        time.sleep(min(15,max(0,(deadline-now).total_seconds())))


def payload(response):
    if not response.is_success:
        raise RuntimeError(f'HTTP {response.status_code}: {response.text[:1800]}')
    return response.json()


def capture_pids(project):
    return [p['ProcessId'] for p in active() if p['Name'].lower()=='capture.exe' and project.casefold() in (p['CommandLine'] or '').casefold()]


def capture_check(project,*options):
    script=ROOT/'evidence/capture-snapshot-rehearsal-20261130/capture-open.ps1'
    return subprocess.check_output([*PS,'-File',str(script),'-ProjectPath',project,*options],encoding='utf-8',timeout=100).strip()


def close_capture(project):
    started=capture_pids(project)
    forced=[]
    if started:
        try:
            capture_check(project,'-Close')
        except subprocess.SubprocessError:
            pass  # The process may have exited between the check and the close.
        for pid in capture_pids(project):
            subprocess.run(['taskkill.exe','/PID',str(pid),'/F'],capture_output=True,timeout=20)
            forced.append(pid)
    until=time.monotonic()+10
    while remaining:=capture_pids(project):
        if time.monotonic()>=until:
            raise RuntimeError(f'Capture still owns {Path(project).name}: PIDs {remaining}.')
        time.sleep(0.5)
    return {'closed_pids':started,'forced_pids':forced}


class RecognizerRefusal(RuntimeError):
    pass


def run_case(client,mode,sample,source,deadline,rows,workspace,value_fix=None,rotate_retry=False):
    pid=f'{mode}-{source.stem.replace(" ","-")[:39]}-{sample}-{time.time_ns()}'
    base=f'/projects/{pid}'
    project_path=None
    label=f'S{sample}/{source.name}' if mode=='robust' else f'S{sample}'

    def step(name,operation):
        started=time.perf_counter()
        row={'case':label,'step':name}
        try:
            value,detail=operation()
            row.update(status='passed',detail=detail)
            return value
        except RecognizerRefusal as exc:
            row.update(status='refused',detail=str(exc))
            raise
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
        request_started=time.time()
        response=client.post('/ai/chat',json={'project':pid,'message':'Analyze the attached schematic and create a design',
                                             'attachments':[attached],'create_new_on_conflict':False})
        if mode=='robust' and response.status_code==422:
            message=response.json().get('detail','')
            if isinstance(message,str) and re.search(r'\b(upload|try|rotate|crop|scan|retry|export|close|resize|sharper)\b',message,re.I):
                raise RecognizerRefusal(f'HTTP 422: {message}')
        reply=payload(response)
        if mode=='robust' and (reply.get('edits') or reply.get('output',{}).get('ready')):
            raise RuntimeError('Recognition applied or exported a judge variant before review.')
        graph=reply.get('proposal')
        if graph is None:
            raise RuntimeError(reply.get('reply') or 'The app returned no review proposal.')
        from app.ocr_runtime import runtime_status
        runtime=runtime_status()
        fresh_runtime=runtime if runtime.get('started',0)>=request_started else {}
        (workspace/('S'+str(sample)+'-'+source.stem.replace(' ','-')+'.review.json')).write_text(json.dumps(graph),encoding='utf-8')
        return graph,{'parts':len(graph['components']),'nets':len(graph['nets']),
                      'assigned_pins':sum(len(n['nodes']) for n in graph['nets']),'warnings':graph.get('warnings',[])+reply.get('warnings',[]),
                      'runtime':{key:fresh_runtime.get(key) for key in ('state','device','gpu_verified','elapsed_seconds','progress')},
                      'intake':graph.get('image_metadata',{}).get('intake')}

    payload(client.post('/projects',json={'name':pid}))
    attached=step('upload',upload)
    if rotate_retry:
        def rotate_source():
            target=payload(client.post(base+'/attachments/rotate',json={'path':attached,'quarter_turns':1}))['path']
            return target,{'file':Path(target).name,'clockwise_quarter_turns':1}
        attached=step('rotate source clockwise',rotate_source)
    try:
        if mode in ('soak','robust'):
            idle(deadline)
            graph=step('fresh recognition',recognize)
        else:
            graph=json.loads((ROOT/f'evidence/fresh-20261130-step1/original/S{sample}/recognized.json').read_bytes())
        if mode=='robust':return  # Degraded proposals remain in review.
        name=graph.get('image_metadata',{}).get('prepared_source') or attached.split('/')[-1]
        graph.setdefault('image_metadata',{})['review_source']={'name':name,'path':base+'/file?name='+quote('references/'+name,safe='')}
        if mode=='saved' and sample==2:
            for part in graph['components']:
                if part['ref']=='U76':part['value']='TC514100'
        def save():
            response=(client.post(base+'/review/load',json=graph) if mode in ('audit','saved')
                      else client.put(base+'/review',json={'circuit':graph}))
            payload(response)
            saved=payload(client.get(base+'/review'))
            return saved,{'parts':len(saved['circuit']['components']),'nets':len(saved['circuit']['nets'])}
        saved=step('save review',save)
        graph=saved['circuit']

        if value_fix:
            def correct_value():
                ref,replacement=value_fix
                component=next((part for part in graph['components'] if part['ref']==ref),None)
                if component is None:raise RuntimeError(f'The review has no {ref} to correct.')
                before=component['value'];component['value']=replacement
                edited=payload(client.put(base+'/review',json={'circuit':graph,'expected_revision':saved['revision']}))
                return edited['circuit'],{'ref':ref,'before':before,'after':replacement,'revision':edited['revision']}
            graph=step('correct reviewed value',correct_value)

        def export():
            response=client.post(base+'/export/orcad-dsn',json={'circuit':graph,'preserve_connections':True})
            if not response.is_success:payload(response)
            design=payload(client.get(base+'/orcad'))['design']
            return design,{'verification':response.headers.get('X-Verification'),'footprints':design.get('footprints'),
                           'routing_ends':design.get('routing',{}).get('endpoint_verification',{}).get('free_end_count'),
                           'preview_error':design.get('preview_error'),'pcb_readiness':design.get('pcb_readiness'),
                           'corrections':design.get('corrections')}
        idle(deadline)
        step('DSN export and readback',export)
        open_error=None
        if mode in ('saved','soak'):
            def open_design():
                nonlocal project_path
                project_path=payload(client.post(base+'/orcad/open'))['path']
                detail=capture_check(project_path)
                return None,detail
            idle(deadline)
            try:
                step('open Capture',open_design)
            except (RuntimeError,subprocess.SubprocessError) as error:
                open_error=error
            finally:
                if project_path:
                    step('close Capture',lambda:(None,close_capture(project_path)))
                    project_path=None

        def netlist():
            result=payload(client.post(base+'/orcad/netlist/generate'))
            from app.capture_netlist import audit_native,diff_nets,read_pstxnet
            physical=payload(client.get(base+'/orcad/netlist'))
            comparison=audit_native(graph['nets'],result['nets'],physical['nets'])
            if not comparison['passed']:raise RuntimeError(json.dumps(comparison))
            path=base+'/orcad/netlist/'+result['revision']+'/file'
            native=client.get(path,params={'format':'native'})
            xml=client.get(path,params={'format':'kicad-xml'})
            for response in (native,xml):
                if not response.is_success:payload(response)
            native_facts=read_pstxnet(native.text)
            xml_facts=[{'name':net.attrib['name'],'nodes':[node.attrib for node in net]}
                       for net in ET.fromstring(xml.content).findall('./nets/net')]
            if not diff_nets(result['nets'],native_facts,check_names=True)['passed'] or not diff_nets(physical['nets'],xml_facts,check_names=True)['passed']:
                raise RuntimeError('A downloaded netlist differs from the native result.')
            return None,{'audit':comparison,'native_seconds':result['seconds'],'warnings':result['warnings'],
                         'download_bytes':{'pstxnet':len(native.content),'kicad_xml':len(xml.content)}}
        idle(deadline)
        step('native PCB netlist and graph audit',netlist)
        if open_error:raise open_error
    finally:
        if project_path:
            close_capture(project_path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['saved','audit','soak','robust'])
    parser.add_argument('--until',required=True,help='ISO finish time with offset, e.g. 2026-12-01T07:00:00+05:30')
    parser.add_argument('--case',action='append',help='Run only a named case, e.g. S3 or S4/phone-style.jpg.')
    parser.add_argument('--value-fix',help='Apply a source-checked REF=VALUE correction to a single soak review.')
    parser.add_argument('--rotate-retry',action='store_true',help='Use the app’s rotation action before recognizing the sideways variants.')
    args=parser.parse_args()
    deadline=datetime.fromisoformat(args.until)
    if deadline.tzinfo is None:deadline=deadline.replace(tzinfo=ZoneInfo('Asia/Kolkata'))
    value_fix=None
    if args.value_fix:
        ref,separator,value=args.value_fix.partition('=')
        if args.mode!='soak' or len(args.case or [])!=1 or not separator or not ref or not value:
            parser.error('--value-fix REF=VALUE requires a single soak --case.')
        value_fix=(ref,value)
    idle(deadline)
    workspace=HERE/(args.mode+'-'+str(time.time_ns()))
    workspace.mkdir()
    os.environ.update(WORKSPACE_ROOT=str(workspace/'projects'),STATE_ROOT=str(workspace/'state'),VISION_FALLBACK_API_KEY='')
    from fastapi.testclient import TestClient
    from app.main import app
    from app import model_runtime
    # General vision reads this file directly, so keep the opt-in provider disabled in this run.
    model_runtime.VISION_FALLBACK_ENV=workspace/'local-only.env'
    model_runtime.VISION_FALLBACK_ENV.write_text('VISION_FALLBACK_API_KEY=\n',encoding='utf-8')
    rows=[];failures=0
    samples=[1,4,2] if args.mode=='saved' else [1,3,4,5]
    cases=([(int(row['sample'][1:]),HERE/row['file']) for row in json.loads((HERE/'variants.json').read_bytes())]
           if args.mode=='robust' else [(n,ROOT/'samples/orcad'/f'Sample {n}.jpg.jpeg') for n in samples])
    if args.case:
        by_name={(f'S{n}/{source.name}' if args.mode=='robust' else f'S{n}'):(n,source) for n,source in cases}
        if unknown:=set(args.case)-by_name.keys():parser.error('Unknown case(s): '+', '.join(sorted(unknown)))
        cases=[by_name[name] for name in dict.fromkeys(args.case)]
    if args.rotate_retry and (args.mode!='robust' or any(source.name!='rotate-90.jpg' for _,source in cases)):
        parser.error('--rotate-retry requires explicit robust rotation cases.')
    with TestClient(app) as client:
        payload(client.get('/auth/dev'))
        for sample,source in cases:
            try:run_case(client,args.mode,sample,source,deadline,rows,workspace,value_fix,args.rotate_retry)
            except RecognizerRefusal:continue
            except (RuntimeError,subprocess.SubprocessError) as error:
                print(f'{args.mode} {source.name}: {error}',file=sys.stderr,flush=True);failures+=1
    return bool(failures)


if __name__=='__main__':
    try:
        sys.exit(main())
    except TimeoutError as error:
        sys.exit(str(error))
