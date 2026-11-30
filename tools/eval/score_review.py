"""Score a saved review circuit (or any recognized.json) against a ground-truth sample.

Same rules as run_eval.score: parts found, exact values, exact pin labels.

  backend/.venv/Scripts/python.exe tools/eval/score_review.py tools/eval/ground_truth/S4.json <reviewed.json>
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_eval import norm_ref, score  # noqa: E402

gt = json.loads(Path(sys.argv[1]).read_text())
circuit = json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
circuit = circuit.get('circuit', circuit)
parts = {norm_ref(c['ref']): c['value'] for c in circuit['components']}
pins = {f"{norm_ref(p['ref'])}.{p['pin']}": n['name'].upper() for n in circuit['nets'] for p in n['nodes']}
result = score(gt, set(parts), pins, parts)
print(json.dumps({k: result[k] for k in ('parts_gt', 'parts_found', 'parts_spurious', 'values_ok', 'pins_gt', 'pins_exact')}))
for key in ('missed_parts', 'wrong_values', 'wrong_pins'):
    if result[key]:
        print(key, result[key])
