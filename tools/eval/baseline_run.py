"""Measure the current recognizer on all eight samples with fresh OCR. Measuring only.

Each sample runs in its own process through profile_eval.py recognition_gate (the scope of
the 24 Oct published numbers), then the cached library check, then run_eval.py
--resume-export on the same fresh graphs (native .DSN export, reopen and score; no second OCR).
Writes <out>/baseline.json and <out>/baseline-table.md.

  <CUDA python> tools/eval/baseline_run.py --out evidence/baseline-<date>
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/eval'))
import native_paths
from recognition_provenance import snapshot
from sprint_gate import SAMPLES, run, transient_gpu_failure

GT_DIR = ROOT / 'tools/eval/ground_truth'
OCT24 = {'recognition': ROOT / 'evidence/release-20261024/recognition-report.json',
         'library': ROOT / 'evidence/upgrade-20261024/final-fresh/library/report.json'}
OCT24_TOKENS = ROOT / 'evidence/upgrade-20261024/final-fresh/original'
READERS = ('detector', 'classifier', 'reader', 'schematic_reader')


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest() if Path(path).is_file() else None


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def catalog_pins(gt):
    """Physical pins of the ground-truth parts from the local catalog. An estimate, not ground truth."""
    db = sqlite3.connect(ROOT / 'backend/.state/recognition-catalog.sqlite')
    low = high = 0
    ambiguous, unresolved = [], []
    for ref, value in gt['components'].items():
        if re.fullmatch(r'[RC]\d+', ref):
            counts = [2]
        else:
            key = re.sub(r'[^A-Z0-9]', '', value.upper())
            rows = db.execute('select p.pins from names n join packages p on p.id=n.package where n.normalized=?', (key,))
            counts = sorted({len(json.loads(r[0])) for r in rows if r[0]})
        if not counts:
            unresolved.append(f'{ref}={value}')
            continue
        if len(counts) > 1:
            ambiguous.append(ref)
        low += counts[0]
        high += counts[-1]
    return {'min': low, 'max': high, 'ambiguous_parts': ambiguous, 'unresolved_parts': unresolved}


def summary(row, gt):
    if row is None or 'error' in row:
        return {'error': (row or {}).get('error', 'missing result')}
    found, real = row['parts_found'], row['parts_gt']
    exact = (not gt.get('partial') and real > 0 and found == real and row['parts_spurious'] == 0
             and row['values_ok'] == found and row['pins_exact'] == row['pins_gt'])
    return {'pins_exact': row['pins_exact'], 'pins_scored': row['pins_gt'], 'pins_present': row['pins_present'],
            'recognized_connections': row.get('connections', row.get('dsn_pins')),
            'parts_found': found, 'parts_real': real, 'parts_extra': row['parts_spurious'],
            'values_exact': row['values_ok'],
            'fully_exact_graph': 'not determinable (partial ground truth)' if gt.get('partial') and real else
                                 ('n/a (no ground-truth parts)' if not real else ('yes' if exact else 'no')),
            'missed_parts': row['missed_parts'], 'spurious_parts': row['spurious_parts'],
            'wrong_values': row['wrong_values'], 'wrong_pins': row['wrong_pins'],
            'value_counts': row.get('value_counts')}


def changes(new, old):
    """Which individual checkpoints moved, so every count difference can be explained."""
    if 'error' in new or old is None:
        return None
    key = lambda rows: {r[0] if isinstance(r, (list, tuple)) else r for r in rows}
    return {field: {'newly_failing': sorted(key(new[field]) - key(old[field])),
                    'newly_passing': sorted(key(old[field]) - key(new[field]))}
            for field in ('missed_parts', 'spurious_parts', 'wrong_values', 'wrong_pins')}


def main(args):
    if git('status', '--porcelain'):
        raise SystemExit('Commit or stash changes first: the baseline must measure a committed tree.')
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    env = {**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PYTHONPATH': str(ROOT / 'backend'), **native_paths.kicad_env()}
    frozen = snapshot()
    meta = {'date': time.strftime('%Y-%m-%d'), 'commit': git('rev-parse', 'HEAD'), 'branch': git('branch', '--show-current'),
            'python': sys.executable, 'command': ' '.join(sys.argv),
            'profile_sha256': sha256(ROOT / 'backend/pipeline_profiles.json'),
            'ocr_model_sha256': sha256(ROOT / 'checkpoints/schematic-ocr/model.onnx'),
            'gpu': subprocess.run(['nvidia-smi', '--query-gpu=name,driver_version', '--format=csv,noheader'],
                                  capture_output=True, text=True).stdout.strip(),
            'started': time.strftime('%Y-%m-%dT%H:%M:%S')}
    original, freshness = args.out / 'original', {}
    for name in args.samples:
        command = [sys.executable, 'tools/eval/profile_eval.py', 'recognition_gate', name, '--out', original]
        attempts = []
        for attempt in (1, 2):
            log = args.out / f'{name}.attempt-{attempt}.log'
            started = time.time()
            code = run(command, log, env, allow_failure=True)
            attempts.append({'attempt': attempt, 'exit_code': code, 'log': log.relative_to(ROOT).as_posix(),
                             'started': started, 'finished': time.time()})
            if not (attempt == 1 and transient_gpu_failure(code, log)):
                break
        last, tokens = attempts[-1], original / name / 'ocr-tokens.json'
        text = Path(ROOT / last['log']).read_text(encoding='utf-8', errors='replace')
        freshness[name] = {'attempts': attempts,
                           'tokens_mtime': tokens.stat().st_mtime if tokens.is_file() else None,
                           'tokens_written_during_worker': tokens.is_file() and last['started'] <= tokens.stat().st_mtime <= last['finished'],
                           'log_shows_ocr_and_wiring': f'{name}: OCR (' in text and f'{name}: wiring (' in text,
                           'tokens_sha256': sha256(tokens),
                           'oct24_tokens_sha256': sha256(OCT24_TOKENS / name / 'ocr-tokens.json')}
        print(name, 'exit', last['exit_code'], 'fresh' if freshness[name]['tokens_written_during_worker'] else 'NOT FRESH', flush=True)
    run([sys.executable, 'tools/eval/profile_eval.py', 'library_gate', original, '--out', args.out / 'library'],
        args.out / 'library.log', env, allow_failure=True)
    for name in args.samples:
        if (original / name / 'recognized.json').is_file():
            (args.out / 'dsn' / name).mkdir(parents=True, exist_ok=True)
            shutil.copy2(original / name / 'recognized.json', args.out / 'dsn' / name / 'recognized.json')
            sample, _, variant = name.partition('-')
            run([sys.executable, 'tools/eval/profile_eval.py', 'run_eval', sample[1:], *(['--variant', variant] if variant else []),
                 '--out', args.out / 'dsn', '--resume-export'], args.out / f'dsn-{name}.log', env, allow_failure=True)
    if snapshot() != frozen:
        raise SystemExit('Recognizer code or catalog changed during the baseline; results discarded.')
    read = lambda path: json.loads(path.read_text()) if path.is_file() else {}
    scopes = {'recognition': read(original / 'report.json'), 'library': read(args.out / 'library/report.json'),
              'dsn': read(args.out / 'dsn/report.json')}
    oct24 = {scope: read(path) for scope, path in OCT24.items()}
    samples = {}
    for name in args.samples:
        gt = json.loads((GT_DIR / f'{name.partition("-")[0]}.json').read_text())
        row = scopes['recognition'].get(name, {})
        samples[name] = {'partial_ground_truth': bool(gt.get('partial')), 'catalog_pin_estimate': catalog_pins(gt),
                         'fresh_ocr': row.get('fresh_ocr'), 'seconds': row.get('seconds'),
                         'cuda_all_readers': all('CUDAExecutionProvider' in row.get('providers', {}).get(r, []) for r in READERS),
                         'freshness': freshness[name]}
        for scope, rows in scopes.items():
            now = summary(rows.get(name), gt)
            then = summary(oct24.get(scope, {}).get(name), gt) if name in oct24.get(scope, {}) else None
            samples[name][scope] = {'now': now, 'oct24': then, 'changes': changes(now, then) if then else None}
            if scope == 'dsn' and name in rows:
                samples[name][scope]['dsn_passed'] = rows[name].get('dsn_passed')
    meta['finished'] = time.strftime('%Y-%m-%dT%H:%M:%S')
    result = {**meta, 'samples': samples}
    (args.out / 'baseline.json').write_text(json.dumps(result, indent=1))
    table = render(result)
    (args.out / 'baseline-table.md').write_text(table, encoding='utf-8')
    print(table)


def render(result):
    clear = ('S1', 'S3', 'S4', 'S5')
    lines = []
    for scope, title in (('recognition', 'Recognition (canonical; scope of the 24 Oct numbers)'),
                         ('library', 'Recognition + cached CAD library check'),
                         ('dsn', 'Native .DSN end-to-end (exported, reopened in Capture, scored)')):
        lines += [f'### {title}', '',
                  '| Sample | Scored pins exact | Recognizer pin connections | Catalog pin estimate | Parts found / real | Extra parts '
                  '| Exact values / found | Exact values / real | Fully exact graph | 24 Oct pins | 24 Oct parts | 24 Oct values |',
                  '|---|---|---|---|---|---|---|---|---|---|---|---|']
        total = {'pe': 0, 'ps': 0, 'pf': 0, 'pr': 0, 'x': 0, 'v': 0, 'ope': 0, 'opf': 0, 'ov': 0, 'old': True}
        for name, s in result['samples'].items():
            now, old = s[scope]['now'], s[scope]['oct24']
            est = s['catalog_pin_estimate']
            estimate = (f"{est['min']}" if est['min'] == est['max'] else f"{est['min']}–{est['max']}") + \
                       (f" + {len(est['unresolved_parts'])} parts unknown" if est['unresolved_parts'] else '')
            if 'error' in now:
                lines.append(f'| {name} | error: {now["error"][:60]} |||||||||||')
                continue
            f, r = now['parts_found'], now['parts_real']
            pins = f"{now['pins_exact']}/{now['pins_scored']}" if now['pins_scored'] else 'n/a (no checkpoints)'
            o = (lambda a, b: f'{a}/{b}') if old and 'error' not in old else (lambda a, b: '—')
            lines.append(f"| {name} | {pins} | {now['recognized_connections']} | {estimate} | {f}/{r} | {now['parts_extra']} | "
                         f"{now['values_exact']}/{f} | {now['values_exact']}/{r} | {now['fully_exact_graph']} | "
                         f"{o(old and old.get('pins_exact'), old and old.get('pins_scored'))} | "
                         f"{o(old and old.get('parts_found'), old and old.get('parts_real'))} | "
                         f"{o(old and old.get('values_exact'), old and old.get('parts_found'))} |")
            if name in clear:
                total.update(pe=total['pe'] + now['pins_exact'], ps=total['ps'] + now['pins_scored'], pf=total['pf'] + f,
                             pr=total['pr'] + r, x=total['x'] + now['parts_extra'], v=total['v'] + now['values_exact'])
                if old and 'error' not in old:
                    total.update(ope=total['ope'] + old['pins_exact'], opf=total['opf'] + old['parts_found'], ov=total['ov'] + old['values_exact'])
                else:
                    total['old'] = False
        pct = lambda a, b: f'{a}/{b} ({a / b:.1%})' if b else '—'
        lines += ['', f"**Four clear sheets (S1, S3, S4, S5):** scored pins {pct(total['pe'], total['ps'])}; "
                      f"parts {pct(total['pf'], total['pr'])}; extra parts {total['x']}; "
                      f"exact values {pct(total['v'], total['pf'])} of found, {pct(total['v'], total['pr'])} of real"
                      + (f"; 24 Oct: pins {total['ope']}/{total['ps']}, parts {total['opf']}/{total['pr']}, values {total['ov']}/{total['opf']}"
                         if total['old'] else '; no 24 Oct run in this scope') + '.', '']
    return '\n'.join(lines)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--samples', nargs='+', choices=SAMPLES, default=SAMPLES)
    from runtime_power import system_awake
    with system_awake():
        main(p.parse_args())
