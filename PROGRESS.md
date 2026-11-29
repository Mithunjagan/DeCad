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
