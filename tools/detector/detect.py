"""YOLO (ultralytics ONNX export) symbol detector on CPU: image -> [{'cls', 'bbox', 'score'}].

Large sheets are read in overlapping tiles at the training scale (the model was trained on
1024-px tiles of 300-dpi renders), then merged with per-class NMS. The output plugs straight
into trace_wires.trace(gray, boxes).

  python tools/detector/detect.py best.onnx sheet.png [--names data.yaml] [--out boxes.json]
"""
import argparse
import json
from pathlib import Path

import numpy as np

CLASSES = ['resistor', 'capacitor', 'inductor', 'diode', 'led', 'bjt', 'mosfet', 'opamp', 'ic',
           'switch', 'connector', 'ground', 'power', 'junction']


class Detector:
    def __init__(self, model, names=None, conf=0.35, iou=0.5, tile=1024, overlap=0.25):
        import onnxruntime as ort
        self.session = ort.InferenceSession(str(model), providers=['CPUExecutionProvider'])
        self.input = self.session.get_inputs()[0]
        shape = self.input.shape
        self.size = int(shape[2]) if isinstance(shape[2], int) else tile
        self.names = names or CLASSES
        self.conf, self.iou, self.tile, self.overlap = conf, iou, tile, overlap

    def _infer(self, gray):
        """One square-ish crop -> raw (boxes xyxy in crop px, scores, classes)."""
        import cv2
        h, w = gray.shape
        scale = self.size / max(h, w)
        resized = cv2.resize(gray, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
        canvas = np.full((self.size, self.size), 114, np.uint8)
        canvas[:resized.shape[0], :resized.shape[1]] = resized          # letterbox, top-left anchored
        blob = np.repeat(canvas[None, None].astype(np.float32) / 255.0, 3, axis=1)
        out = self.session.run(None, {self.input.name: blob})[0][0]     # (4 + classes, anchors)
        out = out.T if out.shape[0] < out.shape[1] else out
        scores_all = out[:, 4:]
        classes = scores_all.argmax(1)
        scores = scores_all[np.arange(len(classes)), classes]
        keep = scores >= self.conf
        cx, cy, bw, bh = out[keep, 0], out[keep, 1], out[keep, 2], out[keep, 3]
        boxes = np.stack([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], 1) / scale
        return boxes, scores[keep], classes[keep]

    def __call__(self, gray):
        import cv2
        if gray.ndim == 3:
            gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape
        step = int(self.tile * (1 - self.overlap))
        xs = list(range(0, max(1, w - self.tile) + 1, step)) or [0]
        ys = list(range(0, max(1, h - self.tile) + 1, step)) or [0]
        if xs[-1] + self.tile < w:
            xs.append(max(0, w - self.tile))
        if ys[-1] + self.tile < h:
            ys.append(max(0, h - self.tile))
        all_boxes, all_scores, all_classes = [], [], []
        for y in ys:
            for x in xs:
                boxes, scores, classes = self._infer(gray[y:y + self.tile, x:x + self.tile])
                if len(boxes):
                    all_boxes.append(boxes + [x, y, x, y]); all_scores.append(scores); all_classes.append(classes)
        if not all_boxes:
            return []
        boxes, scores, classes = np.concatenate(all_boxes), np.concatenate(all_scores), np.concatenate(all_classes)
        found = []
        for c in np.unique(classes):
            idx = np.where(classes == c)[0]
            xywh = [[float(b[0]), float(b[1]), float(b[2] - b[0]), float(b[3] - b[1])] for b in boxes[idx]]
            for k in np.array(cv2.dnn.NMSBoxes(xywh, scores[idx].tolist(), self.conf, self.iou)).reshape(-1):
                i = idx[int(k)]
                b = boxes[i]
                found.append({'cls': self.names[int(c)], 'score': round(float(scores[i]), 3),
                              'bbox': [float(max(0, b[0])), float(max(0, b[1])), float(min(w, b[2])), float(min(h, b[3]))]})
        return found


def read_names(yaml_path):
    text = Path(yaml_path).read_text(encoding='utf-8')
    return json.loads(text.split('names:', 1)[1].strip())


def main():
    import cv2
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('model', type=Path)
    ap.add_argument('image', type=Path)
    ap.add_argument('--names', type=Path, help='data.yaml with the class names (default: built-in 14 classes)')
    ap.add_argument('--conf', type=float, default=0.35)
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    detector = Detector(args.model, read_names(args.names) if args.names else None, conf=args.conf)
    boxes = detector(cv2.imread(str(args.image), cv2.IMREAD_GRAYSCALE))
    text = json.dumps(boxes, indent=1)
    (args.out.write_text(text, encoding='utf-8') if args.out else print(text))


if __name__ == '__main__':
    main()
