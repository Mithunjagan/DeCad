"""Turn clean unseen sheets into the inputs judges bring: phone photos of a printed page and
old-textbook scans (yellowed paper, grain, slight skew, low dpi, heavy JPEG).

  backend/.venv/Scripts/python.exe tools/eval/stress/make_variants.py --out tools/eval/stress/cases src1.png src2.png ...
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'fuzz'))
from make_fuzz import phone_photo  # noqa: E402


def textbook_scan(image, seed, dpi_scale=0.55, skew=1.3):
    rng = np.random.default_rng(seed)
    gray = image.convert('L')
    gray = gray.resize((max(1, int(gray.width * dpi_scale)), max(1, int(gray.height * dpi_scale))), Image.LANCZOS)
    gray = gray.rotate(skew, expand=True, fillcolor=255, resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.7))
    ink = np.asarray(gray, dtype=np.float32) / 255
    paper = np.dstack([np.full_like(ink, 236), np.full_like(ink, 226), np.full_like(ink, 196)])
    out = paper * ink[..., None] + np.array([40, 35, 30]) * (1 - ink[..., None])
    out += rng.normal(0, 7, out.shape)
    return Image.fromarray(out.clip(0, 255).astype(np.uint8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('sources', nargs='+', type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for index, source in enumerate(args.sources):
        image = Image.open(source)
        if image.mode in ('RGBA', 'LA', 'PA') or 'transparency' in image.info:
            # Transparent renders: put the drawing on white paper, not on black.
            rgba = image.convert('RGBA')
            image = Image.alpha_composite(Image.new('RGBA', rgba.size, 'white'), rgba)
        image = image.convert('RGB')
        stem = source.parent.name if source.stem.startswith('raster') else source.stem
        if index % 2 == 0:
            phone_photo(image, 100 + index, angle=(-1) ** index * (4 + index), tilt=0.1 + 0.03 * index,
                        light=0.4, blur=1.1, size=4032).save(args.out / f'phone-{stem}.jpg', quality=87)
        else:
            textbook_scan(image, 200 + index).save(args.out / f'textbook-{stem}.jpg', quality=55)
        print('wrote variant of', source)


if __name__ == '__main__':
    main()
