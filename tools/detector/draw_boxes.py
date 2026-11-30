"""Draw YOLO boxes (and exported pin points) on random dataset images to check the labels.

  backend/.venv/Scripts/python.exe -I tools/detector/draw_boxes.py <dataset> --n 10 --out <dir>
"""
import argparse
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw

COLOURS = ['#e6194b', '#3cb44b', '#4363d8', '#f58231', '#911eb4', '#42d4f4', '#f032e6', '#9a6324', '#469990',
           '#800000', '#000075', '#808000', '#e6beff', '#aaffc3', '#ffd8b1', '#a9a9a9']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dataset', type=Path)
    ap.add_argument('--n', type=int, default=10)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--seed', type=int, default=3)
    ap.add_argument('--want', default='zigzag:3,bjt:2,opamp:2', help='minimum images showing these classes/styles')
    args = ap.parse_args()
    names = json.loads((args.dataset / 'data.yaml').read_text().split('names:', 1)[1].strip())
    images = sorted((args.dataset / 'images').rglob('*.jpg'))
    random.Random(args.seed).shuffle(images)
    labelled = [p for p in images if (args.dataset / 'labels' / p.parent.name / f'{p.stem}.txt').read_text().strip()]
    def tags(p):
        meta = json.loads((args.dataset / 'meta' / p.parent.name / f'{p.stem}.json').read_text())
        return set(meta['classes']) | set(meta.get('styles', []))
    chosen = []
    for item in filter(None, args.want.split(',')):
        key, n = item.split(':')
        chosen += [p for p in labelled if key in tags(p) and p not in chosen][:int(n)]
    labelled = chosen + [p for p in labelled if p not in chosen]
    args.out.mkdir(parents=True, exist_ok=True)
    for i, path in enumerate(labelled[:args.n]):
        image = Image.open(path).convert('RGB')
        w, h = image.size
        draw = ImageDraw.Draw(image)
        meta = json.loads((args.dataset / 'meta' / path.parent.name / f'{path.stem}.json').read_text())
        styles = meta.get('styles', [])
        lines = [l for l in (args.dataset / 'labels' / path.parent.name / f'{path.stem}.txt').read_text().split('\n') if l.strip()]
        for k, line in enumerate(lines):
            c, x, y, bw, bh = line.split()
            c, x, y, bw, bh = int(c), float(x) * w, float(y) * h, float(bw) * w, float(bh) * h
            draw.rectangle([x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2], outline=COLOURS[c], width=3)
            label = names[c] + (' (zigzag)' if k < len(styles) and styles[k] == 'zigzag' else '')
            draw.text((x - bw / 2 + 2, y - bh / 2 - 11), label, fill=COLOURS[c])
        for pins in meta['pins']:
            for p in pins:
                px, py = p['xy']
                draw.ellipse([px - 4, py - 4, px + 4, py + 4], outline='#ff00ff', width=2)
        draw.text((6, 6), f"{path.parent.name}/{path.stem}  {' '.join(meta['aug'])}", fill='#ff0000')
        image.save(args.out / f'check_{i:02d}.jpg', quality=88)
    print('wrote', min(args.n, len(labelled)), 'images to', args.out)


if __name__ == '__main__':
    main()
