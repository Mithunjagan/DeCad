"""CPU text tokens for sheet images (RapidOCR on onnxruntime CPU; never the GPU), cached as JSON.

Pages are read in overlapping 1600-px tiles so 1.27 mm KiCad text stays readable.
Output per image: [{'text', 'conf', 'bbox': [x0,y0,x1,y1]}] in page pixels.

  python tools/detector/ocr_tokens.py <image> [<image> ...] --out <dir>
"""
import argparse
import json
from pathlib import Path

import numpy as np

TILE, STEP = 1600, 1300


def engine():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(det_use_cuda=False, cls_use_cuda=False, rec_use_cuda=False)


def tokens(ocr, gray):
    h, w = gray.shape
    found = []
    for y in range(0, max(1, h - TILE + STEP), STEP):
        for x in range(0, max(1, w - TILE + STEP), STEP):
            tile = gray[y:y + TILE, x:x + TILE]
            if tile.size == 0 or tile.min() > 200:
                continue
            result, _ = ocr(np.dstack([tile] * 3))
            for box, text, conf in result or []:
                b = np.asarray(box)
                found.append({'text': str(text), 'conf': round(float(conf), 3),
                              'bbox': [float(b[:, 0].min() + x), float(b[:, 1].min() + y), float(b[:, 0].max() + x), float(b[:, 1].max() + y)]})
    kept = []                                                     # tile overlaps read some text twice
    for t in sorted(found, key=lambda t: -t['conf']):
        x0, y0, x1, y1 = t['bbox']
        if not any(k['text'] == t['text'] and abs(k['bbox'][0] - x0) < 12 and abs(k['bbox'][1] - y0) < 12 for k in kept):
            kept.append(t)
    return kept


def main():
    import cv2
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('images', nargs='+', type=Path)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    ocr = engine()
    for image in args.images:
        target = args.out / f'{image.parent.name}.tokens.json'
        if target.exists():
            continue
        found = tokens(ocr, cv2.imread(str(image), cv2.IMREAD_GRAYSCALE))
        target.write_text(json.dumps(found), encoding='utf-8')
        print(image.parent.name, len(found), 'tokens', flush=True)


if __name__ == '__main__':
    main()
