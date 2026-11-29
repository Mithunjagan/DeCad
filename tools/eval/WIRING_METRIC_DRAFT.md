# Wiring metric — DRAFT for review (branch `proposal/wiring-metric`, not merged)

`tools/eval/wiring_metric.py` scores nets as pin partitions: pin-pair precision/recall/F1,
exact nets, and multi-pin exact nets. It reports raw scores and swap-tolerant scores separately; the
swap-tolerant scores allow R/C/L terminal swaps via the existing `backend/app/terminal_equivalence.py`.
Nothing judges anything with it yet. Tests: `tools/eval/test_wiring_metric.py` (5 cases).

## What it can measure today (restricted mode)

The ground-truth files hold only selected checkpoints (`pins: {"U73.7": "DD16", ...}`), so the
metric cuts truth and prediction down to those pins. Applied to the 29 Nov baseline
(`evidence/baseline-20261129/original/*/recognized.json`), for information only:

| Sample | Checkpoints | Truth pin pairs | Found pairs | Correct | Wrong | Pair F1 | Multi-pin nets exact |
|---|---|---|---|---|---|---|---|
| S1 | 56 (56 distinct labels) | 0 | 2 | 0 | 2 | undefined | 0/0 |
| S3 | 69 (28 labels) | 56 | 46 | 41 | 5 | 0.804 | 14/26 |
| S4 | 72 (39 labels) | 43 | 36 | 25 | 11 | 0.633 | 11/23 |
| S5 | 48 (32 labels) | 16 | 14 | 13 | 1 | 0.867 | 13/16 |

Limits, stated plainly:
- S1's checkpoints each carry a different net label, so it has no truth pairs at all. Wiring on S1 is unmeasurable today.
- Restricted mode only checks connections among checkpoint pins. A pin wired to a wrong non-checkpoint pin is invisible to it.
- No sample can get a "fully exact graph" verdict in restricted mode (reported as `null`).
- The swap-tolerant score rarely differs from raw here, because checkpoints seldom include both terminals of an R/C/L.

## Ground truth needed for full-graph scoring (not invented here)

For each of Samples 1, 3, 4 and 5, a `nets` block in `tools/eval/ground_truth/S<n>.json`:

```json
"nets": {"DD16": ["U73.7", "U9.3"], "GND": ["U73.8", "R1.2", "J1.1"], "N_unlabelled_1": ["U12.4", "U13.9"]}
```

1. **Every net on the sheet**, including unlabelled wire-only nets (give them any stable name), power and ground nets, and nets that reach connectors (J/P).
2. **Every pin of every part on that net**, as `REF.PIN` with the printed physical pin number. That means both terminals of each resistor and switch, and each connector pin.
3. **Hidden or implicit pins** (IC power pins not drawn, like VCC/GND on 74-series) need a decision: either list them under their power net or list them in a separate `"hidden_pins"` block. The metric needs that convention fixed before scoring.
4. **Sheet cross-references** (off-page connectors, same-named labels) should be merged into one net when they are electrically one net.
5. **S3 and S5 are `partial`.** Either transcribe the rest of each sheet, or state which region the netlist covers so the rest is excluded.
6. **S2 has no ground-truth parts.** It needs components first, then nets.

Rough size from the catalog estimate: about 290–410 pins on S1, and at least 210–290 on each of the others.
Transcription of this size is error-prone. The safest source is the original OrCAD designs, if they
still exist, exported as a netlist (`.NET`/`.XML`), rather than hand transcription from the JPEGs.
