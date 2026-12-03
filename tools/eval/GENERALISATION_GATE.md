# Schematic recognition generalisation gate

Apply rules across schematic families using conventions visible on the sheet. Examples include shared
net labels, indexed bus bits, off-page connectors, junction dots, and pin-number placement.
Reject any recognition change that lowers a sheet’s score. Record results for each sheet before
keeping a change. Compare equivalent inputs and scoring modes against the current accepted baseline.

- **Replay checkpoints:** S1, S3, S4 and S5 must meet 54, 63, 69 and 42 exact pins respectively.
- **Full-sheet wiring:** Score the five unseen systems below and Sample 4 using raw, literal pin-pair
  precision, recall and F1. Keep the counts of missing and false pairs. A missing result fails the gate.
- **Development set:** Record ref, value and pin crop results on all 15 development sheets.
- **Final held-out run:** Freeze the candidate and the 15 new held-out sheets before running the
  suite once. Keep held-out inputs and outcomes out of development decisions.

## Archived demo-v0.5 replay

| Sheet | Exact pin checkpoints | Minimum |
| --- | ---: | ---: |
| S1 | 54/56 | 54 |
| S3 | 63/69 | 63 |
| S4 | 69/72 | 69 |
| S5 | 42/48 | 42 |

## Full-sheet wiring

The five unseen-system baseline graphs come from the original demo-v0.5 blind run at `9cc29f0`.
Sample 4 uses the same release’s archived final replay graph. The candidate comparison uses Claude’s
saved `base-fresh`, `fix1` and `fix1b` graphs. It covers the five unseen systems. Candidate Sample 4 replay
evidence was unavailable for this comparison.

| Sheet | Parts | Nets | Connected pins | Demo-v0.5 precision | Demo-v0.5 recall | Demo-v0.5 F1 | Dev baseline F1 | `fix1` F1 | `fix1b` F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [`sun2_50_p007`](./ground_truth/blind/sun2_50_p007_full.json) | 37 | 140 | 371 | 16.16% | 5.72% | 8.45% | 8.45% | 8.45% | 8.45% |
| [`sgi_iris_ip2_p004`](./ground_truth/blind/sgi_iris_ip2_p004_full.json) | 23 | 136 | 220 | 3.37% | 4.55% | 3.87% | 3.87% | 3.44% | 3.44% |
| [`mit_cadr_p060`](./ground_truth/blind/mit_cadr_p060_full.json) | 12 | 140 | 168 | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| [`osborne_occ2_p012`](./ground_truth/blind/osborne_occ2_p012_full.json) | 26 | 79 | 197 | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| [`sun3_160_p010`](./ground_truth/blind/sun3_160_p010_full.json) | 11 | 68 | 103 | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| [`S4`](./ground_truth/S4_full.json) | 30 | 117 | 405 | 68.66% | 27.05% | 38.81% | — | — | — |

SGI falls from 3.87% to 3.44% for `fix1`. `fix1b` also scores 3.44% on
SGI. Both candidates fail the per-sheet wiring rule. The zero-F1 cases had no exact same-net pin
pairs under literal reference and pin identities.

The new fixtures record visible connected terminals. They omit open stubs and hidden package
pins. Bus taps are expanded by the printed bit index. Sample 4 agrees with all 72 existing
checkpoints. Its two obscured P2 terminals for ADDA13 and ADDA14 are interpreted as C19 and
A20 from the surrounding connector sequence. Osborne’s unnumbered capacitor and diode
terminals use conventional numbering. The transcriptions retain these interpretation choices.

Use the full fixture as the first argument to the scorer and the saved recognized graph as the second.

```text
python tools/eval/wiring_metric.py tools/eval/ground_truth/blind/<sheet>_full.json <run>/<sheet>/recognized.json
```

## Archived demo-v0.5 development crop scores

These are the original blind run’s manual spot checks. Reference counts are matched visible IC
references. Value and pin denominators are the inspected crop counts.

| Sheet | IC refs | Value crops | Pin crops |
| --- | ---: | ---: | ---: |
| `sun3_60_p010` | 0/20 | 0/4 | 8/15 |
| `sun3_60_p003` | 0/12 | 0/6 | 7/15 |
| `sun3_60_p012` | 0/15 | 0/10 | 7/15 |
| `sun2_50_p002` | 17/18 | 6/10 | 13/15 |
| `sun2_50_p007` | 17/19 | 4/10 | 13/15 |
| `sun3_160_p010` | 2/5 | 2/5 | 7/15 |
| `sgi_iris_ip2_p004` | 13/16 | 0/10 | 12/15 |
| `sgi_ip6_p014` | 0/8 | — | — |
| `mit_cadr_p060` | 0/12 | 10/10 | 14/15 |
| `osborne_occ2_p002` | 0/18 | 5/10 | 6/15 |
| `osborne_occ2_p012` | 0/11 | 3/6 | 12/15 |
| `dec_vt220_p009` | 0/15 | 1/5 | 9/15 |
| `sun3_60_p005` | 1/15 | 0/8 | 7/15 |
| `sun2_50_p013` | 0/80 | 6/10 | 12/15 |
| `dec_vt220_p016` | 0/2 | 5/10 | 2/15 |

`sgi_ip6_p014` refused, so it had no value or pin crops to score. The final held-out suite remains
reserved for the end of the generalisation sprint.
