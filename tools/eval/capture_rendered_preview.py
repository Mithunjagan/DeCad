"""Open a generated project in an owned Capture GUI and use capDumpPageImage.

Uses one fresh application instance per project; never sends commands to a user's
pre-existing Capture window. The native image is kept separately from readback SVGs.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from PIL import Image
from capture_console_command import command,dismiss_known_notice,focus_project
import native_paths


def main(args):
    project=args.project.resolve();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    dsn=next(project.parent.glob('*.DSN'))
    before=hashlib.sha256(dsn.read_bytes()).hexdigest()
    orcad=native_paths.orcad_root();tools_bin=orcad/'tools/bin'
    env={**os.environ,'CDSROOT':str(orcad),'PATH':str(tools_bin)+os.pathsep+os.environ.get('PATH','')}
    process=subprocess.Popen([str(tools_bin/'Capture.exe'),str(project)],cwd=project.parent,env=env)
    print('Owned Capture GUI:',process.pid,project,flush=True)
    receipt=out/'native-gui-open.txt';image=out/'capture-rendered.png'
    delivered=False;notices=[]
    try:
        # Cold Capture startup can spend more than a minute initializing the
        # installed product before exposing its project manager and console.
        for attempt in range(60):
            if process.poll() is not None:raise RuntimeError('Owned Capture process exited before validation')
            notices+=dismiss_known_notice(process.pid)
            if attempt and attempt%8==0 and not image.exists():delivered=False
            if not delivered:
                if not focus_project(process.pid):time.sleep(2);continue
                text=('OPage {SCHEMATIC1} {PAGE1}; after 800 {ZoomAll; after 500 {'
                      'set f [open {'+receipt.as_posix()+'} w]; puts $f [GetActiveOpjName]; '
                      'puts $f [capDumpPageImage {'+image.as_posix()+'}]; close $f}}')
                try:command(process.pid,text);delivered=True
                except RuntimeError:pass
            if receipt.exists() and image.exists():
                opened=receipt.read_text().splitlines()
                if str(project).lower()!=opened[0].lower():raise RuntimeError('Capture opened a different project: '+opened[0])
                if opened[-1]!='1':raise RuntimeError('Capture renderer did not confirm image export')
                # Capture can emit RGBA PNGs with unusual metadata. An RGB copy
                # preserves its native pixels for portable document viewers.
                native=Image.open(image);size=native.size
                if min(size)<100:raise RuntimeError('Native rendering is empty or not ready')
                native.convert('RGB').save(out/'capture-rendered-visible.png')
                result={'passed':True,'renderer':'OrCAD Capture GUI capDumpPageImage','pid':process.pid,
                        'opened_project':opened[0],'image_size':size,'dsn_sha256_before':before,
                        'dsn_sha256_after':hashlib.sha256(dsn.read_bytes()).hexdigest(),
                        'installation_notices':notices}
                result['dsn_unchanged']=result['dsn_sha256_before']==result['dsn_sha256_after']
                (out/'capture-gui-verification.json').write_text(json.dumps(result,indent=2))
                print(json.dumps(result),flush=True);return 0
            time.sleep(2)
        raise RuntimeError('Capture GUI validation timed out; inspect the installation dialog, no success claimed')
    except Exception as exc:
        (out/'capture-gui-verification.json').write_text(json.dumps({'passed':False,'error':str(exc),'pid':process.pid},indent=2))
        print(str(exc),flush=True);return 1
    finally:
        # Only this script's new process is closed. It is never asked to save or
        # to replace a reviewed design, and no user process is terminated.
        if process.poll() is None:process.terminate()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    raise SystemExit(main(parser.parse_args()))
