# DeCad overnight demo report

Branch `repair/main-plan`, started at `demo-v0.4` (`90b99fb`) on 30 November 2026 at 23:17 IST.

| Item | Status | Bugs found and fixes | Times and verification |
| --- | --- | --- | --- |
| 1. Saved recognition | Partial | Added JSON + matching sheet import. The sheet opens locally, while project backup and source validation run in the background. Autosave and explicit save use the resulting revision. Fixed a Windows SQLite session-file lock found during teardown. | Edge used the real review endpoints in-process. S1 0.56 s, S4 0.65 s and S2 0.47 s from **Open review** to the dialog. Images decoded by 0.71 s across all three runs. IC hover, Quick Fix and reopen passed 3/3. Capture open and netlist button checks used fixtures. |
| 2. Export fidelity audit | Partial | The exact exporter could normalize the review again. It now preserves the reviewed pin IDs and groups. Bare singletons could disappear from the DSN readback or enter Capture's `NC` bucket. Each reviewed singleton now gets a labeled stub. Native generation withholds mismatched PCB artifacts. | Old receipts exposed 14 missing assignments across 4 DSNs. The in-memory route check produced 516/516 labeled singleton stubs, 0 loose ends, in 0.55–9.75 s per archived layout. Fresh Capture retest pending. |
| 3. Fresh live soak | Blocked | The machine had a pre-existing Capture process and intermittent OCR work. The guarded runner prepares an isolated workspace only once the machine is idle. | 0/4 new full-flow runs at this report's checkpoint. Historical S4 live upload after speed changes took 117.7 s. Historical native open and netlist timings are in the demo. [Demo timings](../../DEMO.md#working-flow-timings) |
| 4. Judge-input robustness | Partial | Generated the six specified copies for each of S1 and S4. The robustness runner retains any returned proposal at the review step. | 12/12 S1/S4 copies passed file-header and format checks. The two source hashes match `demo-v0.4`. Fresh recognition stayed at 0/12. [Variant receipts](variant-headers.json) |
| 5. Netlist viewer | Done for the viewer and downloads | Search by net, reference or `ref.pin`, show net and pin counts, show native warnings, download exact `pstxnet.dat` bytes and connectivity as KiCad XML. The design archive includes netlists for the current DSN revision. | Edge passed the viewer and both fixture-backed downloads on 3/3 flows. KiCad XML reproduced 121/121 connected nets and 145/145 pins from the old S2 native file, and 162/162 and 287/287 from the old S4 native file. These are XML fidelity checks against native files. |
| 6. Demo docs | Done | Updated the walkthrough and added a one-page judge cheat sheet. Licensed preflight checks running Capture and OCR jobs before probing. | [Demo](../../DEMO.md) · [Judge cheat sheet](../../JUDGE_CHEATSHEET.md) |

## Export audit before and after

Each net is one group of exact `ref.pin` assignments. The pin count is the total number of assignments in groups with identical memberships. This comparison permits the aliases and automatic wire names documented in the demo. The open pins in Capture's `NC` bucket are handled individually.

| Sheet | Before, saved native DSN readback | Before, Capture `pstxnet.dat` | After, in-memory route | After, fresh Capture |
| --- | --- | --- | --- | --- |
| S1 | 183/183 nets, 290/290 pins | — | 129/129 singleton stubs, 54 multi-pin nets | Pending |
| S3 | 291/295 nets, 516/520 pins | — | 187/187 singleton stubs, 108 multi-pin nets | Pending |
| S4 | 162/168 nets, 287/293 pins | 162/168 nets, 287/293 pins | 110/110 singleton stubs, 58 multi-pin nets | Pending |
| S5 | 152/156 nets, 260/264 pins | — | 90/90 singleton stubs, 66 multi-pin nets | Pending |

The archived S4 PCB file placed `R11.1`, `R11.2`, `R13.1`, `R13.2`, `R20.1` and `R20.2` in `NC`. The review assigned each pin to its own net. The new check rejects that result. The archived S2 backup produced 121/121 exact matches and 145/145 pin assignments. [Pin-level audit](audit-before.json) · [Routing check](routing-check.json)

## Verification and reproduction

- Backend targeted gate, 33 passed and 1 native test deselected. Run from `backend` with KiCad CLI on `PATH`.

  ```powershell
  .venv/Scripts/python.exe -m pytest tests/test_review_store.py tests/test_orcad_pcb_netlist.py tests/test_observed_export.py tests/test_orcad_route.py tests/test_orcad_wire_gaps.py -k 'not actual_dsn' -q -p no:cacheprovider
  ```

- Frontend, 35/35 unit tests, production build, and browser receipts. Run `npm test` and `npm run build` from `frontend`, then `node evidence/overnight-codex/verify-saved-browser.cjs` from the root. This harness intercepts requests to the built site and runs the real review API through FastAPI TestClient. Capture responses are fixtures. [Browser timings and checks](saved-browser.json)
- To re-audit the retained native files and plan the new singleton stubs, run `backend/.venv/Scripts/python.exe evidence/overnight-codex/audit-receipts.py --plan-routing` from the root. The pre-existing local artifact paths are recorded in `audit-before.json`.
- After the machine is idle, run `backend/.venv/Scripts/python.exe evidence/overnight-codex/native-rehearsal.py saved --until 2026-12-01T07:00:00+05:30`. The same runner accepts `audit`, `soak`, and `robust`. Before `robust`, run `backend/.venv/Scripts/python.exe evidence/overnight-codex/make-variants.py` to prepare the copies under this evidence folder.

## Shared machine

`Capture.exe` PID 74832 was present at the initial 23:17 check and pointed to a prior S4 netlist QA project. The automated guard saw it active in all 130 polls from 23:40:05 to 00:46:44 IST. Separate recognition jobs and native Tcl readers appeared during retries. The 00:47 cutoff expired with zero new licensed Capture or OCR rehearsal jobs started. The licensed retest remains open. [Process checks](busy-checks.jsonl)

Finished the available checks at 00:55 IST. The browser, in-process API helper, variant preparation, and guard processes exited. The worktree is on `repair/main-plan`; `demo-v0.4` resolves to `90b99fb`.
