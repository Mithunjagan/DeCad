# DeCad demo

Show how a clean OrCAD schematic image becomes a circuit proposal that a reviewer can check and correct against the source.

## Measured recognition

**Final build `demo-v0.7` (3 Dec).** Replay of S1/S3/S4/S5: **228/245 exact pin checkpoints** (54/63/69/42), parts 26/30/29/22, values 26/29/28/21, false parts 0/1/0/0 (unchanged from `demo-v0.5`). Full-sheet wiring F1 against hand-transcribed netlists:

| Sheet | demo-v0.5 | demo-v0.6 | demo-v0.7 |
|---|---:|---:|---:|
| Sample 1 | .3393 | .4019 | .4374 |
| Sample 3 | .1908 | .2041 | .2783 |
| Sample 4 | .3881 | .4991 | .4955 |
| sun2_50_p007 / sgi_iris_ip2_p004 | .0845 / .0387 | .0845 / .0387 | .0845 / .0387 |
| mit_cadr_p060 / osborne_occ2_p012 / sun3_160_p010 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| **Sum (8 sheets)** | **1.0414** | **1.2283** | **1.3344** |

Unseen development sheets (15, crop-scored): references 64 → 102, values 24 → 50, phantom parts 46 → 45. Export fidelity: 785/785 nets and 1,397/1,397 pins (S1/S3/S4/S5). Held-out (15 unseen Bitsavers sheets, run once cold on the final build): 15/15 completed without crash or hang, mean 73 s / max 115 s; 12 proposals, 3 clear refusals ("no part references with part numbers were readable"). On the 3 transcribed held-out sheets: wiring F1 0, refs 4/32 matched (sun3_160_p019 4/9 via 4-digit designators; CADR and SGI IP6 location designators become U_n placeholders), values 0/32. Gate commands and per-change decisions: PROGRESS.md "Final day".

The `demo-v0.4` merge replay used saved OCR reads. It scored **228/245 exact pin checkpoints**, **102/117 annotated parts**, and **99/102 exact values among matched parts** across S1, S3, S4 and S5. The table below records the earlier fresh run and its wiring breakdown. [Merge replay receipt](evidence/merge-20261130/merge-gate.log)

The 1 December live soak reproduced those three scores with fresh CUDA OCR on all four clear sheets. Recognition through the app returned review proposals in **109–144 s**. Each design opened in Capture, the process was closed, and the native PCB netlist matched the saved review. [Fresh soak receipts](evidence/overnight-codex/REPORT.md#fresh-ocr-soak)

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

The four annotated clear sheets in that fresh run scored **228/245 pin checkpoints**, **101/117 annotated parts**, and **97/101 values among matched parts**. S2 has count-only annotations. The recognizer returned **9/16 TC514100**, **5/8 74F374**, and **2/4 74F244** by value count. Restricted wiring compares co-net pin pairs on annotated checkpoints, using twice the correct pairs divided by predicted plus truth pairs. The CAD-library check on S3 retained 59/69 scored pins. The later low-resolution PDF experiment returned **22/72** scored pins on the 200 dpi S4 scan and introduced **5–7 false parts** across two runs. [Fresh recognition receipt](evidence/fresh-20261130-step1/baseline-table.md) · [Restricted wiring scorer](tools/eval/wiring_metric.py) · [Replay commands](PROGRESS.md#takeover-step-1--replay-stress-and-release-gate-2026-11-30) · [Low-resolution experiment](PROGRESS.md#low-resolution-scans--learned-super-resolution-for-scanned-pdfs-2026-11-30)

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

1. Use the [native setup guide](docs/SETUP.md) to configure KiCad, the CUDA OCR Python, and OrCAD Capture if showing native export. Keep `VISION_FALLBACK_API_KEY=` blank in `backend/.env` for the demo. Set `S2SDN_COMPONENT_CATALOG=<repo>/backend/.state/recognition-catalog-aliases.sqlite` in `backend/.env`. This catalog adds Capture package aliases such as 74F161, 74F163 and 74BCT2244, and removes false "no exact catalog package" warnings on S3. [Alias catalog](PROGRESS.md#featcapture-aliases--capture-package-aliases-2026-12-01-overnight)
2. From the repository root, run the setup check and launcher. Restart the local servers if switching from an earlier build. Open the local workspace and create a demo project. [Workbench](http://localhost:3100)
3. Check Task Manager for other recognition, OCR, uvicorn and Capture jobs before you start your demo services or the native preflight. Run **Demo preflight** once the demo servers are up and the other jobs have finished. It checks both services, NVIDIA visibility, more than 3 GB free RAM, the OrCAD licence by opening and closing a test DSN through Capture's licensed reader, KiCad CLI, and idle OCR. A failed check produces exit code `1`. Keep a reviewed S4 proposal in a separate demo project for the walkthrough.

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

The later speed branch recorded one real S4 upload at **117.7 s** before its merge into `demo-v0.4`. The four runs above predate that change. [Speed receipt](evidence/fix-digital-20261130/upload-s4.log)

## Known weak inputs

Low-resolution whole sheets, phone photos, blurred scans, and 200 dpi scans can lose pin labels or be refused. Clean analog and mixed-symbol drawings can also be incomplete when references and part numbers are unclear. A proposal can look plausible with missing parts or wiring. Use the source comparison and review notes before approving export.

On the S1/S4 judge-input run, both phone-style images returned a GPU-memory refusal with a straight-on-scan suggestion. Both sideways images returned partial proposals with zero exact pin checkpoints. Close a sideways review and use **Rotate 90° and re-run** on the uploaded sheet. The upright retries recovered 54/56 S1 and 69/72 S4 checkpoints. [Judge-input results](evidence/overnight-codex/REPORT.md#judge-input-robustness)

## Live judging with an unseen sheet

1. Attach the judge’s sheet. Show the live recognition stage and describe the returned parts and nets as a draft. If the drawing is sideways, use **Rotate 90° and re-run** on the attachment. If the reader cannot match references to part numbers, check the sheet’s notation. Try one circuit crop or use a supplied netlist.
2. Open **Fix on sheet**. The queue starts with unusual passive pins, overfull packages, overlapping parts, labels read once, and single-pin nets. Press **N** to focus the next flag. Check the printed wire, label or junction before pressing **Enter** to accept. Use **Delete** to remove the flagged pin or part when the sheet confirms it is spurious. Use **Ctrl+Z** to undo an edit.
3. Make the source-supported edits in the same review. In **Components**, select parts with matching values and use **Set selected values**. Commit a reference change with **Enter** so its pins follow. On the sheet, press **R**, select the first and last pin on one IC side, then enter the first and last correct numbers. Press **B** and drag around a missed IC. Enter its reference and value, then click each wire end and confirm its pin number and net. Press **V** to open **Nets**. Hover over a net to highlight it on the sheet. Orange pins have low confidence. Select two pins and choose **Connect** or press **C**. Select a pin to disconnect it, or select a pin or segment and press **X** to split. Select a net to rename it, or use **Merge all pins with this label** for a confirmed label on the current page. Press **Esc** to clear the selection and **Ctrl+Shift+Z** to redo an undone edit.
4. Save the review. Choose **OrCAD · exact pins + wires** to show the reconstructed wiring. If routing fails, show the result and choose **OrCAD Capture · net labels** for the exact pin assignments on labeled stubs. Confirm the source review and click **Generate & verify OrCAD .DSN**. Show the checked pin count and any routing or footprint notices. Capture readback verifies the saved review. Source accuracy still depends on checking the sheet.
5. Click **Open in OrCAD Capture**, expand the design and open **SCHEMATIC1 → PAGE1**. Close every Capture window opened for the demo after showing the result. Back in DeCad, **Generate netlist** uses the saved DSN and verifies the native netlist for the original exact-pin export revision.

For a short slot, focus on a few confirmed corrections and describe the scope of the review. If the chosen sheet refuses or time runs out, use **Load saved recognition** with a separately identified rehearsal sheet to show the review and export steps.

### Blind-sheet correction replay

| Saved recognition | Median graph replay before → after | Graph edits before → after | Native Capture DSN readback |
| --- | --- | --- | --- |
| `sun2_50_p007` | 21.26 → 22.15 ms | 391 → 386 | 140/140 nets, 371/371 connected pins |
| `sgi_iris_ip2_p004` | 6.06 → 6.15 ms | 251 → 248 | 136/136 nets, 220/220 connected pins |

The script used the original per-item edit functions from `9738a44` as the baseline and applied the same sheet transcriptions with the sprint tools. Median replay time covers 20 measured runs and excludes reading, clicking, saving and export. Capture reopened the **net labels** DSNs and matched every connected pin and net against the hand transcriptions. An independent sheet audit would be needed to verify the readings of ambiguous scan details. The blind sheets and replay data remain in scratch. [Replay script](tools/eval/replay_review_corrections.mjs)

## Saved recognition fallback

Create or select a separate demo project. On the schematic toolbar, click **Load saved recognition** and choose the saved `recognized.json` and its matching source image or PDF. Use the prepared source if the recognizer created one. Select **Open review**. The sheet opens locally while the app saves the backup to the project. Quick Fix and Compare source remain available while it saves. Review exports wait for the saved backup. Use **Saved review** to reopen it later.

Local rehearsal files for S1, S4 and S2 are in `evidence/fresh-20261130-step1/original/S1`, `S4` and `S2`, with the corresponding images in `samples/orcad`. Those recognition JSON files are generated artifacts. Keep the demo copy and source together on the presentation machine.

### Capture net names

Capture aliases are uppercase. Spaces, brackets and unsupported characters become underscores, names that start with a digit acquire an `N` prefix, and colliding names receive a numeric suffix. `NC` is reserved for Capture's open pins, so an explicit reviewed net named `NC` receives a suffixed alias. Reviewed single-pin nets have a labeled stub so the PCB netlister preserves each one individually. In wired exports, an explicit alias of the form `N` followed by digits receives the `DECAD_` prefix. This keeps it distinct from names Capture assigns to unnamed multi-pin wires. `net-aliases.json` lists the candidate aliases and `netlist.json` records the verified DSN names. Compare net memberships by the entire set of exact `reference.pin` pairs. [Export audit and validation scope](evidence/overnight-codex/REPORT.md)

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

The archived S4 output placed six reviewed single-pin nets in Capture's open-pin `NC` bucket. The licensed rerun preserved those six nets and matched all 168 reviewed nets and 293 pin assignments. Across S1, S3, S4 and S5, fresh Capture DSN readback and native PCB output matched 802/802 reviewed nets and 1,367/1,367 pin assignments. [Overnight audit](evidence/overnight-codex/REPORT.md#export-audit-before-and-after)

Command from the repository root `node evidence/capture-snapshot-rehearsal-20261130/verify-live.cjs`. [Stage receipts](evidence/capture-snapshot-rehearsal-20261130/stages.json)

## Symbol detector (stage 2)

Pending tonight's results.
