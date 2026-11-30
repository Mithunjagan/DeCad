"""Generate the live-judging fuzz set: 30+ awkward uploads (wrong format, huge, tiny, photo,
rotated, partial, non-schematic). Output is generated data; it is not committed.

  python tools/eval/fuzz/make_fuzz.py [--out tools/eval/fuzz/cases]
"""
import argparse
import io
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[3]
SAMPLES = ROOT / 'samples' / 'orcad'


def phone_photo(src, seed, angle=8, tilt=0.12, light=0.45, blur=1.2, size=4032):
    """Paste a page onto a dark desk with perspective, uneven light, noise and blur."""
    import cv2
    rng = np.random.default_rng(seed)
    page = np.asarray(src.convert('L'))
    scale = size * 0.8 / max(page.shape)
    page = cv2.resize(page, (int(page.shape[1] * scale), int(page.shape[0] * scale)), interpolation=cv2.INTER_AREA)
    h, w = page.shape
    H, W = int(size * 0.75), size
    cx, cy = W / 2, H / 2
    corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    a = math.radians(angle)
    target = []
    for (x, y), k in zip(corners, [(-1, -1), (1, -1), (1, 1), (-1, 1)]):
        px, py = x - w / 2, y - h / 2
        px *= 1 + tilt * k[1] * 0.5
        rx, ry = px * math.cos(a) - py * math.sin(a), px * math.sin(a) + py * math.cos(a)
        target.append([cx + rx * 0.92, cy + ry * 0.92])
    matrix = cv2.getPerspectiveTransform(corners, np.float32(target))
    desk = np.full((H, W), 70, np.uint8)
    desk = (desk + rng.normal(0, 6, desk.shape)).clip(0, 255).astype(np.uint8)
    warped = cv2.warpPerspective(page, matrix, (W, H), borderValue=0)
    mask = cv2.warpPerspective(np.full_like(page, 255), matrix, (W, H))
    out = np.where(mask > 0, warped, desk).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    shade = 1 - light * (xx / W) * 0.8 - light * 0.3 * (yy / H)
    out = out * shade + rng.normal(0, 4, out.shape)
    out = cv2.GaussianBlur(out.clip(0, 255).astype(np.uint8), (0, 0), blur)
    rgb = np.dstack([out, (out * 0.97).astype(np.uint8), (out * 0.92).astype(np.uint8)])
    return Image.fromarray(rgb)


def natural_photo(seed, size=(3000, 2000)):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size[1], 0:size[0]] / max(size)
    rgb = np.dstack([np.sin(xx * 6 + seed) * 80 + 150, np.cos(yy * 5) * 70 + 120, (xx + yy) * 90 + 60])
    img = Image.fromarray(rgb.clip(0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(img)
    for _ in range(40):
        x, y, r = rng.integers(0, size[0]), rng.integers(0, size[1]), rng.integers(30, 300)
        draw.ellipse([x - r, y - r, x + r, y + r], fill=tuple(int(v) for v in rng.integers(0, 255, 3)))
    return img.filter(ImageFilter.GaussianBlur(6))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, default=Path(__file__).parent / 'cases')
    out = ap.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    s2 = Image.open(SAMPLES / 'Sample 2.jpg.jpeg').convert('RGB')
    s4 = Image.open(SAMPLES / 'Sample 4.jpg.jpeg').convert('RGB')
    s4_bytes = (SAMPLES / 'Sample 4.jpg.jpeg').read_bytes()
    cases = {}
    def save(name, image, **kw):
        image.save(out / name, **kw)
    # Wrong or damaged files
    (out / '01-empty.jpg').write_bytes(b'')
    (out / '02-text-as.png').write_text('this is not an image\n' * 20)
    (out / '03-truncated.jpg').write_bytes(s4_bytes[:len(s4_bytes) // 3])
    (out / '04-pdf-named.png').write_bytes(b'%PDF-1.4\n%garbage\n' + bytes(range(256)) * 4)
    save('05-png-named.pdf', s2, format='PNG')
    (out / '06-corrupt.pdf').write_bytes(b'%PDF-1.7\n' + np.random.default_rng(1).bytes(5000))
    (out / '07-heic-photo.heic').write_bytes(b'\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic' + b'\x00' * 200)
    save('08-animated.gif', s2.convert('P'), format='GIF')
    (out / '09-drawing.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"><line x1="0" y1="0" x2="100" y2="100" stroke="black"/></svg>')
    (out / '10-docx-as.jpg').write_bytes(b'PK\x03\x04' + b'\x00' * 500)
    # Size extremes
    save('11-tiny-48px.png', s2.resize((48, 34)))
    save('12-one-pixel.jpg', Image.new('RGB', (1, 1), 'white'))
    save('13-thumbnail-400px.jpg', s2.resize((400, 283)))
    Image.new('L', (12000, 12000), 255).save(out / '14-huge-144mp.png', optimize=False)
    save('15-panorama-strip.png', s4.crop((0, 3000, 9917, 3400)))
    # Content extremes
    save('16-blank-page.png', Image.new('RGB', (2480, 3508), 'white'))
    save('17-black.png', Image.new('RGB', (2000, 1500), 'black'))
    save('18-noise.png', Image.fromarray(np.random.default_rng(2).integers(0, 255, (1500, 2000), dtype=np.uint8)))
    save('19-colour-photo.jpg', natural_photo(3), quality=90)
    ui = ROOT / 'frontend_screenshot.png'
    if ui.exists():
        save('20-ui-screenshot.png', Image.open(ui).convert('RGB'))
    else:
        save('20-ui-screenshot.png', natural_photo(4))
    # Pixel formats
    rgba = s2.convert('RGBA'); alpha = np.asarray(s2.convert('L')); rgba.putalpha(Image.fromarray(255 - alpha))
    save('21-transparent.png', rgba)
    save('22-16bit.png', Image.fromarray((np.asarray(s2.convert('L')).astype(np.uint16) * 257)))
    save('23-cmyk.jpg', s2.convert('CMYK'), quality=92)
    save('24-palette.png', s2.convert('P', palette=Image.ADAPTIVE, colors=16))
    frames = [s2, s2.rotate(90, expand=True)]
    frames[0].save(out / '25-multipage.tif', save_all=True, append_images=frames[1:])
    # Geometry
    save('26-rot90.png', s2.rotate(90, expand=True))
    save('27-rot180.png', s2.rotate(180))
    save('28-rot270.png', s2.rotate(270, expand=True))
    save('29-skew4.png', s2.rotate(4, expand=True, fillcolor='white', resample=Image.BICUBIC))
    save('30-partial-quarter.jpg', s4.crop((0, 0, 4958, 3508)), quality=92)
    save('31-phone-photo-s4.jpg', phone_photo(s4, 5), quality=88)
    save('32-phone-photo-s4-steep.jpg', phone_photo(s4, 6, angle=-14, tilt=0.25, light=0.6, blur=1.6), quality=85)
    save('33-phone-photo-s2.jpg', phone_photo(s2, 7, angle=5, size=3000), quality=88)
    save('34-s4-rot90.jpg', s4.rotate(90, expand=True), quality=92)
    print(len(list(out.iterdir())), 'cases in', out)


if __name__ == '__main__':
    main()
