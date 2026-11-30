"""Wiring ground truth from KiCad demo projects (kicad-cli is the oracle, not DeCad).

For each demo project: copy it to a scratch folder, export the netlist (truth) and a
black-and-white vector PDF of every sheet, then for each sheet page keep the parts
placed on that page and the nets cut down to their pins. Each case gets a 300-dpi
PNG, a single-page vector PDF and truth.json in the wiring_metric "full" format
(every pin of every part, single-pin nets included).

The split is by PROJECT (no project has pages in both sets), seeded and fixed, so the
held-out set never shares a drawing style or design with the dev set. The dev set
also gets 200-dpi and blurred copies. Sallen-Key is kept out of both sets and
scored separately.

  backend/.venv/Scripts/python.exe tools/eval/wiring_gt/build_kicad_truth.py --out tools/eval/wiring_gt/cases
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'backend'))
from app.sexpr import parse  # noqa: E402

SEED = 'decad-wiring-gt-20261130'
SEPARATE = {'sallen_key'}


def kicad_dir():
    for line in (ROOT / 'backend/.env').read_text(encoding='utf-8').splitlines() if (ROOT / 'backend/.env').exists() else []:
        if line.startswith('S2SDN_KICAD_DIR='):
            return Path(line.split('=', 1)[1].strip())
    return Path(os.getenv('S2SDN_KICAD_DIR', ''))


def cli(*args, timeout=300):
    exe = kicad_dir() / 'bin' / ('kicad-cli.exe' if os.name == 'nt' else 'kicad-cli')
    result = subprocess.run([str(exe), *map(str, args)], capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f'kicad-cli {args[:3]} failed: {result.stderr[-400:]}')
    return result


def find(node, name):
    return [n for n in node if isinstance(n, list) and n and n[0] == name]


def first(node, name, default=None):
    hit = find(node, name)
    return hit[0] if hit else default


def value(node, name, default=None):
    hit = first(node, name)
    return hit[1] if hit is not None and len(hit) > 1 else default


def read_netlist(path):
    tree = parse(path.read_text(encoding='utf-8'))
    design = first(tree, 'design')
    sheets = {}
    for sheet in find(design, 'sheet') if design else []:
        sheets[value(sheet, 'name')] = int(value(sheet, 'number'))
    parts = {}
    for comp in find(first(tree, 'components'), 'comp'):
        ref = value(comp, 'ref')
        sheetpath = first(comp, 'sheetpath')
        parts[ref] = {'value': value(comp, 'value', ''), 'sheet': value(sheetpath, 'names') if sheetpath else '/',
                      'lib': '/'.join(str(x) for x in (value(first(comp, 'libsource') or [], 'lib', ''), value(first(comp, 'libsource') or [], 'part', '')))}
    nets = []
    for net in find(first(tree, 'nets'), 'net'):
        nodes = [(value(n, 'ref'), value(n, 'pin')) for n in find(net, 'node')]
        nets.append({'name': value(net, 'name'), 'nodes': nodes})
    return sheets, parts, nets


def page_cases(project_dir, root_sch, work, name):
    netlist, pdf = work / f'{name}.net', work / f'{name}.pdf'
    cli('sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', netlist, root_sch)
    cli('sch', 'export', 'pdf', '--black-and-white', '--exclude-pdf-property-popups',
        '--exclude-pdf-hierarchical-links', '--exclude-pdf-metadata', '-o', pdf, root_sch)
    sheets, parts, nets = read_netlist(netlist)
    by_page = defaultdict(list)
    for ref, part in parts.items():
        page = sheets.get(part['sheet'], 1)
        by_page[page].append(ref)
    return netlist, pdf, sheets, parts, nets, by_page


def write_case(out, case_id, pdf_path, page, refs, parts, nets, meta):
    import fitz
    folder = out / case_id
    folder.mkdir(parents=True, exist_ok=True)
    keep = set(refs)
    truth_nets = {}
    for net in nets:
        pins = sorted(f'{ref}.{pin}' for ref, pin in net['nodes'] if ref in keep)
        if pins:
            name = net['name']
            while name in truth_nets:
                name += "'"
            truth_nets[name] = pins
    truth = {'source': meta, 'components': {r: parts[r]['value'] for r in sorted(keep)}, 'nets': truth_nets}
    (folder / 'truth.json').write_text(json.dumps(truth, indent=1), encoding='utf-8')
    with fitz.open(pdf_path) as document:
        with fitz.open() as single:
            single.insert_pdf(document, from_page=page - 1, to_page=page - 1)
            single.save(folder / 'vector.pdf')
        pix = document[page - 1].get_pixmap(dpi=300, colorspace=fitz.csGRAY, alpha=False)
        pix.save(folder / 'raster300.png')
    return truth


def degraded(folder):
    """200-dpi and blurred copies of the 300-dpi raster (dev set only)."""
    from PIL import Image, ImageFilter
    image = Image.open(folder / 'raster300.png')
    w, h = image.size
    image.resize((round(w * 2 / 3), round(h * 2 / 3)), Image.LANCZOS).save(folder / 'raster200.png', dpi=(200, 200))
    image.filter(ImageFilter.GaussianBlur(1.6)).save(folder / 'blur300.png', dpi=(300, 300))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', type=Path, default=Path(__file__).parent / 'cases')
    ap.add_argument('--min-parts', type=int, default=4)
    ap.add_argument('--max-parts', type=int, default=90)
    ap.add_argument('--pages-per-project', type=int, default=3)
    args = ap.parse_args()
    demos = kicad_dir() / 'share' / 'kicad' / 'demos'
    projects = sorted(demos.rglob('*.kicad_pro'))
    args.out.mkdir(parents=True, exist_ok=True)
    manifest = {'seed': SEED, 'kicad_cli': cli('version').stdout.strip(), 'cases': []}
    with tempfile.TemporaryDirectory(prefix='kicad-truth-') as td:
        for pro in projects:
            rel = pro.parent.relative_to(demos).as_posix()
            name = pro.stem.replace(' ', '_')
            root_sch = pro.with_suffix('.kicad_sch')
            if not root_sch.exists():
                continue
            work = Path(td) / name
            shutil.copytree(pro.parent, work, ignore=shutil.ignore_patterns('*.kicad_pcb', '*.step', '*.wrl', '3d*', '*-backups'))
            try:
                netlist, pdf, sheets, parts, nets, by_page = page_cases(work, work / root_sch.name, work, name)
            except (RuntimeError, subprocess.TimeoutExpired, ValueError, KeyError, IndexError) as exc:
                print('skip', rel, exc)
                continue
            pages = sorted((p for p, refs in by_page.items() if args.min_parts <= len(refs) <= args.max_parts),
                           key=lambda p: -len(by_page[p]))[:args.pages_per_project]
            group = 'separate' if any(s in rel for s in SEPARATE) else None
            for page in pages:
                case_id = f'{name}-p{page}'
                meta = {'project': rel, 'page': page, 'sheet': next((k for k, v in sheets.items() if v == page), '/'),
                        'parts': len(by_page[page])}
                truth = write_case(args.out, case_id, pdf, page, by_page[page], parts, nets, meta)
                pins = sum(len(v) for v in truth['nets'].values())
                pairs = sum(len(v) * (len(v) - 1) // 2 for v in truth['nets'].values())
                manifest['cases'].append({'id': case_id, 'project': rel, 'group': group, 'parts': len(by_page[page]),
                                          'pins': pins, 'truth_pairs': pairs})
                print(f'{case_id:45s} parts {len(by_page[page]):3d} pins {pins:4d} pairs {pairs:5d}')
    # Split by project, deterministic: hash order, then fill dev to ~2/3 of the pages.
    split_projects = sorted({c['project'] for c in manifest['cases'] if c['group'] != 'separate'},
                            key=lambda p: hashlib.sha256((SEED + p).encode()).hexdigest())
    total = sum(c['group'] != 'separate' for c in manifest['cases'])
    dev_target, dev_count, assigned = round(total * 2 / 3), 0, {}
    for project in split_projects:
        count = sum(c['project'] == project for c in manifest['cases'])
        assigned[project] = 'dev' if dev_count + count <= dev_target or dev_count == 0 else 'heldout'
        if assigned[project] == 'dev':
            dev_count += count
    for case in manifest['cases']:
        if case['group'] != 'separate':
            case['group'] = assigned[case['project']]
        if case['group'] == 'dev':
            degraded(args.out / case['id'])
    (args.out / 'manifest.json').write_text(json.dumps(manifest, indent=1), encoding='utf-8')
    counts = defaultdict(int)
    for case in manifest['cases']:
        counts[case['group']] += 1
    print(dict(counts))


if __name__ == '__main__':
    main()
