"""Symbol-detector proposals for IC bodies the text-driven recognizer missed.

The detector (YOLO, ONNX export of tools/detector on detector/train) sees the sheet at a 1700-px long
side in 1024-px tiles with 256-px overlap (confidence 0.3, NMS 0.5), the setting it was evaluated at.
A proposal never replaces or moves a recognized part: the caller only adds a flagged placeholder for
an IC box that holds no recognized part and has traced pin wires ending on its outline.

S2SDN_IC_PROPOSALS=off disables it; S2SDN_DETECTOR_MODEL overrides the model path.
"""
import os
from pathlib import Path

import cv2
import numpy as np

CLASSES = ['resistor', 'capacitor', 'inductor', 'diode', 'led', 'bjt', 'mosfet', 'opamp', 'ic',
           'switch', 'connector', 'ground', 'power', 'junction']
LONG_SIDE, TILE, OVERLAP, CONF, IOU = 1700, 1024, 256, 0.3, 0.5
PROPOSAL_CONFIDENCE = 0.4
_SESSION = {}


def enabled():
    return os.getenv('S2SDN_IC_PROPOSALS', 'on').lower() not in ('0', 'off', 'false', 'no')


def model_path():
    return Path(os.getenv('S2SDN_DETECTOR_MODEL') or Path(__file__).resolve().parents[1] / '.state/models/symbol-detector.onnx')


def _session():
    if 'session' not in _SESSION:
        path = model_path()
        _SESSION['session'] = None
        if path.is_file():
            import onnxruntime as ort
            _SESSION['session'] = ort.InferenceSession(str(path), providers=['CPUExecutionProvider'])
    return _SESSION['session']


def _infer(session, gray):
    size = int(session.get_inputs()[0].shape[2]) if isinstance(session.get_inputs()[0].shape[2], int) else TILE
    h, w = gray.shape
    scale = size / max(h, w)
    resized = cv2.resize(gray, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    canvas = np.full((size, size), 114, np.uint8)
    canvas[:resized.shape[0], :resized.shape[1]] = resized
    blob = np.repeat(canvas[None, None].astype(np.float32) / 255.0, 3, axis=1)
    out = session.run(None, {session.get_inputs()[0].name: blob})[0][0]
    out = out.T if out.shape[0] < out.shape[1] else out
    scores_all = out[:, 4:]
    classes = scores_all.argmax(1)
    scores = scores_all[np.arange(len(classes)), classes]
    keep = scores >= CONF
    cx, cy, bw, bh = out[keep, 0], out[keep, 1], out[keep, 2], out[keep, 3]
    return np.stack([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], 1) / scale, scores[keep], classes[keep]


def detect(gray):
    """[{'cls', 'score', 'bbox'}] in the pixels of `gray`; [] when the model is unavailable."""
    session = _session()
    if session is None:
        return []
    H, W = gray.shape
    s = LONG_SIDE / max(H, W)
    small = cv2.resize(gray, (round(W * s), round(H * s)), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    h, w = small.shape
    step = TILE - OVERLAP
    xs = list(range(0, max(1, w - TILE) + 1, step)) or [0]
    ys = list(range(0, max(1, h - TILE) + 1, step)) or [0]
    if xs[-1] + TILE < w:
        xs.append(max(0, w - TILE))
    if ys[-1] + TILE < h:
        ys.append(max(0, h - TILE))
    found_boxes, found_scores, found_classes = [], [], []
    for y in ys:
        for x in xs:
            b, sc, cl = _infer(session, small[y:y + TILE, x:x + TILE])
            if len(b):
                found_boxes.append(b + [x, y, x, y]); found_scores.append(sc); found_classes.append(cl)
    if not found_boxes:
        return []
    boxes, scores, classes = np.concatenate(found_boxes), np.concatenate(found_scores), np.concatenate(found_classes)
    out = []
    for c in np.unique(classes):
        idx = np.where(classes == c)[0]
        xywh = [[float(b[0]), float(b[1]), float(b[2] - b[0]), float(b[3] - b[1])] for b in boxes[idx]]
        for k in np.array(cv2.dnn.NMSBoxes(xywh, scores[idx].tolist(), CONF, IOU)).reshape(-1):
            i = idx[int(k)]
            b = boxes[i]
            out.append({'cls': CLASSES[int(c)] if int(c) < len(CLASSES) else str(int(c)), 'score': round(float(scores[i]), 3),
                        'bbox': [float(max(0, b[0])) / s, float(max(0, b[1])) / s, float(min(w, b[2])) / s, float(min(h, b[3])) / s]})
    return out
