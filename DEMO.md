# DeCad demo

Show how a clean OrCAD schematic image becomes a circuit proposal that a reviewer can check and correct against the source.

## Measured recognition

| Input | Exact pin checkpoints | Parts found / annotated | Value matches / found | Restricted raw wiring F1 |
|---|---:|---:|---:|---:|
| S1 | 54/56 | 24/28 | 24/24 | Undefined (0 truth pairs) |
| S2 | No checkpoints | No reference-level truth | No reference-level truth | Undefined (0 truth pairs) |
| S3 | 63/69 | 30/34 | 29/30 | 0.8952 (94/105) |
| S4 | 69/72 | 25/30 | 23/25 | 0.9639 (80/83) |
| S5 | 42/48 | 22/25 | 21/22 | 0.8966 (26/29) |
| S4, 300 dpi scan | 44/72 | 25/30 | 23/25 | 0.4839 (30/62) |
| S4, 200 dpi scan | 0/72 | 18/30 | 17/18 | Undefined (0 predicted, 43 truth pairs) |
| S4, blurred 300 dpi scan | 0/72 | 12/30 | 12/12 | 0.0000 (0/44) |

The four annotated clear sheets scored **228/245 pin checkpoints**, **101/117 annotated parts**, and **97/101 values among matched parts**. S2 has count-only annotations. The recognizer returned **9/16 TC514100**, **5/8 74F374**, and **2/4 74F244** by value count. Restricted wiring compares co-net pin pairs on annotated checkpoints, using twice the correct pairs divided by predicted plus truth pairs. These results describe the annotated scope. The CAD-library check on S3 retained 59/69 scored pins. [Fresh recognition receipt](evidence/fresh-20261130-step1/baseline-table.md) · [Restricted wiring scorer](tools/eval/wiring_metric.py) · [Replay commands](PROGRESS.md#takeover-step-1--replay-stress-and-release-gate-2026-11-30)

| Check | Recorded result |
|---|---|
| Stress | **0/23 exportable**, 2/23 partial and useful for review, 21/23 refused. [Stress commands and outcomes](PROGRESS.md#takeover-step-1--replay-stress-and-release-gate-2026-11-30) |
| Fuzz | **0/34 harness-classified crashes**, 22/34 refused and 12/34 returned proposals. [Fuzz command and results](PROGRESS.md#live-judging-items-ad-2026-11-30) |
| S4 Quick Fix | **5.1 s scripted, 92.1 s estimated human time** for 10 scripted fixes using 28 actions and 68 typed characters. The script knew the fixes beforehand. The saved review reached 30/30 annotated parts, 30/30 values, and 72/72 pin checkpoints. [Timing receipt](evidence/quickfix-20261130/S4/timing.json) · [Reproduction command](PROGRESS.md#live-judging-items-ad-2026-11-30) |

Reproduce the recognition table on this machine from the repository root. For restricted F1, score each saved graph against its matching truth JSON. S4 scan variants use S4 truth.

```powershell
backend/.state/claude-20261018/gpu-venv/Scripts/python.exe tools/eval/baseline_run.py --out evidence/demo-recognition
backend/.venv/Scripts/python.exe tools/eval/wiring_metric.py tools/eval/ground_truth/S4.json evidence/demo-recognition/original/S4/recognized.json
```

## Startup

1. Use the [native setup guide](docs/SETUP.md) to configure KiCad, the CUDA OCR Python, and OrCAD Capture if showing native export. Keep `VISION_FALLBACK_API_KEY=` blank in `backend/.env` for the demo.
2. From the repository root, run the setup check and launcher. In the workbench at [localhost:3100](http://localhost:3100/), choose **Open local workspace** and create a demo project.
3. Check the configured CUDA worker and confirm an upload reports CUDA verification. Keep OCR runs serial. Save a reviewed S4 proposal in a separate demo project for the walkthrough.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\check_setup.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start-native.ps1
```

## Upload-to-review timing

Two real app uploads per sheet for S1 and S4. The clock starts at file selection and stops when **Review circuit** is visible. [Timing log](evidence/demo-timing-20261130/run.log) · [Timing and slowest stages](evidence/demo-timing-20261130/summary.md)

## Known weak inputs

Low-resolution whole sheets, phone photos, blurred scans, and 200 dpi scans can lose pin labels or be refused. Clean analog and mixed-symbol drawings can also be incomplete when references and part numbers are unclear. A proposal can look plausible with missing parts or wiring. Use the source comparison and review notes before approving export.

## Five-minute walkthrough

| Time | Action |
|---|---|
| 0:00–1:45 | Attach the clean OrCAD sheet `samples/orcad/Sample 4.jpg.jpeg` and open the **Review circuit** proposal. If live timing exceeds this slot, do the upload during preflight and open the saved proposal onstage. Say which path was used. |
| 1:45–2:45 | Select **Compare source** and make sure **Show ICs** is on. Hover **U31** to show the magnifier, observed pin map and highlighted traces. Click the body or a pin dot to demonstrate navigation. |
| 2:45–4:10 | Open **Fix on sheet**. Compare U31 with the original label, correct `AM291C` to `AM2910`, and save the review. |
| 4:10–5:00 | Attach `tools/eval/stress/web/web02.jpg` after the clean upload has finished. Show the refusal and read the message below. |

> This does not look like a schematic: no readable labels and very little wiring were found. Upload a schematic drawing with readable reference designators.

[Recorded bad-input receipt](evidence/stress-20261130-fallback/web02.jpg.json)

## Symbol detector (stage 2)

Pending tonight's results.
