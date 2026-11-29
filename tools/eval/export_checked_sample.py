"""Export an already measured image result, reopen DSN and generate native netlist."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'backend'))
from app import orcad_capture as oc
from run_eval import read_dsn, score, GT_DIR


def main(args):
    assert not args.output.exists(), 'Preserve earlier deliverables.'
    args.output.mkdir(parents=True)
    raw=json.loads(args.graph.read_text());calls=[];original=oc._run
    oc.TIMEOUT=180
    def audited(root,script,*values):
        started=time.monotonic();entry={'script':script}
        try:
            result=original(root,script,*values);entry['passed']=True;return result
        except Exception as error:
            entry.update(passed=False,error=str(error)[-2000:]);raise
        finally:
            entry['seconds']=round(time.monotonic()-started,2);calls.append(entry)
            (args.output/'native-processes.json').write_text(json.dumps(calls,indent=2))
            print(json.dumps(entry),flush=True)
    oc._run=audited
    graph,notes=oc.check(raw,ROOT/'backend/.state')
    (args.output/'library-checked-circuit.json').write_text(json.dumps(graph,indent=2))
    (args.output/'library-review-notes.json').write_text(json.dumps(notes,indent=2))
    for attempt in range(2):
        try:
            bundle,report=oc.export('Sample'+args.sample[1:]+'_Improved',graph,ROOT/'backend/.state');break
        except Exception as error:
            (args.output/f'export-attempt-{attempt+1}-failure.txt').write_text(str(error))
            if attempt:raise
    name='Sample'+args.sample[1:]+'_Improved'
    archive=args.output/(name+'_Project.zip');archive.write_bytes(bundle)
    project=args.output/name;project.mkdir()
    import io
    with zipfile.ZipFile(io.BytesIO(bundle)) as z:
        assert all((project/name).resolve().is_relative_to(project.resolve()) for name in z.namelist())
        z.extractall(project)
    dsn=next(project.glob('*.DSN'));parts,pins=read_dsn(dsn)
    measured=score(json.loads((args.ground_truth or GT_DIR/(args.sample+'.json')).read_text()),parts,pins,parts)
    measured.update(scope='Saved native DSN independently reopened; partial manually checked '+args.sample+' targets only',
                    dsn_sha256=hashlib.sha256(dsn.read_bytes()).hexdigest())
    (args.output/'source-comparison.json').write_text(json.dumps(measured,indent=2))
    assert measured['pins_exact']>=args.minimum_pins, 'An annotated observation was lost in native export.'
    required={'U31.19':'ADDA7','U31.1':'PRAD4','U31.38':'ADDA2','U15.1':'PRAD7','U28.4':'INST7'} if args.sample=='S4' else {}
    for key,value in required.items():
        assert pins.get(key)==value,(key,pins.get(key),value)
    net=project/'pcb-netlist';net.mkdir()
    root=oc.orcad_root();env={**os.environ,'CDSROOT':str(root),'PATH':str(root/'tools/bin')+os.pathsep+os.environ.get('PATH','')}
    command=[str(root/'tools/bin/pstswp.exe'),'-pst','-d',str(dsn.resolve()),'-n',str(net.resolve()),
             '-c',str(root/'tools/capture/allegro.cfg'),'-v','3','-l','31','-s','','-j','PCB Footprint','-hpath','HPathForCollision']
    result=subprocess.run(command,env=env,cwd=root/'tools/bin',capture_output=True,text=True,timeout=180)
    (args.output/'native-netlist.log').write_text(result.stdout+'\n'+result.stderr)
    files={p.name:p.stat().st_size for p in net.iterdir() if p.is_file()}
    verification={'returncode':result.returncode,'files':files,'passed':result.returncode==0 and all((net/f).is_file() for f in ('pstxnet.dat','pstxprt.dat','pstchip.dat')),
                  'scope':'Native PCB netlist generation, not full image accuracy'}
    (args.output/'pcb-netlist-verification.json').write_text(json.dumps(verification,indent=2))
    (args.output/'export-verification.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({'dsn':str(dsn),'annotated_pins_correct':measured['pins_exact'],'annotated_pins_total':measured['pins_gt'],'pcb_netlist':verification},indent=2),flush=True)
    assert verification['passed']


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--graph',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--sample',choices=['S1','S2','S3','S4','S5'],default='S4')
    parser.add_argument('--minimum-pins',type=int,default=0)
    parser.add_argument('--ground-truth',type=Path,help='Separately audited reference amendment; original reference is preserved.')
    main(parser.parse_args())
