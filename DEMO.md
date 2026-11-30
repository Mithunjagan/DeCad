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
2. From the repository root, run the setup check and launcher. Restart the local servers if switching from an earlier build. Open the local workspace and create a demo project. [Workbench](http://localhost:3100)
3. Run **Demo preflight** once the servers are up. It checks both services, NVIDIA visibility, more than 3 GB free RAM, the OrCAD licence by opening and closing a test DSN through Capture's licensed reader, KiCad CLI, and idle OCR. A failed check produces exit code `1`. Keep a reviewed S4 proposal in a separate demo project for the walkthrough.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\check_setup.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start-native.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\demo_preflight.ps1
```

## Upload-to-review timing

Two real uploads per sheet, measured from file selection until **Review circuit** appeared. From the repository root, run `pwsh -NoProfile -File evidence/demo-timing-20261130/run.ps1`.

| Sheet | Run 1 | Run 2 |
|---|---:|---:|
| S1 | 232.57 s | 216.70 s |
| S4 | 220.41 s | 313.62 s |

All four exceeded 90 s. Wiring recognition and worker finalization dominated at **161.36–251.81 s per upload**, followed by OCR/token extraction at **25.41–30.34 s per upload**. [Stage timings](evidence/demo-timing-20261130/summary.md)

## Known weak inputs

Low-resolution whole sheets, phone photos, blurred scans, and 200 dpi scans can lose pin labels or be refused. Clean analog and mixed-symbol drawings can also be incomplete when references and part numbers are unclear. A proposal can look plausible with missing parts or wiring. Use the source comparison and review notes before approving export.

## Live judging: image to Capture PCB netlist

1. Attach the judge's digital schematic to the assistant. During recognition, show the current stage, elapsed time, and running part, pin, and net counts. DeCad opens **Review circuit** when the proposal is ready.
2. Use **Compare source → Show ICs** to inspect a part and its observed pins. Correct source-supported errors in **Components** or **Fix on sheet**, then save the review.
3. Select **OrCAD · exact pins + wires**, confirm the review, and click **Generate & verify OrCAD .DSN**. Show the Capture readback result and any routing or footprint warnings.
4. Click **Open in OrCAD Capture**. In the Capture project tree, expand the design and **SCHEMATIC1**, then open **PAGE1** to show the schematic.
5. Keep the design open in Capture. Save any edits you want included, return to the result dialog, and click **Generate netlist**. DeCad runs Capture's native `pstswp.exe` on a private copy of the saved .DSN.
6. Show `pstxnet.dat` in the result dialog. The design ZIP includes all three native PCB netlist files. A Capture netlist can describe the saved design while still reflecting recognition or footprint errors in that design. Use **Saved OrCAD design** to reopen the result dialog from the project toolbar.

With a strict five-minute slot, disclose the live recognition time and agree on the format up front. Keep a saved review ready to demonstrate the review and export steps if the judge chooses to skip the wait. Use the refused `tools/eval/stress/web/web02.jpg` only if there is time after showing the native netlist. [Recorded refusal and message](evidence/stress-20261130-fallback/web02.jpg.json)

### Sample 2 rehearsal

Sample 2 has count-only annotations. This rehearsal checks the live workflow and native outputs. It does not establish recognition or wiring accuracy.

<!-- sample2-timing:start -->
| Step | Result | Time | Evidence |
|---|---|---:|---|
| Upload → Review circuit | passed | 299.42 s | 24 parts and 121 nets returned; no full reference or wiring truth. |
| Review and fix | passed | 3.45 s | Compared source and corrected U76 from UNKNOWN to TC514100. |
| Generate and verify .DSN | passed | 35.99 s | 24 parts, 145 pins verified; exact pins + wires target. |
| Open in OrCAD Capture | passed | 33.62 s | Capture window responsive (OrCAD X Capture); DEMO-S2-Capture-1796041988977.opj |
| Generate native PCB netlist | failed | 1.35 s | HTTP 422: The Capture design changed during netlisting. Save it and generate the netlist again. |

A failed stage does not establish the downstream result.

[Complete step receipts](evidence/demo-s2-capture-20261130/stages.json) · [Run log](evidence/demo-s2-capture-20261130/run.log) · [Error log](evidence/demo-s2-capture-20261130/error.log)
<!-- sample2-timing:end -->

### Working flow timings

For Sample 2, use the original rehearsal times for steps 1–3 and the passing snapshot retest for steps 4–6. The Sample 4 column covers its saved-design retest. Each timing is from one run of the listed step.

| Step | Sample 2 | Sample 4 saved design |
|---|---:|---:|
| Upload → Review circuit | 299.422 s | — |
| Review and fix | 3.451 s | — |
| Generate and verify .DSN | 35.988 s | — |
| Open in Capture | 15.785 s | 20.021 s |
| Generate native netlist | 0.818 s | 1.461 s |
| Show `pstxnet.dat` in app | 0.076 s | 0.077 s |

Both retests generated 3/3 native files. The open timer ends when the native window and DSN lock are visible. The viewer timer starts after the netlist response. Capture identified the two open projects as read-only. Both projects stayed open through the viewer check and both saved DSN hashes matched before and after netlisting.

Command from the repository root `node evidence/capture-snapshot-rehearsal-20261130/verify-live.cjs`. [Stage receipts](evidence/capture-snapshot-rehearsal-20261130/stages.json)

## Symbol detector (stage 2)

Pending tonight's results.
