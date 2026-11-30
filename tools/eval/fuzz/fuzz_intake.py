"""Run every fuzz case through ingestion.ingest with recognition stubbed out.

Shows what the intake layer does with each upload (pass / corrected / refused with message)
and proves nothing raises an unexpected exception. The end-to-end run is fuzz_api.py.

  backend/.venv/Scripts/python.exe tools/eval/fuzz/fuzz_intake.py [cases dir]
"""
import asyncio
import shutil
import tempfile
import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'backend'))
os.environ.pop('IMAGE_MODE', None); os.environ.pop('S2SDN_PIPELINE_PROFILE', None)
from app import ingestion  # noqa: E402
from app.engine import OperationError  # noqa: E402

seen = []


async def stub(path, mode=None):
    seen.append(Path(path).name)
    return ingestion.Circuit(components=[ingestion.Component(ref='R1', value='1K')])

ingestion._extract_image = stub


async def main(folder):
    crashes = 0
    work = Path(tempfile.mkdtemp(prefix='fuzz-intake-'))
    for source in sorted(folder.iterdir()):
        if '.prepared.' in source.name:
            continue
        case = work / source.name
        shutil.copy(source, case)
        seen.clear(); t = time.time()
        try:
            circuit, _ = await ingestion.ingest(case)
            notes = [w for w in circuit.warnings if 'R1' not in w][:3]
            print(f'PASS    {case.name:32s} -> {",".join(seen)} {notes} {time.time()-t:.1f}s')
        except OperationError as e:
            print(f'REFUSED {case.name:32s} {e} ({time.time()-t:.1f}s)')
        except Exception as e:
            crashes += 1
            print(f'CRASH   {case.name:32s} {type(e).__name__}: {e}')
            traceback.print_exc()
    shutil.rmtree(work, ignore_errors=True)
    print('unexpected exceptions:', crashes)
    return crashes

if __name__ == '__main__':
    sys.exit(asyncio.run(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / 'cases')))
