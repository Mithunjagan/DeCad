# DeCad overnight demo report

Branch `repair/main-plan`, started at `demo-v0.4` (`90b99fb`) on 30 November 2026 at 23:17 IST.

| Item | Status | Bugs found and fixes | Times and verification |
| --- | --- | --- | --- |
| 1. Saved recognition | Partial | Added JSON + matching sheet import. The sheet opens locally, while project backup and source validation run in the background. Autosave and explicit save use the resulting revision. Fixed a Windows SQLite session-file lock found during teardown. | Edge used the real review endpoints in-process. S1 0.56 s, S4 0.65 s and S2 0.47 s from **Open review** to the dialog. Images decoded by 0.71 s across all three runs. IC hover, Quick Fix and reopen passed 3/3. Capture open and netlist button checks used fixtures. |
| 2. Export fidelity audit | Done | The exact exporter preserves reviewed pin IDs and groups. Each reviewed singleton has a labeled stub. Native generation withholds mismatched PCB artifacts. | The licensed rerun matched **802/802 nets and 1,367/1,367 pin assignments** across S1, S3, S4 and S5. DSN export and readback took 20.04–90.27 s per sheet. PCB netlist and comparison took 0.71–1.45 s. [Stage receipts](audit-stages.json) |
| 3. Fresh live soak | Done | All four real app flows completed. The runner closed its own Capture process before netlisting. S1 and S4 required a force-close of the verified session after the normal close timed out. | 4/4 fresh CUDA OCR, 4/4 DSN readbacks, 4/4 native opens and verified closes, and 4/4 PCB comparisons. The PCB files matched 803/803 nets and 1,369/1,369 pin assignments. [Stage receipts](soak-stages.json) |
| 4. Judge-input robustness | Done | Portrait reviews point to the app's rotation action before export. The two phone-style inputs received actionable GPU-memory refusals. | 12/12 fresh requests completed, 10 returned reviews, 2 refused, 0 crashed or timed out, and 0 applied or exported a variant. Both sideways sheets recovered their clean-sheet checkpoint scores after one clockwise retry. [Variant receipts](variant-headers.json) · [Recognition receipts](robust-stages.json) |
| 5. Netlist viewer | Done for the viewer and downloads | Search by net, reference or `ref.pin`, show net and pin counts, show native warnings, download exact `pstxnet.dat` bytes and connectivity as KiCad XML. The design archive includes netlists for the current DSN revision. | Edge passed the viewer and both fixture-backed downloads on 3/3 flows. KiCad XML reproduced 121/121 connected nets and 145/145 pins from the old S2 native file, and 162/162 and 287/287 from the old S4 native file. These are XML fidelity checks against native files. |
| 6. Demo docs | Done | Updated the walkthrough and added a one-page judge cheat sheet. Licensed preflight checks running Capture and OCR jobs before probing. | [Demo](../../DEMO.md) · [Judge cheat sheet](../../JUDGE_CHEATSHEET.md) |

## Export audit before and after

Each net is one group of exact `ref.pin` assignments. The pin count is the total number of assignments in groups with identical memberships. This comparison permits the aliases and automatic wire names documented in the demo. The open pins in Capture's `NC` bucket are handled individually.

| Sheet | Before, saved native DSN readback | Before, Capture `pstxnet.dat` | After, in-memory route | After, fresh Capture |
| --- | --- | --- | --- | --- |
| S1 | 183/183 nets, 290/290 pins | — | 129/129 singleton stubs, 54 multi-pin nets | 183/183 nets, 290/290 pins |
| S3 | 291/295 nets, 516/520 pins | — | 187/187 singleton stubs, 108 multi-pin nets | 295/295 nets, 520/520 pins |
| S4 | 162/168 nets, 287/293 pins | 162/168 nets, 287/293 pins | 110/110 singleton stubs, 58 multi-pin nets | 168/168 nets, 293/293 pins |
| S5 | 152/156 nets, 260/264 pins | — | 90/90 singleton stubs, 66 multi-pin nets | 156/156 nets, 264/264 pins |

The archived S4 PCB file placed `R11.1`, `R11.2`, `R13.1`, `R13.2`, `R20.1` and `R20.2` in `NC`. The licensed rerun preserved all six as separate nets. Each of the four fresh DSN readbacks and PCB files had zero missing, extra, or regrouped pins. The PCB names also matched the fresh DSN readback. Capture issued 34 `ORCAP-36006` package-name truncation notices. S3 used provisional footprints on U28 and U86, and S5 on U54. These package properties still need review. The archived S2 backup matched 121/121 nets and 145/145 pin assignments. [Pin-level audit](audit-before.json) · [Routing check](routing-check.json) · [Licensed stage receipts](audit-stages.json)

## Fresh OCR soak

One fresh run per clear sheet used the application's real endpoints through an in-process API client and opened the saved design in the licensed desktop application. Times are seconds per stage and exclude shared-machine waits. The test saved the recognition as a review draft and verified the exported electrical memberships against that draft.

| Sheet | Upload | OCR → review proposal | Save review | DSN + readback | Open Capture | Close Capture | PCB + compare | Matched PCB nets / pins |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| S1 | 0.03 | 114.35 | 1.29 | 75.09 | 23.19 | 16.23 | 0.60 | 184/184 · 292/292 |
| S3 | 0.03 | 144.07 | 2.57 | 35.62 | 14.12 | 10.79 | 0.76 | 295/295 · 520/520 |
| S4 | 0.02 | 109.13 | 2.35 | 25.11 | 10.55 | 15.46 | 0.78 | 168/168 · 293/293 |
| S5 | 0.03 | 121.36 | 3.54 | 34.34 | 11.56 | 9.60 | 0.72 | 156/156 · 264/264 |

The four fresh proposals scored **228/245 exact pin checkpoints**, **102/117 annotated parts**, and **99/102 exact values among matched parts**, using `tools/eval/score_review.py` on each raw proposal. Capture emitted 34 package-name truncation notices. The stage receipts contain all 224 returned recognition notices, plus footprint, placement, and native netlist diagnostics. Typical recognition notices flag incomplete package matches, duplicate or inferred pin reads, unavailable ROI helpers, and small-text upscaling on S5. [Soak receipts](soak-stages.json)

In a separate fresh S3 rehearsal, the visible source label established U83 as `74BCT2244`. The review correction from `74BCI2244` took 0.97 s through the review API. The corrected value appeared in the licensed DSN readback and in KiCad XML derived from the native PCB files. The run preserved 295/295 nets and 520/520 assigned pins. The Capture process opened and closed before netlisting. [Source crop](S3-U83-review.jpg) · [Review correction receipts](soak-review-fix-stages.json)

## Judge-input robustness

Each cell gives annotated parts found, exact pin checkpoints and fresh recognition time. The crop rows are scored against the full original sheet to show how much information the crop retained. Refusals use the actual app response. [Scores](robust-scores.json) · [All timings and notices](robust-stages.json)

| Variant | S1 | S4 |
| --- | --- | --- |
| Left-half crop | 17/28 parts, 18/56 pins, 77.60 s | 19/30 parts, 47/72 pins, 71.73 s |
| 300 dpi image PDF | 25/28 parts, 47/56 pins, 101.61 s | 24/30 parts, 54/72 pins, 104.12 s |
| JPEG quality 40 | 25/28 parts, 54/56 pins, 97.14 s | 25/30 parts, 69/72 pins, 92.68 s |
| Phone-style photo | HTTP 422, 24.15 s | HTTP 422, 39.60 s |
| Sideways 90° | 11/28 parts, 0/56 pins, 71.85 s | 21/30 parts, 0/72 pins, 96.14 s |
| 2° skew | 24/28 parts, 52/56 pins, 88.27 s | 27/30 parts, 59/72 pins, 99.30 s |

The sideways proposals had no exact scored pin checkpoints. On the existing **Rotate 90° and re-run** path, the API wrote a clockwise copy and fresh OCR recovered **54/56** S1 checkpoints in 95.40 s and **69/72** S4 checkpoints in 93.63 s. Both used CUDA. Edge verified the portrait review notice and the existing rotation action using the recorded S1 proposal. On the two phone-style inputs, the app reported GPU memory pressure and suggested a straight-on scan or closing other GPU programs. [Rotation receipts](rotate-retry-stages.json) · [Browser check](portrait-browser.json)

## Verification and reproduction

- Backend targeted gate, 33 passed and 1 native test deselected. Run from `backend` with KiCad CLI on `PATH`.

  ```powershell
  .venv/Scripts/python.exe -m pytest tests/test_review_store.py tests/test_orcad_pcb_netlist.py tests/test_observed_export.py tests/test_orcad_route.py tests/test_orcad_wire_gaps.py -k 'not actual_dsn' -q -p no:cacheprovider
  ```

- Frontend, 35/35 unit tests, production build, and browser receipts. Run `npm test` and `npm run build` from `frontend`, then `node evidence/overnight-codex/verify-saved-browser.cjs` from the root. This harness intercepts requests to the built site and runs the real review API through FastAPI TestClient. Capture responses are fixtures. [Browser timings and checks](saved-browser.json)
- The final Edge regression passed the saved-review flow again on S1, S4 and S2, with all three dialogs opening within 0.63 s. The portrait check uses `verify-saved-browser.cjs --portrait-fixture <S1-rotate-90.review.json>` with the raw proposal saved by the robustness runner. [Final saved-review receipts](saved-browser-resumed.json)
- The native commands run from the repository root with `backend/.venv/Scripts/python.exe evidence/overnight-codex/native-rehearsal.py audit|soak|robust --until <IST deadline>`. The additional correction uses `soak --case S3 --value-fix U83=74BCT2244`. The two upright retries use `robust --case S1/rotate-90.jpg --case S4/rotate-90.jpg --rotate-retry`. Each mode runs its cases serially.
- To re-audit the retained native files and plan the new singleton stubs, run `backend/.venv/Scripts/python.exe evidence/overnight-codex/audit-receipts.py --plan-routing` from the root. The pre-existing local artifact paths are recorded in `audit-before.json`.
- Before `robust`, run `backend/.venv/Scripts/python.exe evidence/overnight-codex/make-variants.py` to prepare the generated copies under this evidence folder.

## Shared machine

`Capture.exe` PID 74832 was present at the initial 23:17 check and pointed to a prior S4 netlist QA project. The automated guard saw it active in all 130 polls from 23:40:05 to 00:46:44 IST. Separate recognition jobs and native Tcl readers appeared during retries. The first session reached its 00:47 cutoff with zero new licensed Capture or OCR rehearsal jobs started. [Process checks](busy-checks.jsonl)

The first session finished at 00:55 IST. At 03:48 the host still showed PID 74832 with the same start time and prior S4 QA command, no parent, and no main window. The archived DSN hash matched its known netlist revision. I ended that verified orphan and resumed after a fresh process check. The licensed audit finished by 04:02 IST. `demo-v0.4` resolves to `90b99fb`.

All five Capture sessions launched during the resumed soak and correction were closed and checked before netlisting. Two required an exact-PID force-close after the normal close timed out. The runner and browser sessions exited. The resumed work finished before 07:00 IST.

## demo-v0.5 saved-recognition export failure

| Run | Start (IST) | Relative to 09:06 alias-catalog update |
|---|---|---|
| demo-v0.5 export-fidelity audit | 09:03:00 | Before |
| demo-v0.5 fresh OCR soak | 09:06:31 | After |
| demo-v0.5 saved recognition, native | 09:21:03 | After |
| demo-v0.5 saved recognition, browser | 09:24:41 | After |
| Saved recognition, native with fix | 09:50, after the OCR workers exited | After |

Sample 2 failed at `DSN export and readback` after 14.385 s. The original local `v05-saved.log` records the failed stage on line 17 and `saved Sample 2.jpg.jpeg: HTTP 422` on line 18. Capture readback returned 141 of 145 matching pins and the app returned `Observed DSN export did not preserve the complete graph`.

| Reviewed net | Incorrect native group | Pins reported on the wrong net | Unrelated singleton in the group |
|---|---|---|---|
| `N00047` | `N00855` | `U94.18`, `U94.8` | `U_3.2` |
| `N00790` | `N00835` | `U_10.01`, `U_10.7` | `U_3.1` |

The wired exporter gave explicit singleton labels names that Capture also generated for the two unlabeled wires. The exporter now prefixes explicit `N<digits>` aliases with `DECAD_` and groups exact pin memberships by their native readback names before comparing with the reviewed graph. The regression test exercises both parts of the fix with an automatically named wire and a singleton that would otherwise share its name.

The saved-recognition native rerun passed on all three sheets. Sample 2 readback kept the two anonymous wires on `N00855` and `N00835`, with `U_3.2` and `U_3.1` on `DECAD_N00855` and `DECAD_N00835`. Capture PCB netlisting matched the reviewed memberships and the DSN readback names exactly. The three Capture PIDs were closed and verified gone before netlisting. The runner exited successfully. The targeted offline backend suite passed 33 tests.

| Case | Result | Matched nets | Matched pins | Recorded step time | Local retest log lines |
|---|---|---:|---:|---:|---|
| S1 | PASS | 183/183 | 290/290 | 145.26 s | `saved-native-alias-fix.log` 57–58 |
| S4 | PASS | 168/168 | 293/293 | 49.37 s | `saved-native-alias-fix.log` 63–64 |
| S2 | PASS | 121/121 | 145/145 | 46.01 s | `saved-native-alias-fix.log` 69–70 |
