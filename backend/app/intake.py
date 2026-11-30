"""Upload intake: validate any file before recognition and normalise phone photos.

Every check either passes the file through, writes a corrected copy (photo crop,
perspective, deskew, rotation) or raises OperationError with a reason a person can
act on. Clean scans pass through byte-for-byte so recognition sees the original.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

from .engine import OperationError

MAX_BYTES = 25 * 1024 * 1024
MAX_PIXELS = 100_000_000
MIN_LONG_SIDE = 320
MIN_SHORT_SIDE = 120
IMAGE_SUFFIXES = ('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tif', '.tiff')
DOCUMENT_SUFFIXES = ('.pdf',)
ANALYSIS_SIDE = 1600
PHOTO_TEXT_PX = 36      # median text-line height that reads like a 300-dpi scan (scan300: 35 px)
PHOTO_MAX_SIDE = 9917   # largest sheet the samples prove the GPU path handles

# Magic numbers of formats people actually hand over; the extension is not trusted.
SIGNATURES = [
    (b'\x89PNG\r\n\x1a\n', 'png'), (b'\xff\xd8\xff', 'jpeg'), (b'GIF87a', 'gif'), (b'GIF89a', 'gif'),
    (b'BM', 'bmp'), (b'II*\x00', 'tiff'), (b'MM\x00*', 'tiff'), (b'%PDF', 'pdf'),
    (b'PK\x03\x04', 'zip'), (b'\xd0\xcf\x11\xe0', 'ole'),
]


@dataclass
class Prepared:
    path: Path
    notes: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)


def sniff(head: bytes) -> str:
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return 'webp'
    if head[4:8] == b'ftyp' and head[8:12] in (b'heic', b'heix', b'mif1', b'msf1', b'heim', b'hevc', b'avif'):
        return 'heic' if head[8:12] != b'avif' else 'avif'
    for magic, kind in SIGNATURES:
        if head.startswith(magic):
            return kind
    if head.lstrip()[:5].lower() in (b'<?xml', b'<svg ') or b'<svg' in head[:512].lower():
        return 'svg'
    return 'unknown'


def check_file(path: Path) -> str:
    """Raise a clear OperationError for anything recognition cannot read; return the detected kind."""
    path = Path(path)
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise OperationError('The uploaded file could not be found. Upload it again.') from exc
    if size == 0:
        raise OperationError('The uploaded file is empty (0 bytes). Upload the schematic image again.')
    if size > MAX_BYTES:
        raise OperationError(f'The file is {size / 1048576:.0f} MB; the limit is 25 MB. Export it as a JPEG or PNG at 300 dpi.')
    with path.open('rb') as handle:
        kind = sniff(handle.read(512))
    if kind in ('heic', 'avif'):
        raise OperationError('HEIC/AVIF phone photos are not supported. Share or export the photo as JPEG (on iPhone: Settings > Camera > Formats > Most Compatible) and upload again.')
    if kind == 'gif':
        raise OperationError('GIF images are not supported for recognition. Save the schematic as PNG or JPEG.')
    if kind == 'svg':
        raise OperationError('SVG drawings are not supported yet. Print the SVG to PDF or export a 300 dpi PNG.')
    if kind in ('zip', 'ole'):
        raise OperationError('This is an Office or archive file, not an image. Export the schematic page as PDF or PNG.')
    if kind == 'unknown':
        raise OperationError(f'"{path.name}" is not a readable image or PDF. Upload a PNG, JPEG, TIFF, BMP, WebP or PDF schematic.')
    if kind == 'pdf' and path.suffix.lower() not in DOCUMENT_SUFFIXES:
        raise OperationError(f'"{path.name}" contains a PDF. Rename it to .pdf and upload again.')
    if kind != 'pdf' and path.suffix.lower() == '.pdf':
        raise OperationError(f'"{path.name}" is named .pdf but contains a {kind.upper()} image. Rename it with the right extension.')
    return kind


def open_image(path: Path):
    """Decode fully (so truncated files fail here, not inside recognition)."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with Image.open(path) as original:
            if original.width * original.height > MAX_PIXELS:
                raise OperationError(f'The image is {original.width}x{original.height} pixels (over 100 megapixels). Resize it to at most 10,000 pixels on the long side.')
            frames = getattr(original, 'n_frames', 1)
            original.load()
            orientation = original.getexif().get(274, 1) if hasattr(original, 'getexif') else 1
            image = ImageOps.exif_transpose(original)
            image.load()
            return image, {'format': original.format, 'mode': original.mode, 'frames': frames,
                           'exif_orientation': orientation, 'dpi': original.info.get('dpi')}
    except OperationError:
        raise
    except Image.DecompressionBombError as exc:
        raise OperationError('The image is too large to decode safely (over 100 megapixels). Resize it and upload again.') from exc
    except UnidentifiedImageError as exc:
        raise OperationError(f'"{Path(path).name}" could not be decoded as an image. The file may be damaged; export it again as PNG or JPEG.') from exc
    except (OSError, SyntaxError, ValueError, EOFError) as exc:
        raise OperationError(f'"{Path(path).name}" is damaged or incomplete ({exc}). Export it again as PNG or JPEG.') from exc
    except MemoryError as exc:
        raise OperationError('Not enough memory to open this image. Resize it to at most 10,000 pixels on the long side.') from exc


def to_gray_array(image):
    """8-bit grayscale numpy array; alpha is composited on white so transparent PNGs keep their ink."""
    import numpy as np
    from PIL import Image
    if image.mode in ('RGBA', 'LA', 'PA') or (image.mode == 'P' and 'transparency' in image.info):
        rgba = image.convert('RGBA')
        white = Image.new('RGBA', rgba.size, (255, 255, 255, 255))
        image = Image.alpha_composite(white, rgba)
    if image.mode in ('I;16', 'I;16B', 'I;16L', 'I', 'F'):
        array = np.asarray(image, dtype=np.float64)
        low, high = np.percentile(array, (0.5, 99.5))
        array = np.clip((array - low) / max(high - low, 1e-6) * 255, 0, 255)
        return array.astype(np.uint8)
    return np.asarray(image.convert('L'))


def _small(gray, side=ANALYSIS_SIDE):
    import cv2
    scale = min(1.0, side / max(gray.shape))
    if scale < 1.0:
        return cv2.resize(gray, (max(1, round(gray.shape[1] * scale)), max(1, round(gray.shape[0] * scale))), interpolation=cv2.INTER_AREA), scale
    return gray, 1.0


def page_quad(gray):
    """Corners of a bright paper sheet photographed on a darker background, or None.

A scan fills the frame, so its largest bright region covers almost the whole image
and no crop is proposed.
"""
    import cv2
    import numpy as np
    small, scale = _small(gray, 1000)
    blur = cv2.GaussianBlur(small, (5, 5), 0)
    _, mask = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    contour = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(contour) / float(small.shape[0] * small.shape[1])
    if not 0.2 <= area <= 0.93:
        return None
    hull = cv2.convexHull(contour)
    quad = None
    for epsilon in (0.02, 0.03, 0.05, 0.08):
        approx = cv2.approxPolyDP(hull, epsilon * cv2.arcLength(hull, True), True)
        if len(approx) == 4:
            quad = approx.reshape(4, 2).astype(np.float32)
            break
    if quad is None:
        rect = cv2.minAreaRect(hull)
        quad = cv2.boxPoints(rect).astype(np.float32)
    inside = np.zeros_like(small)
    cv2.fillConvexPoly(inside, quad.astype(np.int32), 255)
    if not inside.any() or not (inside == 0).any():
        return None
    contrast = float(small[inside > 0].mean()) - float(small[inside == 0].mean())
    if contrast < 30:
        return None
    return order_corners(quad / scale)


def order_corners(points):
    import numpy as np
    points = np.asarray(points, dtype=np.float32)
    total, diff = points.sum(1), np.diff(points, axis=1).ravel()
    return np.array([points[np.argmin(total)], points[np.argmin(diff)],
                     points[np.argmax(total)], points[np.argmax(diff)]], dtype=np.float32)


def warp_page(gray, quad):
    import cv2
    import numpy as np
    tl, tr, br, bl = quad
    width = int(round(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))))
    height = int(round(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))))
    target = np.array([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], dtype=np.float32)
    matrix = cv2.getPerspectiveTransform(quad.astype(np.float32), target)
    return cv2.warpPerspective(gray, matrix, (width, height), flags=cv2.INTER_CUBIC, borderValue=255)


def flatten_illumination(gray):
    """Divide out uneven lighting (phone shadows) so ink becomes dark on a white page."""
    import cv2
    import numpy as np
    small, scale = _small(gray, 800)
    background = cv2.morphologyEx(small, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (25, 25)))
    background = cv2.medianBlur(background, 21)
    background = cv2.resize(background, (gray.shape[1], gray.shape[0]), interpolation=cv2.INTER_LINEAR)
    flat = gray.astype(np.float32) / np.maximum(background.astype(np.float32), 1) * 255
    flat = np.clip(flat, 0, 255)
    low = np.percentile(flat, 1)
    flat = np.clip((flat - low) / max(255 - low, 1) * 255, 0, 255)
    return flat.astype(np.uint8)


def ink_mask(gray):
    import cv2
    return cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15)


def skew_angle(gray):
    """Dominant deviation (degrees) of long straight strokes from the image axes, or None."""
    import cv2
    import numpy as np
    small, _ = _small(gray)
    binary = ink_mask(small)
    lines = cv2.HoughLinesP(binary, 1, np.pi / 720, threshold=80, minLineLength=max(60, small.shape[1] // 12), maxLineGap=4)
    if lines is None:
        return None
    angles, weights = [], []
    for x0, y0, x1, y1 in lines[:, 0, :]:
        angle = math.degrees(math.atan2(y1 - y0, x1 - x0))
        deviation = ((angle + 45) % 90) - 45  # fold horizontal and vertical strokes together
        if abs(deviation) < 20:
            angles.append(deviation)
            weights.append(math.hypot(x1 - x0, y1 - y0))
    if len(angles) < 8:
        return None
    order = np.argsort(angles)
    angles, weights = np.asarray(angles)[order], np.asarray(weights)[order]
    median = float(angles[np.searchsorted(np.cumsum(weights), weights.sum() / 2)])
    agree = np.abs(angles - median) < 0.6
    if weights[agree].sum() < 0.5 * weights.sum():
        return None
    return float(np.average(angles[agree], weights=weights[agree]))


def rotate_gray(gray, degrees):
    import cv2
    height, width = gray.shape
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), degrees, 1.0)
    cos, sin = abs(matrix[0, 0]), abs(matrix[0, 1])
    new_w, new_h = int(height * sin + width * cos), int(height * cos + width * sin)
    matrix[0, 2] += new_w / 2 - width / 2
    matrix[1, 2] += new_h / 2 - height / 2
    return cv2.warpAffine(gray, matrix, (new_w, new_h), flags=cv2.INTER_CUBIC, borderValue=255)


_ENGINE = None


def _ocr():
    global _ENGINE
    if _ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR
        _ENGINE = RapidOCR()
    return _ENGINE


def text_boxes(small):
    """Text-line boxes from the fast detector; [] when unavailable."""
    import numpy as np
    try:
        boxes, _ = _ocr().text_det(np.dstack([small] * 3))
    except Exception:
        return []
    return [] if boxes is None else list(boxes)


def _box_size(box):
    import numpy as np
    box = np.asarray(box)
    return float(np.linalg.norm(box[1] - box[0])), float(np.linalg.norm(box[3] - box[0]))


def _crop(small, box):
    import numpy as np
    box = np.asarray(box).astype(int)
    x0, y0 = np.clip(box.min(0), 0, None)
    x1, y1 = box.max(0)
    crop = small[y0:y1 + 1, x0:x1 + 1]
    return np.ascontiguousarray(np.dstack([crop] * 3)) if crop.size and min(crop.shape[:2]) >= 6 else None


def read_quality(crops):
    """Number of crops the text recognizer reads confidently as 3+ alphanumeric characters."""
    import re
    if not crops:
        return 0
    try:
        results, _ = _ocr().text_rec(crops)
    except Exception:
        return 0
    return sum(score >= 0.9 and len(re.findall(r'[A-Za-z0-9]', text)) >= 3 for text, score in results)


def _view_reads(view, limit):
    import numpy as np
    boxes = text_boxes(view)
    sizes = [_box_size(b) for b in boxes]
    widest = [b for _, b in sorted(zip(sizes, boxes), key=lambda item: -max(item[0]))[:limit]]
    crops = [c for c in (_crop(view, b) for b in widest) if c is not None]
    return boxes, sizes, read_quality(crops), read_quality([np.ascontiguousarray(np.rot90(c, 2)) for c in crops])


def text_stats(gray, limit=40):
    """Text-line count, median text height (source pixels) and confident upright reads.

Quarter-turn detection was tried here and rejected: schematics carry so much
vertical pin text that read counts turned a clean upright sheet by 90 degrees.
Rotation is a one-click user action instead (rotate_upload).
"""
    small, scale = _small(gray, 2400)
    boxes, sizes, upright, _ = _view_reads(small, limit)
    heights = sorted(min(w, h) for w, h in sizes if max(w, h) > 1.8 * min(w, h))
    return {'text_lines': len(boxes), 'text_reads': upright,
            'text_height_px': round(heights[len(heights) // 2] / scale, 1) if heights else None}


def rotate_upload(path, quarter_turns):
    """Write a copy of an uploaded raster turned clockwise; returns the new path."""
    from PIL import Image
    path = Path(path)
    check_file(path)
    image, info = open_image(path)
    turns = int(quarter_turns) % 4
    if not turns:
        return path
    stem = path.stem.split('.rot')[0]
    target = path.with_name(f'{stem}.rot{90 * turns}.png')
    image.rotate(-90 * turns, expand=True).save(target, dpi=info['dpi'] or (300, 300))
    return target


def structure(gray):
    """How much of the ink sits in long straight horizontal/vertical strokes (schematic wiring)."""
    import cv2
    import numpy as np
    small, _ = _small(gray)
    binary = ink_mask(small)
    length = max(25, max(small.shape) // 40)
    horizontal = cv2.morphologyEx(binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (length, 1)))
    vertical = cv2.morphologyEx(binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, length)))
    lines = np.count_nonzero(horizontal | vertical)
    ink = np.count_nonzero(binary)
    return {'ink_fraction': round(ink / binary.size, 4), 'line_fraction': round(lines / binary.size, 5),
            'line_share_of_ink': round(lines / max(ink, 1), 3)}


def sharpness(gray):
    """Edge sharpness of the ink at native resolution on a bounded central crop (higher = crisper)."""
    import cv2
    import numpy as np
    height, width = gray.shape
    side = min(2400, height, width)
    y0, x0 = (height - side) // 2, (width - side) // 2
    crop = gray[y0:y0 + side, x0:x0 + side]
    grad = cv2.magnitude(cv2.Sobel(crop, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(crop, cv2.CV_32F, 0, 1, ksize=3))
    edges = grad[grad > 40]
    if edges.size < 200:
        return None
    return round(float(np.percentile(edges, 90)), 1)


def colourfulness(image):
    import numpy as np
    if image.mode not in ('RGB', 'RGBA', 'P', 'CMYK', 'YCbCr'):
        return 0.0
    small = image.convert('RGB')
    small.thumbnail((600, 600))
    hsv = np.asarray(small.convert('HSV'), dtype=np.float32)
    return round(float((hsv[..., 1] / 255 * (hsv[..., 2] / 255)).mean()), 3)


def assess(gray, image=None, text_reads=None):
    """Blank/non-schematic refusal and quality statistics; raises OperationError to refuse."""
    import numpy as np
    small, _ = _small(gray)
    spread = float(np.percentile(small, 99) - np.percentile(small, 1))
    if spread < 25 or float(small.std()) < 4:
        raise OperationError('The page looks blank: no drawing or text was found. Upload the schematic page itself.')
    stats = structure(gray)
    if image is not None:
        stats['colourfulness'] = colourfulness(image)
    stats['sharpness'] = sharpness(gray)
    if stats['ink_fraction'] > 0.45:
        raise OperationError('This image is mostly dark, not a schematic on light paper. Upload a scan or a photo of the printed schematic, or invert dark-theme screenshots first.')
    if stats['line_fraction'] < 0.0015 or stats['line_share_of_ink'] < 0.04:
        raise OperationError('This does not look like a schematic: almost no straight wiring lines were found. Upload a schematic drawing (scan, screenshot, PDF or a straight-on photo of the page).')
    if text_reads is not None and text_reads < 3 and stats['line_fraction'] < 0.006:
        raise OperationError('This does not look like a schematic: no readable labels and very little wiring were found. Upload a schematic drawing with readable reference designators.')
    return stats


def prepare_gray(gray, photo_hint=False):
    """Normalise one raster page. Returns (gray, notes, metadata, changed)."""
    import numpy as np
    notes, metadata, changed = [], {}, False
    quad = page_quad(gray)
    if quad is not None:
        gray = warp_page(gray, quad)
        notes.append('Photo detected: cropped to the paper and corrected the perspective.')
        metadata['page_quad'] = [[round(float(x), 1), round(float(y), 1)] for x, y in quad]
        changed = photo_hint = True
    if photo_hint:
        gray = flatten_illumination(gray)
        notes.append('Evened out the photo lighting before recognition.')
        changed = True
    metadata.update(text_stats(gray))
    if photo_hint and metadata.get('text_height_px'):
        # Photo pages come out with small text; the recognizer's low-resolution path would then
        # super-sample them past the GPU memory. Enlarge to scan-like text instead.
        factor = min(PHOTO_TEXT_PX / metadata['text_height_px'], PHOTO_MAX_SIDE / max(gray.shape))
        if factor > 1.15:
            import cv2
            gray = cv2.resize(gray, (round(gray.shape[1] * factor), round(gray.shape[0] * factor)), interpolation=cv2.INTER_CUBIC)
            metadata['photo_upscale'] = round(factor, 2)
            metadata['text_height_px'] = round(metadata['text_height_px'] * factor, 1)
    angle = skew_angle(gray)
    metadata['skew_degrees'] = None if angle is None else round(angle, 2)
    if angle is not None and 0.3 <= abs(angle) <= 15:
        gray = rotate_gray(gray, angle)
        notes.append(f'Straightened the page by {angle:+.1f} degrees.')
        changed = True
    return gray, notes, metadata, changed


def prepare_image(path) -> Prepared:
    """Validate a raster upload and return the path recognition should read."""
    from PIL import Image
    path = Path(path)
    check_file(path)
    image, info = open_image(path)
    width, height = image.size
    if max(width, height) < MIN_LONG_SIDE or min(width, height) < MIN_SHORT_SIDE:
        raise OperationError(f'The image is only {width}x{height} pixels, too small to read pin numbers. Upload at least {MIN_LONG_SIDE}x{MIN_SHORT_SIDE}; a 300 dpi scan or a full-resolution phone photo works best.')
    notes = []
    if info['frames'] > 1:
        notes.append(f'The image has {info["frames"]} frames; only the first was read.')
    try:
        gray = to_gray_array(image)
        exif = image.getexif() if hasattr(image, 'getexif') else {}
        photo_hint = bool(exif.get(271) or exif.get(272)) and info['format'] == 'JPEG'  # camera make/model
        gray, page_notes, metadata, changed = prepare_gray(gray, photo_hint)
        metadata['quality'] = assess(gray, image, metadata.get('text_reads'))
    except OperationError:
        raise
    except MemoryError as exc:
        raise OperationError('Not enough memory to prepare this image. Resize it to at most 6,000 pixels on the long side.') from exc
    notes += page_notes
    exif_turned = info['exif_orientation'] not in (None, 1)
    needs_copy = changed or exif_turned or image.mode not in ('RGB', 'L') or info['format'] not in ('JPEG', 'PNG')
    metadata.update(source_size=[width, height], source_format=info['format'], source_mode=info['mode'])
    if not needs_copy:
        return Prepared(path, notes, metadata)
    target = path.with_name(path.stem + '.prepared.png')
    # Save the normalised grayscale: it is already upright, alpha-composited and 8-bit.
    Image.fromarray(gray).save(target, dpi=info['dpi'] or (300, 300))
    metadata['prepared_source'] = target.name
    if exif_turned and not changed:
        notes.append('Applied the camera orientation tag so the page is upright.')
    return Prepared(target, notes, metadata)


def frame_count(path) -> int:
    """Frames in a TIFF after the format check; a damaged file raises a clear OperationError."""
    from PIL import Image
    check_file(path)
    try:
        with Image.open(path) as image:
            return getattr(image, 'n_frames', 1)
    except Exception as exc:
        raise OperationError(f'"{Path(path).name}" could not be decoded as a TIFF image. Export it again as PNG or JPEG.') from exc


def check_document(path) -> None:
    """Fail early with a clear reason for PDFs recognition cannot open."""
    check_file(path)
    if Path(path).suffix.lower() != '.pdf':
        return
    import fitz
    try:
        with fitz.open(path) as document:
            if document.needs_pass:
                raise OperationError('The PDF is password protected. Unlock it and upload again.')
            if len(document) == 0:
                raise OperationError('The PDF has no pages.')
    except OperationError:
        raise
    except Exception as exc:
        raise OperationError(f'"{Path(path).name}" is a damaged PDF that cannot be opened ({type(exc).__name__}). Export it again or upload a PNG of the page.') from exc


def friendly(exc: BaseException) -> str:
    """Turn an unexpected recognition exception into an actionable message."""
    text = str(exc)
    if 'components' in text and ('at least 1' in text or 'too_short' in text):
        return 'No schematic components were recognized in this image. Check that it is a schematic with readable reference designators (R1, U3, ...); a sharper 300 dpi scan helps.'
    if isinstance(exc, MemoryError):
        return 'The computer ran out of memory while reading this image. Close other programs or upload a smaller image.'
    return f'Recognition stopped on this file ({type(exc).__name__}). Nothing was exported. Try a straight-on 300 dpi scan or PNG of the schematic.'


def clarify(message: str) -> str:
    """Internal failure text (tracebacks, schema dumps, GPU allocator errors) as a message a person can act on."""
    if 'BFCArena' in message or 'Failed to allocate memory' in message or 'out of memory' in message.lower():
        return ('Recognition ran out of GPU memory on this image. Nothing was exported. Upload a straight-on scan or a '
                'smaller image (about 5000 px on the long side), or close other GPU programs and retry.')
    if 'validation error for Circuit' in message:
        rest = message.split('validation error for Circuit', 1)[1].strip().splitlines()
        field = rest[0] if rest else ''
        return ('Recognition produced a result that could not be checked (' + field[:60] + '). Nothing was exported. '
                'Review the sheet for unusual reference names or an extreme page shape, or crop it and retry.')
    if 'Traceback (most recent call last)' in message:
        head = message.split('Traceback (most recent call last)', 1)[0].rstrip(': ' + chr(10))
        return (head or 'Recognition failed') + ': an internal error stopped this file. Nothing was exported. Try a straight-on 300 dpi scan or PNG.'
    return message
