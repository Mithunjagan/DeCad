"""Fix the evaluated subset BEFORE any recognition result exists (no tuning on outcomes).

Rule: drop pages whose truth duplicates an earlier page; at most 2 pages per project;
seeded hash order within each group; first 20 dev and 10 held-out. Sallen-Key (separate) is kept.
Writes 'selected': true/false into manifest.json.

  backend/.venv/Scripts/python.exe tools/eval/wiring_gt/select_cases.py tools/eval/wiring_gt/cases
"""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

SEED = 'decad-wiring-select-20261130'
QUOTA = {'dev': 20, 'heldout': 10, 'separate': 99}
folder = Path(sys.argv[1])
manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
seen, per_project, taken = set(), Counter(), Counter()
order = sorted(manifest['cases'], key=lambda c: hashlib.sha256((SEED + c['id']).encode()).hexdigest())
for case in order:
    truth = (folder / case['id'] / 'truth.json').read_text(encoding='utf-8')
    signature = hashlib.sha256(json.dumps({k: v for k, v in json.loads(truth).items() if k != 'source'}, sort_keys=True).encode()).hexdigest()
    ok = signature not in seen and per_project[case['project']] < 2 and taken[case['group']] < QUOTA[case['group']]
    case['selected'] = ok
    if ok:
        seen.add(signature); per_project[case['project']] += 1; taken[case['group']] += 1
manifest['selection'] = {'seed': SEED, 'rule': __doc__.split('\n\n')[1].strip(), 'counts': dict(taken)}
(folder / 'manifest.json').write_text(json.dumps(manifest, indent=1), encoding='utf-8')
for case in manifest['cases']:
    if case['selected']:
        print(f"{case['group']:9s} {case['id']:40s} parts {case['parts']:3d} pairs {case['truth_pairs']}")
print(dict(taken))
