# Repair progress

Plan: [MASTER_PLAN.md](MASTER_PLAN.md). One phase per session. Branch: `repair/main-plan` (not pushed).

| Phase | Status | Date |
| --- | --- | --- |
| 0 — Safety and repo hygiene | DONE | 2026-11-29 |
| 1 — Honest baseline | next | |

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
