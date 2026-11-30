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
    args = ap.parse_args()
    names = json.loads((args.dataset / 'data.yaml').read_text().split('names:', 1)[1].strip())
    images = sorted((args.dataset / 'images').rglob('*.jpg'))
    random.Random(args.seed).shuffle(images)
    labelled = [p for p in images if (args.dataset / 'labels' / p.parent.name / f'{p.stem}.txt').read_text().strip()]
    args.out.mkdir(parents=True, exist_ok=True)
    for i, path in enumerate(labelled[:args.n]):
        image = Image.open(path).convert('RGB')
        w, h = image.size
        draw = ImageDraw.Draw(image)
        for line in (args.dataset / 'labels' / path.parent.name / f'{path.stem}.txt').read_text().split('\n'):
            if not line.strip():
                continue
            c, x, y, bw, bh = line.split()
            c, x, y, bw, bh = int(c), float(x) * w, float(y) * h, float(bw) * w, float(bh) * h
            draw.rectangle([x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2], outline=COLOURS[c], width=3)
            draw.text((x - bw / 2 + 2, y - bh / 2 - 11), names[c], fill=COLOURS[c])
        meta = json.loads((args.dataset / 'meta' / path.parent.name / f'{path.stem}.json').read_text())
        for pins in meta['pins']:
            for p in pins:
                px, py = p['xy']
                draw.ellipse([px - 4, py - 4, px + 4, py + 4], outline='#ff00ff', width=2)
        draw.text((6, 6), f"{path.parent.name}/{path.stem}  {' '.join(meta['aug'])}", fill='#ff0000')
        image.save(args.out / f'check_{i:02d}.jpg', quality=88)
    print('wrote', min(args.n, len(labelled)), 'images to', args.out)


if __name__ == '__main__':
    main()
