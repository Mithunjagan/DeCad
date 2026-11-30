"""Stress / fuzz test: run every file in a folder through the app's upload dispatcher (ingest), one at a time.

No ground truth exists for these, so each result records what a judge would see: refused
(with the message), recognized (parts, nets, connected pins, intake notes, top warnings) or
crashed. Outcomes are then checked by eye against each image (summary.md has a verdict column
to fill in). Cached per file; --force re-runs.

  backend/.venv/Scripts/python.exe tools/eval/stress/stress_run.py --cases tools/eval/stress/cases --out evidence/stress-20261130
"""
import argparse
import asyncio
import json
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'backend'))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cases', type=Path, default=Path(__file__).parent / 'cases')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    from app.pipeline_profile import configure
    from app.engine import OperationError
    from app.ingestion import ingest
    configure()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for source in sorted(p for p in args.cases.iterdir() if p.is_file() and '.prepared.' not in p.name and p.suffix != '.json'):
        cached = args.out / f'{source.name}.json'
        if cached.exists() and not args.force:
            rows.append(json.loads(cached.read_text(encoding='utf-8')))
            continue
        work = args.out / 'work'
        work.mkdir(exist_ok=True)
        copy = work / source.name
        copy.write_bytes(source.read_bytes())
        started = time.time()
        row = {'file': source.name}
        try:
            circuit, _ = asyncio.run(ingest(copy, 'hybrid_max_accuracy'))
            pins = sum(len(n.nodes) for n in circuit.nets)
            row.update(status='recognized', parts=len(circuit.components), nets=len(circuit.nets), connected_pins=pins,
                       refs=sorted(c.ref for c in circuit.components)[:40],
                       values=sorted({c.value for c in circuit.components})[:20],
                       intake=circuit.image_metadata.get('intake', {}).get('quality'),
                       notes=[w for w in circuit.warnings[:6]])
            (args.out / f'{source.name}.recognized.json').write_text(circuit.model_dump_json(), encoding='utf-8')
        except OperationError as exc:
            row.update(status='refused', message=str(exc)[:400])
        except Exception as exc:
            row.update(status='CRASH', message=f'{type(exc).__name__}: {exc}'[:400], trace=traceback.format_exc()[-1200:])
        row['seconds'] = round(time.time() - started, 1)
        cached.write_text(json.dumps(row, indent=1), encoding='utf-8')
        rows.append(row)
        print(f"{source.name:34s} {row['status']:10s} {row.get('parts', '')!s:>4} parts {row.get('nets', '')!s:>4} nets "
              f"{row['seconds']:6.1f}s {row.get('message', '')[:90]}", flush=True)
    lines = ['| file | outcome | parts | nets | pins | seconds | message / notes | verdict |', '|---|---|---|---|---|---|---|---|']
    for r in rows:
        lines.append(f"| {r['file']} | {r['status']} | {r.get('parts', '')} | {r.get('nets', '')} | {r.get('connected_pins', '')} | "
                     f"{r['seconds']} | {(r.get('message') or '; '.join(r.get('notes', [])[:2]))[:120]} | |")
    (args.out / 'summary.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    crashes = sum(r['status'] == 'CRASH' for r in rows)
    print(f'{len(rows)} files, {crashes} crashes')
    return 1 if crashes else 0


if __name__ == '__main__':
    sys.exit(main())
