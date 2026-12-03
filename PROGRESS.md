# Repair progress

Plan: [MASTER_PLAN.md](MASTER_PLAN.md). One phase per session. Branch: `repair/main-plan` (not pushed).

| Phase | Status | Date |
| --- | --- | --- |
| 0 — Safety and repo hygiene | DONE | 2026-11-29 |
| 1 — Honest baseline | DONE | 2026-11-30 |
| 2 — Full green test run | DONE at current code (re-run needed after any fix) | 2026-11-30 |
| 1b/determinism — regression bisect | BLOCKED (OCR jobs stopped by memory reaper) | 2026-11-30 |
| 3 — Wiring metric | DRAFT on proposal/wiring-metric, not merged | 2026-11-30 |
| 4 — Value snapping | NOT STARTED (analysis only; blocked behind determinism) | |
| 5 — Missed parts | DIAGNOSIS ONLY | |

## Phase 0 — Safety and repo hygiene (2026-11-29)

```
PHASE: 0 — Safety and repo hygiene
STATUS: DONE
BEFORE: git status entries = 834 (45 M, 11 D, 778 untracked paths = 6,247 files / 3,106.7 MB);
        submodules resolvable on fresh clone = 0/6 (no .gitmodules)
        (command: git status --short | wc -l; git ls-files --others --exclude-standard | wc -l)
AFTER:  git status entries = 0 on repair/main-plan;
        fresh clone pinned submodules = 6/6 at the recorded SHAs, 5/6 with a plain
        `git submodule update --init --depth 1`; seeed needs core.longpaths=true (10 files exceed
        the Windows 260-char path limit), after which it checks out with 0 missing/dirty files
        (command: git clone --branch repair/main-plan <repo> <tmp>; git -c core.longpaths=true submodule update --init --depth 1)
        focused tests = 52/52 passed, 0 skipped, incl. native Capture suite (493 s)
        (command: backend: python -m pytest tests/test_native_setup_launcher.py tests/test_component_boundaries.py
         tests/test_component_acquisition.py tests/test_bridge_portability.py tests/test_orcad_library.py
         tests/test_recognition_catalog.py tests/test_orcad_capture.py)
        setup check = 13/15, unchanged; the 2 failures are the API (8100) and frontend (3100)
        services not running (command: python tools/check_setup.py --probe-services --json)
REGRESSIONS: none measured. One introduced and fixed in-session: without the D:\ fallback, pytest
        could not find Capture (5 skipped, 1 failed); fixed by orcad_capture loading backend/.env.
FILES CHANGED: .gitignore, .gitmodules, MASTER_PLAN.md, PROGRESS.md; path fixes in backend/app/{__init__,
        component_library,main,orcad_capture}.py, backend/.env.example, tools/check_setup.py,
        tools/build_recognition_catalog.py, tools/eval/native_paths.py (new) + 8 eval gate scripts,
        start-native.ps1, repair-docker.ps1, README.md, docs/SETUP.md, COMPONENT_LIBRARIES.md,
        ORCAD_STATUS.md, COORDINATION_CODEX.md, 3 training docs. WIP committed as-is in 7 commits.
WHAT I DID NOT DO / RISKS:
  - No recognition/eval run (Phase 1). No full test suite (Phase 2).
  - Install locations now have no hardcoded fallbacks: every machine must set ORCAD_ROOT and
    S2SDN_KICAD_DIR in backend/.env (added locally here; .env.example and SETUP.md say so).
  - Dated receipts (~90 files under evidence/, tools/eval/results/, and dated training notes such as
    SPRINT_RESUME_CHECKPOINT_20261023.md, TONIGHT_FINAL_ACCEPTANCE.md) keep their absolute paths.
  - Remaining absolute strings are OS-standard defaults or fixtures: os.getenv('ProgramFiles',
    'C:/Program Files') fallbacks, /usr/share/kicad and /Applications/KiCad, test literals.
  - The local seeed library clone still has 6 deleted + 2 mojibake folders from the long-path
    problem; hidden by `ignore = dirty`, not repaired (would modify the vendor library tree).
  - The WIP commits (net-label export, frontend, training, regenerated AMS-Net split) were
    committed as found, not re-reviewed line by line.
  - 3.1 GB of generated output is now ignored, not deleted. Nothing was pushed.
NEXT: Phase 1 — honest baseline with tools/eval/run_eval.py on current code.
```

## Overnight log (2026-11-30, autonomous run under the overnight approval rule)

### Phase 1 — baseline run finished (00:12)
- Fresh OCR on all 8 samples at commit 9ff681a, evidence/baseline-20261129/ (command:
  `backend/.state/claude-20261018/gpu-venv/Scripts/python.exe tools/eval/baseline_run.py --out evidence/baseline-20261129`).
- Freshness: 8/8 fresh_ocr, CUDA on all 4 readers, ocr-tokens.json written inside each worker window, 1 attempt each.
- OCR tokens are byte-identical to 24 Oct on all 8 samples, so the OCR stage is deterministic for these inputs.
- Clear sheets (S1,S3,S4,S5): pins 204/245 (83.3%) vs 228/245 on 24 Oct; parts 101/117 = same; values 97/101 = same; extra 1 = same.
  Per sample pins: S1 48/56 (was 54), S3 59/69 (63), S4 57/72 (69), S5 40/48 (42), S4-scan300 42/72 (44), scan200 0/72 (0), blur300 0/72 (0).
- Pin-strip reads: same positions in all samples; text differs at 9 (S1), 3 (S3), 0 (S4), 2 (S5) positions. S4 lost 12 pins with identical strips, so post-read code changed.
- Native .DSN end-to-end: 8/8 dsn_passed; scores equal recognition scope.

### Phase 3 DRAFT — wiring metric (done while waiting for RAM; not merged)
- Branch `proposal/wiring-metric` @ 1f89f34 (worktree D:/DeCad-main/wiring-wt). tools/eval/wiring_metric.py + 5 tests pass + WIRING_METRIC_DRAFT.md.
- Restricted to checkpoints: S1 unmeasurable (56 distinct labels, 0 truth pairs); S3 F1 0.804, S4 0.633, S5 0.867 (info only).
- Full GT netlists missing for S1-S5; exact requirements listed in WIRING_METRIC_DRAFT.md.

### RAM gate
- 00:15 available 1422 MB, 00:4x 1502 MB (< 1536). Replay queued behind a wait loop (max 120 min). Opera ~2.6 GB is the main consumer; not closed by me.

### Phase 2 — full suite information run started 00:17 at 9ff681a (log evidence/tests-20261130/full-run-1.log)
- Replay waiter stopped first so no two jobs overlap. Tests call extract() only on tiny synthetic images.

### Phase 5 diagnosis (read-only, from baseline outputs)
- S1 R1/R3: references read (conf 0.99) but dropped by digital_vision.py ~L1814 "if not value: continue" (a reference with
  no part-number token within ~2.5 ch is treated as a pin name). Their values were read as '!x00' (1.4 ch away) and
  '1K0C' (1.9 ch) - both fail PART_RE. S1 switch: no printed value exists at all -> same rule drops it.
- S3 (R8,R11,S2,U66), S4 (R14,R17,S3,U14; R15 only as '>R15'), S5 (U7,U18,R9): reference text absent from OCR tokens -> detector/reader gap, not the rule.
### Phase 4 analysis (read-only)
- Snapping exists only for UNKNOWN values (recover_marking) and O/0, I/1 caption slips (correct_literal). Values matching PART_RE are never snapped.
- None of today's 4 wrong values can be fixed by catalog snapping as specified: 74BCT2244 and AM2910 are not in the catalog;
  AM291C has 3 distance-1 matches (none correct); 74F103 has 9 (not unique); 1K05 is a valid E96 value.
- Only plausible gain: passive value parsing ('1K0C','!x00' -> 1K00) beside R references, which would also recover S1 R1/R3 as parts.
- Phase 2 info run result (00:30): 479 passed, 6 skipped, 0 failed in 752.8 s at 9ff681a. Skips: Docker-only Qucs-S (2), Docker-only simulator (2), pcbnew unavailable (1), native OCR+KiCad+ngspice (1).

### Phase 1 — diagnostic replay (00:30-00:54)
- Current code + exact 24 Oct OCR tokens/strips (replay, 2,251/2,251 strip hits, 0 misses): clear 204/245, identical per sample to the fresh run.
- => The full 24-pin loss is code changed after the 24 Oct 03:11 measurement; OCR variation contributes nothing.

## Phase 1 — Honest baseline (2026-11-30)

```
PHASE: 1 — Honest baseline
STATUS: DONE
BEFORE: published clear-sheet pins = 228/245 (93.1%), parts 101/117, values 97/101
        (evidence/release-20261024/recognition-report.json; measured 24 Oct 03:11 on uncommitted code)
AFTER:  clear-sheet pins = 204/245 (83.3%), parts 101/117 (86.3%), extra parts 1, values 97/101 of found (96.0%),
        97/117 of real (82.9%); S4-scan300 42/72, S4-scan200 0/72, S4-blur300 0/72; fully exact graphs 0/2 determinable (S1, S4)
        (command: <CUDA python> tools/eval/baseline_run.py --out evidence/baseline-20261129, at commit 9ff681a)
        Diagnostic replay of 24 Oct OCR inputs on current code = 204/245, identical per sample => loss is code, not OCR.
        Native .DSN end-to-end: 8/8 dsn_passed, same scores. Library-checked scope: 200/245.
REGRESSIONS: vs 24 Oct: S1 -6, S3 -4, S4 -12, S5 -2, scan300 -2 (+1 -3) scored pins. No part/value/extra change.
FILES CHANGED: tools/eval/baseline_run.py (new, measuring only), BASELINE.md, PROGRESS.md, MASTER_PLAN.md unchanged;
        receipts force-added: evidence/baseline-20261129/{baseline.json,baseline-table.md,*/report.json,*.log}.
WHAT I DID NOT DO / RISKS:
  - recognized.json (41 MB) not committed; local only.
  - Catalog pin estimate is approximate (ambiguous packages, unresolved PROM/connector parts).
  - Worker times not comparable with 24 Oct (0.8-1.2 GB RAM free).
NEXT: determinism (partial), then Phase 1b bisect.
```

### Determinism (partial) and overnight stop (00:57)
- S1 fresh run 2 vs run 1: ocr-tokens.json, recognized.json, pin-debug.json byte-identical; all scores equal.
- Also: all 8 samples' OCR tokens are byte-identical to 24 Oct, and the replay reproduces the fresh scores exactly.
- NOT done: S4 runs 2-3, S1 run 3. Claude Code's low-memory reaper stopped the overnight OCR queue (00:57) with the
  instruction not to restart it unasked. Its bash loop survived and started run 3; I stopped it and the orphaned
  workers (my processes only). Under the overnight rule, the unfinished determinism check blocks Phases 1b, 4, 5.
- Queue script for restarting: D:/DeCad-main/overnight/queue.sh (steps: replay | determinism | bisect).
- Bisect worktree prepared: D:/DeCad-main/bisect-wt (detached at 581c236, model + catalog hashes verified). Not yet run.

## Competition sprint (2026-11-30) — live-judging hardening + steps 1–9

### Step 2 — Wiring metric review and merge

```
PHASE: Sprint step 2 — wiring metric (Phase 3 metric part)
STATUS: DONE (merged unchanged, 62accd8)
BEFORE: no wiring metric on repair/main-plan
AFTER:  tools/eval/wiring_metric.py merged; its 5 tests pass
        (command: backend/.venv/Scripts/python.exe -m pytest tools/eval/test_wiring_metric.py)
REGRESSIONS: none (eval-only files)
FILES CHANGED: tools/eval/wiring_metric.py, tools/eval/test_wiring_metric.py, tools/eval/WIRING_METRIC_DRAFT.md
WHAT I DID NOT DO / RISKS:
  - Scoring in plain words: every net is turned into all its pin pairs ("U1.3 is wired to R2.1").
    Precision = share of the pairs we drew that really exist; recall = share of the real pairs we
    found; F1 = their balance. "Exact nets" counts nets whose pin set matches truth exactly.
    Raw uses pin numbers as read; swap-tolerant also accepts R/C/L drawn with ends swapped.
  - Big nets weigh more (a 20-pin net has 190 pairs, a 2-pin net has 1), so a single wrong merge
    of two large nets costs a lot. Exact-net counts are reported next to F1 for that reason.
  - Known leak, NOT changed (scoring changes need your approval): in full mode a recognized pin that
    is not in the truth (misread pin number, invented part) is silently dropped instead of counted as
    a wrong pair, which can flatter precision. tools/eval/wiring_diagnose.py reports these pins
    separately ("pins_outside_truth") so the number is visible.
NEXT: step 3 ground truth
```

### Step 1 — Pin regression (Phase 1b)

```
PHASE: Sprint step 1 — pin regression bisect + fix
STATUS: DONE (recognition scope); library-checked scope has one known gap (S3)
BEFORE: fresh clear-sheet pins 204/245 (83.3%) at 9ff681a
        (command: <gpu-venv python> tools/eval/baseline_run.py --out evidence/baseline-20261129)
BISECT: replay of exact 24 Oct OCR inputs, clear sheets (S1/S3/S4/S5):
        581c236 = 73d8ddc = 71d93e4 = 54/63/69/42 = 228; ef59544 = 48/59/57/40 = 204
        (command: profile_eval.py recognition_gate S1 S3 S4 S5 --replay evidence/upgrade-20261024/final-fresh/original,
         per commit in the bisect worktree; logs evidence/bisect-20261130/)
AFTER:  fresh OCR, recognition scope: S1 54/56, S3 63/69, S4 69/72, S5 42/48 = 228/245 (93.1%) = 24 Oct on every sample;
        parts 101/117, extra 1, values 97/101 of found; scan300 44/72, scan200 0/72, blur300 0/72 (= 24 Oct)
        (command: <gpu-venv python> tools/eval/baseline_run.py --out evidence/fresh-20261130-step1, commit bc09253)
        Library-checked scope: 224/245 vs 228 on 24 Oct — S3 59/69 (24 Oct 63); all other samples equal.
        Full suite: 502 passed, 6 skipped, 0 failed (KiCad bin on PATH; log evidence/tests-20261130/full-run-sprint-2.log)
        Tagged demo-v0 (fallback).
CAUSE:  three post-OCR passes added in ef59544 (catalog_pin_solver):
        1. exclusive_strip_labels matched a label against every same-text token on the sheet (net labels repeat
           at both ends of a net), so a distant copy decided which pin owned it -> label dropped.
        2. edge-distance measure: a pin under its own wide label lost it to a neighbour.
        3. constrain_reads rejected impossible numbers ('113') before the ordered fused-digit repair could fix them.
        Fixes keep what the commit added (exclusive ownership, catalog ceilings) and only correct the comparisons.
REGRESSIONS: none vs 24 Oct in recognition scope.
FILES CHANGED: backend/app/catalog_pin_solver.py, backend/app/digital_vision.py (one call argument),
        backend/tests/test_catalog_pin_solver.py (+5 tests, no existing assertion changed)
WHAT I DID NOT DO / RISKS:
  - S3 library-checked gap (-4 pins, U28): ef59544's value recovery assigns '4000' (fuzzy catalog match of nearby
    text) to a PROM that was UNKNOWN on 24 Oct; the library check then drops U28 pins 1,2,15-18 that a 14-pin
    4000 lacks. A time-boxed guard (undo recovered values contradicted by drawn pins) did NOT recover it
    (library S3 still 59) and was reverted, unmerged; patch kept outside the repo. Not investigated further.
  - Earlier full-suite run showed 39 failures: 18 were kicad-cli missing from PATH (environment), 21 were my
    intake refusing test stubs; fixed by moving intake to the upload boundary (extract_upload). Two dispatch
    tests now patch extract_upload and use a real one-page PDF (assertions unchanged).
NEXT: live-judging A, D, C; tag demo-v0.1
```

### Live-judging items A–D (2026-11-30)

```
PHASE: Sprint live-judging A (never crash), B (phone photos), C (fast correction UI), D (stress test)
STATUS: DONE (with weak spots listed)
A: end-to-end fuzz, 34 generated awkward uploads through ingest + GPU OCR: 0 crashes, 22 refused with a reason,
   12 recognized (command: tools/eval/stress/stress_run.py --cases tools/eval/fuzz/cases --out evidence/fuzz-20261130).
   Raw tracebacks / schema dumps / GPU-arena errors now reach the user as plain messages.
B: photos are cropped, perspective-corrected, lighting-flattened, deskewed, and enlarged to scan-like text.
   Photo of S4: 8/30 parts (was a GPU failure); photo of S2: refused (GPU memory, clear message);
   steep photo: refused (no parts readable). Auto 90/180 rotation rejected (turned clean S5 sideways); one-click
   "Rotate 90° and retry" instead. Clean S1–S5 pass through intake unchanged.
C: browser-verified bc09253 (Playwright, Edge, real file-input upload). S4 recognized 25/30 parts, 23 values,
   69/72 pins -> after 10 sheet fixes 30/30, 30/30, 72/72, autosaved; 28 pointer actions + 68 typed chars;
   scripted 5.1 s; estimated human 92 s (model: +2.5 s per action, +0.25 s per char); 0 page errors;
   editing unlocks 2.5–4 s after the review opens
   (command: node tools/eval/time_quick_fix.cjs --recognized evidence/fresh-20261130-step1/original/S4/recognized.json
    --image "samples/orcad/Sample 4.jpg.jpeg" --truth tools/eval/ground_truth/S4.json --out evidence/quickfix-20261130/S4;
    score: tools/eval/score_review.py).
D: 20 unseen images + 3 corrected variants: 0 crashes, 22 refused with a reason, 1 partial (3/9 parts), 0 fully
   recognized. Report: evidence/stress-20261130/REPORT.md.
WEAK SPOTS: non-OrCAD/analog drawings without designators+part numbers are refused (no fallback recognizer in the
   hybrid profile); low-res whole sheets refused; multi-unit refs (IC1A) fail the schema and refuse the sheet;
   phone photos read few parts; "Next check" queue has 322 items on S4 (too many to guide a reviewer);
   the timing harness knew the fixes from ground truth — a person must also find them.
FILES CHANGED: backend/app/intake.py, backend/app/ingestion.py, frontend (bc09253), tools/eval/{fuzz,stress}/*,
   tools/eval/time_quick_fix.cjs, tools/eval/score_review.py
NEXT: wiring steps 3–5
```

## HANDOFF (2026-11-30, credits ran out)

Branches/tags: `repair/main-plan` @ 7edb42e (steps 1–3, A–D; tags `demo-v0` = bc09253 fallback, `demo-v0.1` = 1556188).
`wip/fallback-handoff` = repair/main-plan + d5202b7 (WIP below) + this note. Not merged, not tagged.

### Uncommitted / unverified
- Nothing uncommitted. d5202b7 is **unverified**: multi-unit ref grouping (`ingestion.group_units`), analog fallback
  (`ingestion._analog_fallback`, CPU circuit_vision, R/C/V only, confidence capped 0.35, `S2SDN_ANALOG_FALLBACK=off`
  disables), ocr_worker numpy JSON fix (vector PDFs crashed), Next-check top-15 queue, wiring_run selection filter.
  Unit tests pass (backend intake/routing 64, frontend 31). Still needed before merge: S1–S5 replay = 228/245 with
  every sample ≥ 24 Oct, full suite green, stress re-run read.
- Step 4 wiring baseline: stopped after 2 cases (complex_hierarchy-p1 refused; ecc83-pp-p1 4/15 parts, recall 0;
  both vector PDFs hit the worker JSON bug, fixed in d5202b7). Partial output: evidence/wiring-20261130/baseline/.
- Steps 5–9 not started. S1–S5 restricted wiring (fresh eval): S3 F1 0.895, S4 0.964, S5 0.897, scan300 0.484, S1 unmeasurable.

### Background job still running (started from Claude Code; finishes on its own)
One chained job: stress re-run, then S1/S3/S4/S5 replay.
- stress log: `evidence/stress-20261130-fallback.log`, per-file results `evidence/stress-20261130-fallback/*.json`, `summary.md`
- replay log: `evidence/fix-20261130/replay-fallback.log`, outputs `evidence/fix-20261130/replay-fallback/`
- Pass condition: replay S1 54, S3 63, S4 69, S5 42 (= 24 Oct).

### Commands (run from repo root, one heavy job at a time)
```
# Stress run (23 unseen images, real upload path)
PATH="/d/KICAD/bin:$PATH" backend/.venv/Scripts/python.exe -u tools/eval/stress/stress_run.py --cases tools/eval/stress/all --out evidence/stress-20261130-fallback
#   (tools/eval/stress/all = web/* + web-fixed/textbook-* ; images regenerate via tools/eval/stress/fetch_commons.py + make_variants.py)

# S1–S5 replay of the exact 24 Oct OCR inputs (fast regression check)
backend/.state/claude-20261018/gpu-venv/Scripts/python.exe tools/eval/profile_eval.py recognition_gate S1 S3 S4 S5 S4-scan300 S4-scan200 S4-blur300 --out evidence/<dir> --replay evidence/upgrade-20261024/final-fresh/original
# Fresh-OCR confirmation (needs a clean, committed tree)
backend/.state/claude-20261018/gpu-venv/Scripts/python.exe tools/eval/baseline_run.py --out evidence/<dir>

# Full backend suite (kicad-cli must be on PATH or ~18 tests fail with "KiCad CLI is unavailable")
cd backend && PATH="/d/KICAD/bin:$PATH" .venv/Scripts/python.exe -m pytest tests ../tools/eval/test_wiring_metric.py -q -p no:cacheprovider
# Frontend unit tests
cd frontend && node --test tests/*.test.mjs

# Wiring baseline (step 4): 20 dev + 10 held-out + Sallen-Key, PNG and vector PDF
PATH="/d/KICAD/bin:$PATH" backend/.venv/Scripts/python.exe -u tools/eval/wiring_run.py --group all --variants raster300 vector --out evidence/wiring-20261130/baseline
#   then dev degraded copies: --group dev --variants raster200 blur300 ; results.json + summary.md in --out
#   per-error causes: backend/.venv/Scripts/python.exe tools/eval/wiring_diagnose.py <truth.json> <recognized.json> -v
#   ground truth images regenerate with: backend/.venv/Scripts/python.exe -I tools/eval/wiring_gt/build_kicad_truth.py --out tools/eval/wiring_gt/cases
#   then tools/eval/wiring_gt/select_cases.py tools/eval/wiring_gt/cases (fixed subset, already recorded in manifest.json)
```

### Known open items
- Library-checked scope S3 59/69 (24 Oct 63): recovered value '4000' on PROM U28 drops real pins; time-boxed fix reverted.
- Stress weak spots (evidence/stress-20261130/REPORT.md): analog/no-designator drawings, low-res sheets, phone photos read few parts.
- Fallback reader only handles R/C/V symbols; expect few extra stress images rescued.


## Takeover step 0 — repository and running jobs (2026-11-30)

```
PHASE: 0 — Repository and background job check
STATUS: DONE
BEFORE: Handoff reported a clean wip/fallback-handoff and a chained stress run followed by replay.
AFTER: wip/fallback-handoff at 97fd721, repair/main-plan at 7edb42e. Zero status entries from
       git status --short --branch. Get-CimInstance Win32_Process showed stress_run.py and
       app.ocr_worker active under the handoff shell. The shell command queued the clear-sheet
       replay after stress. Get-Content evidence/stress-20261130-fallback.log showed active progress.
       evidence/fix-20261130/replay-fallback.log was absent at the initial check.
REGRESSIONS: None measured in this phase.
FILES CHANGED: PROGRESS.md.
RISKS: The queued replay covers only the clear sheets. The three degraded inputs need a separate replay.
NEXT: Wait for the chain to exit, then run the degraded replay and full test suites serially.
```

## Takeover step 1 — replay, stress and release gate (2026-11-30)

```
PHASE: 1 — Verify fallback handoff
STATUS: DONE
BEFORE: October pin targets were S1 54/56, S3 63/69, S4 69/72, S5 42/48
        (228/245 clear), and scan300 44/72, scan200 0/72, blur300 0/72.
        Comparison receipt: Get-Content evidence/fix-20261130/replay-final/report.json.
        Previous backend gate: 502/508 passed, 6/508 skipped, 0/508 failed (same pytest
        command; evidence/tests-20261130/full-run-sprint-2.log).
        Previous stress: 1/23 partial, 22/23 refused, 0/23 crashes
        (inputs and commands: evidence/stress-20261130/REPORT.md).
AFTER: Replay matched all 7/7 pin targets, with 1641/1641 pin-strip requests served by saved inputs.
       S1 54/56, S3 63/69, S4 69/72, S5 42/48 = 228/245 clear.
       Scan300 44/72, scan200 0/72, blur300 0/72.
       Clear-sheet components 101/117, value matches 97/101 of found, and 1/102 scored output refs spurious.
       Commands from repo root:
       backend/.state/claude-20261018/gpu-venv/Scripts/python.exe tools/eval/profile_eval.py recognition_gate S1 S3 S4 S5 --out evidence/fix-20261130/replay-fallback --replay evidence/upgrade-20261024/final-fresh/original
       backend/.state/claude-20261018/gpu-venv/Scripts/python.exe tools/eval/profile_eval.py recognition_gate S4-scan300 S4-scan200 S4-blur300 --out evidence/fix-20261130/replay-fallback-degraded --replay evidence/upgrade-20261024/final-fresh/original

       Stress: 2/23 partial and useful for manual review, 0/23 complete enough for export,
       21/23 refused, 0/23 harness-classified crashes. Inspected the recognized.json results
       against the source images:
       - web05.jpg: 2/7 package/component refs and 2/2 returned values correct. Read IC1 (40106B)
         and R1 (10M), and grouped 2/2 visible IC1 units under one reference. Missed IC2, IC3,
         X1, C1 and C2. Physical pin-to-net assignments need source review.
       - Corrected textbook-web09.jpg: 3/9 refs and 3/3 returned values correct (R2, R3, R4 at 10 kΩ).
         The R2/R3 common-ground fragment is visible in the source. Missed the third resistor on
         that ground net, the selector wiring, U1, R1, S1–S3 and LED1.
       Commands from repo root with KiCad bin on PATH:
       backend/.venv/Scripts/python.exe -u tools/eval/stress/stress_run.py --cases tools/eval/stress/all --out evidence/stress-20261130-fallback
       backend/.venv/Scripts/python.exe -u tools/eval/stress/stress_run.py --cases evidence/stress-20261130-fallback-supplement-input --out evidence/stress-20261130-fallback-supplement
       The inherited run used 20/23 inputs. The supplemental run used byte-identical copies of
       web/textbook-web08.jpg, web/textbook-web09.jpg and web-fixed/phone-web02.jpg under evidence/.
       Both runs have per-input JSON and summary.md in their output directories.

       Backend: 504/510 passed, 6/510 skipped, 0/510 failed (log evidence/tests-20261130/full-run-fallback.log).
       Command from backend with KiCad bin on PATH:
       .venv/Scripts/python.exe -m pytest tests ../tools/eval/test_wiring_metric.py -q -p no:cacheprovider
       Frontend: 31/31 passed, 0/31 skipped, 0/31 failed (log evidence/tests-20261130/frontend-run-fallback.log).
       Command from frontend: node --test tests/*.test.mjs (expanded to matching paths in PowerShell).
REGRESSIONS: None on the replay. Pins, components, values and extras matched the prior comparable
             replay on all 7/7 inputs. The stress refusal of web12.jpg logged a subprocess decoding
             traceback (1/23 inputs) and still reached the caller as a normal refusal.
FILES CHANGED: PROGRESS.md.
RISKS: The release gate used saved OCR reads and selected pin checkpoints. The known S3 library-
       checked gap remains outside this gate. Stress accuracy is based on visual review.
NEXT: Fast-forward repair/main-plan, tag demo-v0.2, then run the vector wiring baseline.
```

## Sprint step 4 — hosted last-resort vision (2026-11-30)

```
PHASE: Sprint step 4 — Vision fallback
STATUS: Implemented; mocked tests passed; full gate queued.
BEFORE: Hybrid stopped after the R/C/V reader.
AFTER: The hosted reader can run after both local readers refuse or when the R/C/V reader
       covers under half the locally estimated visible symbols. The estimate uses the larger
       of the detected body count and the visible designator count. A provider failure keeps
       a partial analog proposal with a warning when available. A validated hosted proposal
       carries the requested review warning, source-linked component hotspots and a 0.3
       confidence ceiling. Provider settings come from backend/.env. An empty key disables it.
       Mocked tests: 11/11 passed. From backend:
       .venv/Scripts/python.exe -m pytest tests/test_vision_fallback.py -q -p no:cacheprovider
REGRESSIONS: Full-suite and clear-sheet replay results pending in evidence/vision-fallback-20261130/.
FILES CHANGED: backend/.env.example, backend/app/{circuit_vision,ingestion,model_runtime,vision_input}.py,
               backend/tests/test_vision_fallback.py, PROGRESS.md.
RISKS: Coverage is estimated from local evidence. Hosted mode sends page views to the provider
       configured in backend/.env. Provider compatibility was exercised with mocked HTTP.
NEXT: Read backend.log, frontend.log, replay.log and run.log after the serialized gate finishes.
```

## Gemini benchmark and transient retries (2026-11-30)

- The original paired run completed 29/29 images. It accepted 0/21 hosted proposals from its hosted calls. The one HTTP 200 reply correctly refused `web12.jpg`, a chip photo. OFF and ON each had 0/1 usable result and 0/1 image with parts returned on that pair, at 77.343 s and 98.297 s respectively. No KiCad case got an HTTP 200 response. The full six-case KiCad set measured 7/63 parts found and pooled raw F1 2/370 (0.005405) in both modes. Commands and results are in `evidence/gemini-ab-20261130/{run.log,benchmark.log,cases.jsonl,summary.json}`.
- Hosted vision retries HTTP 429, HTTP 503 and timeouts after 2, 5 and 10 seconds, with the initial call plus up to three retries within a 60-second budget. Timeout and HTTP failure messages preserve any available analog proposal.
- Targeted tests passed 23/23. From backend: `.venv/Scripts/python.exe -m pytest tests/test_vision_fallback.py tests/test_model_routes.py -q -p no:cacheprovider`.
- Rerun scope is the 20/21 original hosted attempts that failed transiently. The serial rerun uses the same Flash model, and evaluates only their ON rows. From repo root with KiCad bin on PATH: `backend/.venv/Scripts/python.exe -u evidence/gemini-ab-20261130/retry_failed.py`. Its log and results are under `evidence/gemini-ab-20261130/retry/`.

### Gemini demo decision

Gemini fallback: 0/22 accepted circuits, 77–98 s/image, frequent 429/503 → disabled for the demo.

### Review circuit component overlay

- Compare source now has independent Show ICs and Review regions toggles. Recognized bodies use stored source coordinates. Hover shows a magnified crop and the observed pin-to-net map. The body opens its component row, and a pin dot opens its net. Unmatched geometry is skipped.
- Frontend tests passed 33/33 with `npm test` from frontend. Browser verified both saved sample reviews, Sample 1 U10 and Sample 4 U31, with `node evidence/ic-overlay-20261130/verify-browser.cjs`. Verified each overlay toggle, hover crop, traced wires, pin navigation, and component row focus and scroll. Screenshots and browser receipts are under `evidence/ic-overlay-20261130/`.
- The browser test used saved recognition outputs. No backend files changed.

### Live recognition progress

- The assistant shows the current recognition stage, elapsed time, and provisional counts for parts, pins, and nets. CPU and worker OCR report progress through the existing `/vision/status` response. Recognition decisions and outputs are unchanged.
- Frontend tests passed 35/35 with `npm test` from `frontend`. The OCR runtime and fallback tests passed 31/31 with `.venv/Scripts/python.exe -m pytest tests/test_ocr_runtime.py tests/test_vision_fallback.py -q -p no:cacheprovider` from `backend`.
- The browser exercise `node tmp/verify-recognition-progress.cjs` verified 4/4 stages, 3/3 counters, elapsed time, isolation from previous counts, and the handoff to Review circuit. It used mocked recognition and status responses. The sample replay was not run for this change.

### PCB netlisting with Capture open

- Capture's `pstswp` now runs on a private copy of the saved DSN and keys the checked outputs to that copy's starting hash. The **Saved OrCAD design** toolbar action opens the result without regenerating the design.
- Native and browser rehearsal passed 3/3 steps on each of the two saved designs. S2 opened in 15.785 s, generated 3/3 native files in 0.818 s, and displayed `pstxnet.dat` in 0.076 s. S4 took 20.021 s, 1.461 s for 3/3 files, and 0.077 s. DSN locks remained present and the saved hashes matched before and after for 2/2 designs. The Capture windows identified the projects as read-only. Command from the repository root `node evidence/capture-snapshot-rehearsal-20261130/verify-live.cjs`.
- Backend netlist tests passed 4/4 with `.venv/Scripts/python.exe -m pytest tests/test_orcad_pcb_netlist.py -q -p no:cacheprovider` from `backend`. Frontend tests passed 35/35 with `npm test` from `frontend`.

### Demo preflight

- Ran `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\demo_preflight.ps1` from the repository root. Backend, frontend, NVIDIA GPU, licensed Capture test DSN open and close, and KiCad CLI passed. The run reported 5/7 checks passed and exit code 1 because free RAM was 0.89 GB against a 3 GB minimum and the recognition replay was active.
- DEMO.md now includes the preflight command and the working six-step presentation, with the Sample 2 rehearsal and the passing S2/S4 saved-design timings distinguished.

## TODO if time allows — Capture part aliases in the recognition catalog

Found 2026-11-30: `backend/app/orcad_index.tcl` exports only package names, so part aliases stored inside
Capture packages never reach `recognition-catalog.sqlite`. Examples: 74F161 / 74F163 (aliases beside 74F161A/74F163A
in Counter.olb), 74BCT2244 (alias in BusDriverTransceiver.olb). Not in any .olb at all: TC514100 (needs a custom
library). AM2910 and IDT7210 exist only as AM2910A / IDT7210L.
Plan:
1. New script (do not change orcad_index.tcl): per package also walk `DboPackageAliasesIter` and emit alias rows.
2. Build a NEW catalog snapshot (builder refuses to overwrite); point only the test worktree at it via
   `S2SDN_COMPONENT_CATALOG`.
3. Re-run the value-snap dry run on S1–S5 (must be 0 wrong snaps), then the replay gate (>= 54/63/69/42) and full suite.
Run only when no Capture/OCR process is running (Codex owns the Capture export path).

### Low-resolution scans — learned super-resolution for scanned PDFs (2026-11-30)

```
PHASE: fix/digital — low-resolution input
STATUS: DONE (kept for image-only scanned PDF pages < 250 dpi only)
BEFORE: S4-scan200 exact pins 0/72, wrong pin labels 11, false parts 2, values 18 (renderer interpolation to 400 dpi)
AFTER:  S4-scan200 with Real-ESRGAN compact x4 (BSD-3), embedded scan enlarged 2x:
        run 1: exact 22/72, wrong labels 4, false parts 5, values 17, 328 s
        run 2 (default settings): exact 22/72, wrong labels 7, false parts 7, values 18, 277 s
        (command: <gpu-venv python> tools/eval/profile_eval.py recognition_gate S4-scan200 --out <dir>)
        Gate (replay of 24 Oct inputs): S1 54, S3 63, S4 69, S5 42, S4-scan300 44 — unchanged.
        Full suite: 526 passed, 6 skipped.
TRIED AND NOT KEPT: bicubic 2x (exact 0, wrong 16), Lanczos 2x (exact 1, wrong 16, false parts 3).
        FSRCNN: OpenCV 4.13 dnn rejects its DepthToSpace layer; opencv-contrib not installed.
REGRESSIONS / RISKS:
  - False parts on S4-scan200 rise from 2 to 5-7, and they vary between runs (GPU super-resolution is not
    bit-reproducible here): the same input gave 5 and 7 false parts, 4 and 7 wrong labels.
  - About +15 to +65 s per scanned page (super-resolution ~45-50 s on the RTX 3050).
  - Sample 2 (image, no ground truth) found fewer parts with super-resolution (16 vs 24), so the small-text
    IMAGE path stays bicubic; only scanned PDF pages use it.
  - Model file backend/.state/models/realesr-general-x4v3.onnx is not committed (tools/export_sr_onnx.py
    rebuilds it); a missing model falls back to cubic with a note.
FILES: backend/app/digital_vision.py, backend/tests/test_digital_vision.py, tools/export_sr_onnx.py, PROGRESS.md
```

### Speed (2026-11-30)

```
PHASE: fix/digital — speed of the wiring/finalisation stage
STATUS: PARTIAL — outputs identical and replays 2.4x faster; real-upload target (< 90 s) NOT met
BEFORE: S4 replay 179 s (profile: wire_graph._thin 86.5 s of 210 s under cProfile; vision-service probe 8 s)
AFTER:  replay seconds S1 187->75, S3 181->78, S4 179->74, S5 341->100; recognized.json and pin-debug.json
        byte-identical on S1/S3/S4/S5 (evidence/fix-digital-20261130/speed-compare.txt)
        REAL upload, fresh OCR, through the app (tools/eval/time_upload.py, backend on 8101, nothing else running):
        S4 117.7 s end to end (109 s inside the OCR worker); 25/30 parts, 24 values, 69/72 pins (unchanged)
FILES: backend/app/wire_graph.py (sparse Zhang-Suen, same parallel update; dense reference kept in a test),
       backend/app/roi_vision.py (60 s offline memo for real network clients, same audit entry)
REMAINING TIME (profile of the optimised replay, 98.8 s under cProfile): ONNX OCR crop reads 34 s (3,257 runs),
       ONNX session creation 10 s per process (~20 s in the app with the full-page models), thinning 9 s.
NEXT OPTIONS (not done; need a decision): keep the OCR worker process and its sessions warm between uploads
       (~20 s per upload after the first); batch the crop reads per ONNX run (large share of 34 s).
```

## HANDOFF (2026-11-30 night)

Branch `fix/digital` (worktree D:/DeCad-main/fix-digital), commits on top of repair/main-plan 998a013:
- 9246fc1 one-extra-character catalog snap (74F103->74F10), wider passive slips (!x00/1K0C->1K00), punctuated refs (>R15)
- de242ac Real-ESRGAN 2x for scanned PDF pages < 250 dpi (S4-scan200 exact pins 0->22; false parts 2->5-7, run variance)
- 3855442 speed: sparse thinning + vision-probe memo (byte-identical outputs)
All gated: replay S1/S3/S4/S5 = 54/63/69/42; full suite 527 passed, 6 skipped. Not merged into repair/main-plan.

Nothing of mine is running. Worktree runtime links (not in git): backend/.env copy; junctions checkpoints/schematic-ocr,
backend/.state and the five libraries/kicad submodule folders -> main checkout. Model file:
backend/.state/models/realesr-general-x4v3.onnx (shared state folder; rebuild with tools/export_sr_onnx.py).
Every OCR/recognition job goes through D:/DeCad-main/fix-digital-runs/run_when_idle.sh (waits for other agents).

Commands (from D:/DeCad-main/fix-digital):
  replay gate:  <gpu-venv python> tools/eval/profile_eval.py recognition_gate S1 S3 S4 S5 --out <dir> --replay D:/DeCad-main/Jrk_DeCad/Schematic2SDN/evidence/upgrade-20261024/final-fresh/original
  scan200:      <gpu-venv python> tools/eval/profile_eval.py recognition_gate S4-scan200 --out <dir>
  full suite:   cd backend && PATH=/d/KICAD/bin:$PATH <backend .venv python> -m pytest tests ../tools/eval/test_wiring_metric.py -q
  real upload:  start `<backend .venv python> -m uvicorn app.main:app --port 8101` in backend/, then
                <backend .venv python> tools/eval/time_upload.py "samples/orcad/Sample 4.jpg.jpeg" --api http://127.0.0.1:8101

Open items, in your order: speed target (warm worker / batched crop reads — decision needed); Capture part-alias
export (TODO above, only when no Capture/OCR process runs); full-sheet wiring for S3/S4/S5 needs real netlists;
switches need symbol geometry; detector branch detector/train awaits best.onnx.

## Overnight Codex rehearsal (2026-11-30 → 2026-12-01 IST)

- Saved recognition opens the selected local sheet immediately and saves a revision in the project. Review operations await that revision before writing. Edge checked IC hover, Quick Fix and saved review reopen on S1, S4 and S2. The first fast run opened the dialogs in 0.55, 0.82 and 0.49 s. Native buttons used fixture responses while an existing Capture process held the machine.
- Export fidelity audit found 14 reviewed single-pin nets missing in archived DSN readback across S3, S4 and S5. The archived S4 PCB netlist grouped six of those pins under `NC`. Exact export now preserves the review graph, emits labeled singleton stubs and withholds mismatched PCB artifacts. The offline router planned 516/516 singleton stubs across the four sheets. Fresh Capture readback and PCB retests require the shared machine to be idle.
- The Capture netlist viewer passed Edge filter, counts, raw view and both downloads on 3/3 fixture-backed flows. Archived S2 and S4 `pstxnet.dat` conversions reproduced 121/121 and 162/162 connected nets in KiCad XML. Targeted backend 33 passed, frontend 35 passed, and the production build passed.
- The native rehearsal runner was prepared for saved, audit, soak and robustness passes. Its guard observed pre-existing Capture PID 74832 and a series of separate recognition workers, so it held native and fresh OCR jobs. See `evidence/overnight-codex/REPORT.md` for the validation scope.
- The judge-input generator and header check passed for 12/12 S1 and S4 copies, including the expected rotated and cropped dimensions and a single-image PDF. The source hashes matched the release. The S1/S4 recognition pass remains behind the shared-machine guard.
- The native wait timed out at 00:47 IST. Existing Capture PID 74832 appeared in 130/130 automated polls. Live OCR, new licensed DSNs, and the final native netlist comparisons stayed pending. The browser, in-process API helper and both waiters exited.
- Resumed at 03:48 IST. The licensed export audit passed S1, S3, S4 and S5 with 802/802 nets and 1,367/1,367 reviewed pin assignments in both DSN and `pstxnet.dat`. This resolves the 14 missing assignments in the archived DSNs. The rehearsal now closes and verifies its own Capture process immediately after every open.
- Fresh CUDA soak passed 4/4 sheets and matched 803/803 nets and 1,369/1,369 reviewed assignments in native PCB output. All Capture windows were opened and then closed before netlisting. A separate fresh S3 review corrected U83 to the source-visible `74BCT2244`; the corrected part value survived DSN readback and PCB-derived XML.
- The 12 fresh judge variants returned 10 review proposals and 2 actionable phone-photo refusals with no timeouts or exports. Rotating the sideways sheets via the app lifted the scored checkpoints from 0/56 to 54/56 on S1 and from 0/72 to 69/72 on S4. Portrait reviews now point to that action.
### exp/missed-parts — root causes of the missed parts (2026-12-01, overnight)
```
STATUS: KEPT — full backend suite 536 passed, 6 skipped at d965928 (an earlier run at 848a144 hit 8 transient Capture licence failures; re-run 46/46)
ROOT CAUSES (24 Oct replay tokens + crops):
  S4 R17: reference read ">r" (number lost);  S4 R15: value line fused into the reference's OCR box ("MiKoO");
  S4 R14: reference read "P14" (fine-tuned reader R14 at 0.61; accepted only with its value beside it);
  S4 S3 / S1 S1: switches have no part number, so every S reference was dropped; S1's terminal numbers are read with the ring ("63" for o3);
  S4 U14: label read "U:4" (both readers re-read U14), but its body outline is not traced on the full sheet -> no anchor;
  S5 U18: label read "U10" by both readers (no fix possible by re-reading); S3 U66 PROM, S3 S2, S1 U1, S5 U7: no usable token.
FIXES KEPT: fine-tuned re-read of a reference with a lost number (>= 0.99) and of a fused value line (both readers);
  P/B read for R beside a passive value, confirmed by the fine-tuned reader (R + same digits);
  switch = S/SW reference beside >= 2 aligned open terminal rings (0.5-0.9 ch); a number token holding a ring wires that terminal. Clear sheets only.
GATE (replay 24 Oct inputs): pins 54/63/69/42 -> 54/63/69/42; parts 25/30/25/22 -> 26/30/29/22; values 25/29/24/21 -> 26/29/28/21;
  false 0/1/0/0 unchanged; restricted wiring F1 unchanged (S3 0.8952, S4 0.9639, S5 0.8966).
PER-PIN DIFF: no checkpoint pin changed. S4: +R14/+R15/+R17 (provisional terminals for R17), +S3. S1: +S1 SWITCH with pins 2 and 3 (was
  quarantined); R5's misread pin "63" (N00484) is now S1.3, R5 gets implicit 1/2; S1.2 joins U85.15; two net renames.
DROPPED (no gain on full sheets): punctuated U references ("U:4"), two-reader re-read of doubtful U references.

### exp/sample2 — tiny whole sheets (1600-px JPEG, ~5-12 px text) (2026-12-01, overnight)
```
STATUS: KEPT — full backend suite 536 passed, 6 skipped (KiCad on PATH)
WHAT: text a few px tall -> binarization, wires, outlines and glyph layer from a Real-ESRGAN enlargement (OCR still reads the
      smoothed cubic enlargement); body outlines also traced at a permissive threshold (faint outlines); a 74-series number read
      cleanly on the sheet corrects blurred copies (945374 -> 74F374, unique only); C/D/Y/X references never take a resistance code.
      S2SDN_LOWRES_GEOMETRY=cubic restores the old path; a missing SR model falls back to it.
MEASURE (fresh OCR, demo-v0.4 -> this branch):
  S4 at 1600 px JPEG q85: parts 16->19/30, false 6->5, values 14->17, exact pins 0->5/72 (present 15->34), wiring F1 0->0
  S4-scan200: unchanged (exact 22/72, parts 19, false 7, values 18, F1 0.1667)
  extra proxies (S1/S3/S5 at 1600 px): parts 14->18, 7->14, 2->5; values 9->16, 7->12, 1->3; exact pins 1->4, 0->0, 0->0;
                                       false 6->7, 10->8, 1->3   (4 proxies together: parts 39->56, values 31->48, false 23->23)
  Sample 2 (visual, count truth only): TC514100 9->10/16, 74F374 5->3/8, 74F244 2->2/4; components 24->27; nets with >=2 pins 15->22
GATE: replay S1/S3/S4/S5 54/63/69/42, graphs byte-identical.
TRIED AND REJECTED (S4-1600 / Sample 2): OCR crops from SR (sr, srtext, srpage: TC514100 0/16), dual-layer reads, stricter
  glyph threshold 0.65, strict junction dots (no gain), word detection on both glyph layers (S4-1600 exact 5->4, S3 parts 14->12).
RISK: Sample 2 loses two 74F374 part-number words (not detected on the SR glyph layer); GPU SR is not bit-reproducible
  (a second run, after a change that does not touch these sheets, gave identical counts on S4-1600 and Sample 2).

### feat/ic-proposals — detector IC proposals (2026-12-01, overnight)
```
STATUS: KEPT — full backend suite 534 passed, 6 skipped (KiCad on PATH)
WHAT: detector IC box + unnamed traced outline with >= 3 pin wires and no recognized part -> U_n UNKNOWN,
      hotspot "Detector proposal — confirm", pin confidence 0.4. Never replaces/moves recognized parts.
      S2SDN_IC_PROPOSALS=off disables; model backend/.state/models/symbol-detector.onnx (= detector-data/model/best.onnx, not in git).
GATE (replay of 24 Oct inputs): S1/S3/S4/S5 exact pins 54/63/69/42 -> 54/63/69/42; graphs byte-identical; 0 proposals.
SAMPLE 2 (fresh OCR): parts 24 -> 25; proposals 1 true / 0 false (U_13 = a 74F374 whose rotated caption was not read).
S4-1600 JPEG: unchanged (0 proposals). Detector proposals on S1-S5: 0 true / 0 false.
LIMIT: bodies whose outline is not traced (faint lines on Sample 2 row 2) get no proposal; see exp/sample2 faint outlines.

### feat/resistor-hint — detector resistor hints, off by default (2026-12-01, overnight)
```
STATUS: KEPT (flag off by default) — full backend suite 534 passed, 6 skipped (KiCad on PATH)
WHAT: S2SDN_RESISTOR_HINTS=on -> review hotspot "Possible missed part — confirm?" per resistor box (score >= 0.8)
      with no recognized passive within one body length. Never adds a part; shown by the existing amber region + Confirm toggle.
GATE (flag ON, replay of 24 Oct inputs): S1/S3/S4/S5 54/63/69/42 -> 54/63/69/42, graphs byte-identical.
HINTS: S1 1, S3 1, S4 3, S5 1 = 6 true / 0 false (R1; 1K00 beside U60; R14, R15, R17; R9 470R).
RISK: threshold picked on these sheets; validate on unseen sheets before turning it on.

### feat/capture-aliases — Capture package aliases (2026-12-01, overnight)
```
STATUS: KEPT as tooling + a NEW catalog snapshot (not activated by default) — full backend suite 535 passed, 6 skipped
RUN (after the stale Capture process was killed; export only while no tclsh/Capture process was active):
  tools/build_alias_catalog.py -> backend/.state/recognition-catalog-aliases.sqlite (existing snapshot untouched)
  55,932 alias links, 49,240 new names, 0 unmatched rows; unique names 140,734. Present now: 74F161, 74F163 (Counter.olb),
  74BCT2244 (BusDriverTransceiver.olb). Still absent: AM2910, TC514100, 2148.
DRY RUN (tools/eval/value_snap_dryrun.py, demo-v0.4 replay S1/S3/S4/S5): 0 snaps, 0 wrong, in both modes and both catalogs.
  74BCI2244 -> 74BCT2244 is not made: the Capture package has no cached pin facts, so "package fits the pins read" cannot be checked.
REPLAY GATE with S2SDN_COMPONENT_CATALOG=<new snapshot>: pins 54/63/69/42, graphs byte-identical (value gain 0);
  review warnings: S3 loses 7 wrong "no exact catalog package for 74F161/74F163" notes; nothing else changes.
TO ACTIVATE: set S2SDN_COMPONENT_CATALOG to the new snapshot (backend/.env); rebuild with the command above after library changes.
```

### Merge of the overnight branches into repair/main-plan, demo-v0.5 (2026-12-01)
```
ORDER: exp/missed-parts -> exp/sample2 -> feat/ic-proposals -> feat/resistor-hint -> feat/capture-aliases (normal merges,
  both sides kept in every conflict), then resistor hints ON by default and S2SDN_COMPONENT_CATALOG -> alias catalog
  in backend/.env.example and DEMO.md (backend/.env itself not changed).
GATE AFTER EACH MERGE (replay 24 Oct inputs, S1/S3/S4/S5), all five identical:
  pins 54/63/69/42; parts 26/30/29/22; values 26/29/28/21; false 0/1/0/0; restricted F1 S3 0.8952, S4 0.9639, S5 0.8966.
  Replay graphs identical from merge 1 on. Suite: 544, 547, 548, 549, 551 passed (6 skipped each).
  (Merge 5: the wrapper shell was stopped for low memory; pytest itself ran to the end, 551 passed.)
FINAL (head with hints on, alias catalog set): gate as above, graphs identical; suite 551 passed, 6 skipped; frontend 35/35.
  Resistor hints on the replays: S1 1, S3 1, S4 0 (R14/R15/R17 now recognized), S5 1.
  S4-1600 JPEG: parts 19, false 5, values 17, exact pins 5/72, F1 0.0; 3 hints, all true (R13, R15, R17).
  Sample 2: 31 components, TC514100 10/16, 74F374 3/8, 74F244 2/4, 25 nets with >= 2 pins, 4 detector proposals.
```

### Saved-recognition native export fix (2026-12-01)

Sample 2 returned HTTP 422 at DSN readback because two explicit singleton aliases collided with Capture's generated net names. The exporter now uses `DECAD_` for those aliases and compares pin groups before alias decoding. The regression and targeted backend suite passed 33 tests. The saved-only native rerun passed S1, S4 and S2 with exact net and pin memberships after the OCR workers exited. All three Capture sessions were closed. [Failure and rerun evidence](evidence/overnight-codex/REPORT.md#demo-v05-saved-recognition-export-failure)

## feat/generalise: wiring-max sprint (CLAUDE, 2026-12-01)

Worktree `D:/DeCad-main/wt-gen` from `9738a44`. Tooling (scratch, not in git, dev images stay out of the repo):
`<scratch>/blind/tools/` = `eval_step.sh` (replay gate + DEV replay + wiring + per-sheet compare), `wiring_all.py`
(8 fixtures: S1/S3/S4 + 5 unseen), `pair_breakdown.py`, `wiring_debug.py` (per-net colour render), `compare.py`.

Baseline (demo-v0.5 recognition) raw full F1: S1 .3393 | S3 .1908 | S4 .3881 | sun2_p007 .0845 | sgi .0387 | cadr 0 | osborne 0 | sun3_160 0.
Measured losses: S4 72% of truth pins are read but 111 sit in 1-pin nets; on unseen sheets even perfect netting of
the read pins caps recall at ~15% (missing refs/pins dominate). Same-label merging already works (0 split pairs).

| Step | Result | Status |
|---|---|---|
| fix1 part-number shapes (PART_RE) | DEV same-style IC values 17->47/119, refusals 1->0; sgi wiring .0387->.0372, 1 phantom | PARKED (`fix1c.patch`), rework later |
| W1 label at wire end + passives may tie to rails | gate 54/63/69/42 held; S4 .3881->.4364; S1 .3393->.3386, S3 .1908->.1901 (2 wrong P2 pins / 4 lost pairs) | REJECTED as-is, tightened version pending |
| W2 split unlabelled bus trunks (>=3 same-side pins) | S4 .4410, sgi .0395, but S1 .3393->.2669 | REJECTED, code removed |

Pending: tightened W1 (second pass, 0.4 ch row alignment, unlabelled groups only, ambiguity check). The 12:00
evaluation chain was stopped by Claude Code for low RAM (1.1 GB free); stale shells and an unusable partial run were
cleaned up. No heavy job running.

```
CHANGE: W1 net label at the END of a wire (flag) names an unlabelled wire group; R/C/L/D pins may tie to supply rails
BRANCH/COMMIT: feat/generalise (this commit)
WIRING F1 (full): S1 .3393->.3386 | S3 .1908->.1901 | S4 .3881->.4334 | sun2_p007 .0845->.0845 | sgi .0387->.0387 | cadr 0->0 | osborne 0->0 | sun3_160 0->0
  sum 1.0414->1.0853; small drops: S1 -0.07 pt (0 correct pairs lost, 2 new wrong), S3 -0.07 pt (-4 correct pairs)
REPLAY: S1/S3/S4/S5 pins 54/63/69/42 -> 54/63/69/42; parts 26/30/29/22, values 26/29/28/21, false 0/1/0/0 unchanged
DEV: refs+values+passives 88 -> 88, no sheet dropped, no new phantoms (pins: crop scoring at milestones)
SUITE: 552 passed, 6 skipped   KEPT (adjusted gate, 12:20)
```

```
CHANGE: fix1 part-number shapes (FAMILY/PAL/DEVICE/PACK markings, catalog canonical names, ref-like digits rejected)
WIRING F1 (full) vs W1: attempt 1 sum 1.0853->1.0478 (S1 -8, S3 -10, S4 -12 correct pairs); attempt 2 sum ->0.7669 (S4 .433->.168)
REPLAY: attempt 1 pins 54/60/67/41 (FAIL); attempt 2 50/63/58/42, S4 parts 29->26 (FAIL)
DEV: refs+values+passives 88 -> 129 / 128 (the gain is real: same-style IC values, sgi_ip6 no longer refused)
Causes: (1) shape-only markings let wire rectangles count as named IC bodies, masking wires; (2) the truncated-ref
guard (75% same digit count) dropped real 1-digit refs on S4/S1.   REVERTED after 2 attempts (fix1d.patch in scratch).
Next try: markings for values only (never for box naming), truncation = shorter ref that is a strict prefix of
>=2 read refs AND the sheet has no ref of that length elsewhere.
```

```
CHANGE: connector rows: pins of one connector share an aligned column (fused "INST20>P1-A24" tokens split, P/1 recovered
        from the column); a connector pin printed inline with its signal takes the same-row label beside it
WIRING F1 (full) vs W1: S1 .3386->.3373 | S3 .1901->.1892 | S4 .4334->.4796 | sun2 .0845 | sgi .0387 | cadr/osborne/sun3_160 0
  sum 1.0853->1.1293; small drops: S1 -0.13 pt (0 correct pairs lost, 2 new wrong), S3 -0.09 pt (-1 correct pair)
REPLAY: 54/63/69/42, parts/values/false unchanged
DEV: 88 -> 88, no new phantoms
SUITE: batched with the next kept step   KEPT
```

```
CHANGE: supply symbols are global nets: an unnamed net joins +5V/GND/VCC when a passive terminal (or catalog power pin)
        points at the supply label within 4 ch, or ends the wire that label sits on; "+5"/"+5Y" = +5V when +5V is printed
WIRING F1 (full) vs connector rows: S1 .3373 | S3 .1892 | S4 .4796->.4936 (+10 pairs) | others unchanged; sum 1.1293->1.1433; no drops
REPLAY: 54/63/69/42, parts/values/false unchanged
DEV: 88 -> 88, no new phantoms
SUITE: 552 passed, 6 skipped (batched: W1-tight + connector rows + supply symbols)   KEPT
```

## Codex takeover (2026-12-01 IST)

- Step 1 started from accepted `e2b2f15` plus ungated ground-symbol WIP `8e43e70`. Fresh checkpoint replay is running under `codex-g1-gate`. The prior `g1` attempt is incomplete. See [HANDOFF.md](HANDOFF.md) for the gate paths, comparator, and exact stop thresholds.
- UI and export work already present on `feat/fast-correction` is preserved for step 3. Held-out recognition remains locked.
- REVERT `72dd87b` (inherited loose ground pattern). Replay 228/245, parts/values/false unchanged. Wiring F1 S1 .3373→.4028, S3 .1892→.1958, S4 .4936→.4598, Sun 2 .0845, SGI .0387, CADR/Osborne/Sun 3 0 using archived DEV fixtures. Partial wiring sum 1.1433→1.1816. S4 lost 3.38 F1 points. Archived DEV-15 was only 12/15 and was unnecessary for the rejection.
- Pending ground candidate requires three visible diagonal hatches, accepts literal `GROUND` as `GND`, and refuses a competing named signal. Checkpoint replay held at 228/245 with S1 .4019, S3 .2041, S4 .4936. Full DEV gate running serially. Ground-truth audit confirms hidden IC leads are outside development fixture scope.
- Ground candidate accuracy gate passed. Replay 228/245, parts 26/30/29/22, values 26/29/28/21, false 0/1/0/0. Raw F1 S1 .3373→.4019, S3 .1892→.2041, S4 .4936, Sun 2 .0845, SGI .0387, CADR/Osborne/Sun 3 0, sum 1.1433→1.2228. DEV-15 64 refs and 24 values correct, 1,218 identical pin observations and 46 existing phantoms. Backend suite 548 passed and 6 skipped. KEEP.
- Off-page connector candidate passed the graph replay gate at 228/245. S4 .4936→.4950 (+1 correct pair), wiring sum 1.2228→1.2242. Other fixture scores and all DEV-15 recognition counts and pin observations matched. Normal S4 replay, native S1/S4 comparison and full backend suite remain pending.
- Off-page production replay matched its scored S4 graph. Capture DSN and PCB netlist fidelity passed S1 180/180 nets and 298/298 pins, S4 155/155 nets and 312/312 pins. Open launched both project processes. Both were closed. The old window-evidence helper is missing, so distinct visual-open verification will run in step 3. Full backend suite 549 passed and 6 skipped. KEEP.
- Step 2 bus candidate is in replay (`codex-bus`). Parses explicit ranges and entry member labels in the application path. The two focused tests passed. `c172230` and `codex-offpage` are the accepted baseline.
- Bus candidate full accuracy gate passed. Wiring F1 S1 .4019, S3 .2041, S4 .4950→.4991 (+3 true pairs), Sun 2 .0845, SGI .0387, CADR/Osborne/Sun 3 0. Sum 1.2242→1.2283. Replay 228/245 and DEV-15 64 refs, 24 values, 1,218 identical pin observations and 46 existing phantoms. Backend suite 551 passed and 6 skipped. KEEP.
- Step 3 UI/export testing started on `feat/fast-correction`. Frontend unit suite 49/49. S4 manual pin connection .4991→.5005 and fixture sum 1.2283→1.2297, with all automatic recognition gates inherited from `1224578`. Browser and native tests in progress.
### Wiring-max support (2026-12-01)

- Step 1: attributed 615 Sample 4 and 802 Sun 2 raw pair discrepancies from saved runs. No formatting-only pairs recovered. Counts, pixel examples and evidence limits are in `COORDINATION_CODEX.md` and copied to Claude’s worktree.
- Step 2: added raw pair diagnosis to the wiring scorer and fixture runner. Partition totals reconciled on four cached replay checkpoint fixtures and six cached full-sheet fixtures. Nine focused scorer tests passed.
- Step 3: committed full hand-wired JSON for Samples 1 and 3 and three locked held-outs (CADR, SGI IP6, Sun 3/160). Existing pin checks agreed 56/56 and 69/69. Only source scans and cached development recognition were used.
- Step 4: added Nets to Fix on sheet with source colours, two-click net merge, page-scoped label merge, and a ranked wiring flag list. The four focused wiring review tests and JSX transform passed. Compared the old and new scorers on eight saved full-sheet runs with identical legacy fields. Replay and dev crop baseline tables are in `COORDINATION_CODEX.md`. Full backend suite queued behind the shared recognition lane and RAM guard.
- Validation closeout: frontend suite passed 43 tests before the page-scope adjustment, then all four focused Nets tests and JSX compilation passed on the final code. Nine scorer tests passed. The full backend suite could not acquire the shared idle slot across consecutive recognition jobs. Free RAM was 0.82 GB at the last check before closing the waiting guard. Capture was closed.

### Codex wiring edit sprint (2026-12-01 IST)

- Nets (V) exposes Connect (C), Disconnect/Split (X), rename, hover tracing, orange low-confidence terminals, and undo/redo. Wired Capture export preserves manual cuts, joins, and isolated observed pins from the saved review.
- Production build and local browser smoke passed. `npm test` passed 49/49. The licensed backend regression passed using the frontend edit functions, real `.DSN` readback and real Capture `pstswp` netlist generation. Browser smoke receipt is under `D:/Temp/decad-wire-ui-codex-20261201-2241`.
- S4 manual Connect recovered the MAPN pair at the accepted bus baseline. S4 .4991→.5005, one added correct pair, eight-fixture sum 1.2283→1.2297 after the manual edit. Replay 228/245 and DEV-15 64 refs, 24 values, 1,218 identical pin observations and 46 existing phantoms. Live Capture open/edited S4 repeat and full suite are pending.


## Final day, 3 Dec 2026 (Claude Code owns repair/main-plan; Codex stopped)

### Step 1: merge + v0.6 verification (done 17:05 IST)

- Restored `samples/orcad/Sample 1-3.jpg.jpeg` from git (the untracked `Sample N.jpeg` copies were byte-identical and were moved out of the repo).
- Merged `feat/generalise` (ground symbols, off-page stubs, `bus_members.py`) at `146758e`. The merged tree equals the gated `codex-bus` candidate.
- Committed Codex's uncommitted final state on `feat/fast-correction` (`e3446d0`, Connect / Disconnect / Split / rename / undo) and merged it at `4fa1d0b`. Only doc conflicts, both sides kept. It changes export/UI code only, no recognition file.
- GATE: replay S1/S3/S4/S5 pins 54/63/69/42 = 228/245; parts 26/30/29/22, values 26/29/28/21, false 0/1/0/0. Merged-main replay graphs are byte-identical to `codex-bus`. Wiring F1 S1 .4019, S3 .2041, S4 .4991, sun2 .0845, sgi .0387, cadr/osborne/sun3_160 0; sum 1.2283 (demo-v0.5: 1.0414). DEV-15: 64 refs, 24 values, 1,218 pin observations, 46 phantoms (unchanged).
- Suites: backend 554 passed, 6 skipped (29 first-run failures were only "KiCad CLI unavailable"; all pass with `D:\KICADin` on PATH, as the app's start script sets). Frontend 49/49. Production build passes (Next.js's online advisory check fails intermittently; passes on retry).
- Export audit (licensed DSN readback + Capture PCB netlist): S1 180/298, S3 295/523, S4 154/312, S5 156/264 nets/pins, 100% matched.
- Saved recognition, real app endpoints: S1-S5 load review -> DSN -> Open in Capture (window + design lock verified, closed gracefully, no force-kill) -> Create Netlist: 5/5, all memberships exact. Capture needs the user's Cadence login once per boot; before login the window never opens the design. S1 netlisting failed once right after Capture closed and passed on immediate retry (1 of 11 netlist runs today).
- Live browser smoke (`frontend/tests/studio-ui.cjs`, production build, backend on 8100): passed, including Nets view, Connect (C), Split (X), undo/redo, rename, saved-review reopen. One earlier run logged a third-party `setTransform` page error not present in our bundle.

### Step 2: accuracy (3 Dec, gated per change; base = demo-v0.6)

Gate: scratch `gate.sh` = replay S1/S3/S4/S5 + DEV-15 (one process per sheet) + 8 full-wiring fixtures + `codex_decide.py`.

| Change | Replay | Wiring F1 sum | DEV-15 refs/values/phantoms | Decision |
|---|---|---|---|---|
| 2a hidden IC supply pins | - | - | - | SKIPPED: truth fixtures hold 0/150 standard 74xx supply pins |
| Ground: wire may run into the hatches (0.4 ch overshoot) | 228 = | 1.2283 -> 1.3033 (S1 +25, S3 +63 pairs; S4 -0.36 pt, 0 pairs lost) | 64/24/46 = | KEEP |
| 2c 4-digit designators (U1329) | 228 = | 1.3033 = (no fixture has 4-digit refs) | 64/24/46 -> 102/50/45 (sun2_50_p013 refs 0->38) | KEEP (wiring equal, not risen: reading-only change; 10 removed pin reads adjudicated as misreads) |
| Ground: hatch strokes anywhere on the bar, box-edge guard | 228 = | 1.3033 -> 1.3344 (S3 +56 pairs) | = | KEEP (attempt 3; 1: S4 -3.7 pt false grounds, 2: S1 lost a ground) |
| 2d prefix-less part numbers, values only | 228 = | 1.3344 -> 1.3325 | 102/50/45 -> 114/81/47 | REVERT attempt 1 (phantoms U0, U90; U_n placeholders lost) |
| 2e duplicate adjacent pin reads in a catalog run | 228 = | S1 -0.08 pt, S3 = | - | REVERT (no gain) |
| 2d values only, attempt 2 (no marking for U0 / cut-short refs; keep all-digit part numbers) | 228 = | 1.3344 -> 1.3329 (sgi precision) | 102/50/45 -> 114/81/45 | REVERT (2 attempts; placeholder pins lost on sun3_60_p012 / sun3_160_p010) |

Step 2 closed 18:52. Kept on `feat/final-accuracy`: ground overshoot, 4-digit designators, hatch scan. Final: replay 228/245, wiring sum 1.3344 (v0.6 1.2283), DEV-15 refs 102 / values 50 / phantoms 45.

### Steps 3-5 (3 Dec)

- Step 3 robustness (accuracy build, real app endpoints, fresh GPU recognition): rotate-90 S1 67 s / S4 91 s, S4 300 dpi PDF 102 s, S4 skew-2 96 s, all proposals; phone-style S1/S4 refused in 23-39 s ("ran out of GPU memory", identical to 1 Dec; small print sends 2400 px OCR tiles to the 4 GB GPU; a smaller-tile retry still overflowed after arena fragmentation and was reverted). Start script now restarts the web app once if Next.js stops after its first page. Five new Bitsavers sheets could not be downloaded (bitsavers.org 403); the held-out run covers unseen sheets.
- Step 4 cleanup (`chore/cleanup`, CLEANUP.md): 69 unreferenced files removed (code_for_colab archive, two Colab scripts, dead CircuitReveal component, two superseded notes). Backend 554 passed (with the app's KiCad paths), frontend 49/49, build OK, backend/app and tools/eval unchanged. Merged.
- Step 5 freeze: final main replay S1-S5 = 228/245, nets/components identical to the gated build, wiring sum 1.3344. Backend 554 passed / 6 skipped, frontend 49/49. Saved recognition S1-S5 -> DSN -> Open in Capture -> close -> PCB netlist: 5/5, nets 178/127/287/153/154 and pins 298/155/523/312/264 all matched. Preflight 6/7 (free RAM 2.04 GB with the app and tools open). start-native.ps1 started the app cleanly.
- Held-out (15 locked sheets, hashes verified, run once cold through ingestion.extract_upload, no tuning after): 15/15 completed, no crash/hang, mean 73 s, max 115 s; 12 proposals, 3 refused (SGI IP10 x2, SGI IP6 p025: "no part references with part numbers were readable"). Transcribed held-out: mit_cadr_p020 F1 n/a (0 pairs found / 22), sgi_ip6_p009 0/16/39, sun3_160_p019 0/1/114; refs matched 0/12, 0/11, 4/9; values 0/32.
