# Morning report — 30 Nov 2026

**I stopped at 00:57.** Claude Code's low-memory reaper killed my OCR queue and said not to restart it unasked. Under your rule, the unfinished determinism check blocks every phase after it. So no recognition code was changed overnight, and nothing was reverted.

## Honest headline numbers (commit `9ff681a`, fresh OCR, all 8 samples)

| | Now | Published 24 Oct |
|---|---|---|
| Clear sheets, scored pins | **204/245 (83.3%)** | 228/245 (93.1%) |
| Clear sheets, parts found | 101/117 (86.3%), 1 extra | same |
| Clear sheets, exact values | 97/101 of found (96.0%); 97/117 of real (82.9%) | same |
| S4-scan300 / scan200 / blur300 pins | 42/72, 0/72, 0/72 | 44, 0, 0 |
| Fully exact graphs | 0 of 2 determinable (S1, S4); S3/S5 ground truth is partial | — |
| Backend tests | 479 passed, 0 failed, 6 skipped (one run, 12.5 min) | — |

**The published 93.1% was measured on uncommitted code** (24 Oct, 03:11). Three commits that same day changed the recognizer before "Publish measured results" (19:50). The reproducible number at the current commit is **204/245**.

## Phases

| Phase | Status | Before → after | Commit |
|---|---|---|---|
| 1 Baseline | DONE | 228/245 published → 204/245 measured; replay of 24 Oct inputs = 204/245 | `4883839` + receipts (this commit) |
| Determinism | PARTIAL → **blocks rest** | S1: 2/2 runs byte-identical. S4 runs 2–3 and S1 run 3 not done. | — |
| 1b Bisect + fix | BLOCKED | worktree ready at `581c236`, not run | — |
| 2 Full test suite | DONE at current code | 479 pass / 0 fail / 6 skip | `9ff681a` (log committed) |
| 4 Value snapping | NOT STARTED (analysis only) | — | — |
| 5 Missed parts | DIAGNOSIS ONLY | — | — |
| 3 Wiring metric | DRAFT, not merged | info only: S3 F1 0.80, S4 0.63, S5 0.87; S1 unmeasurable | `1f89f34` on `proposal/wiring-metric` |

## Reverted

Nothing. No recognition code was changed.

## Surprises and things I'm unsure about

1. **The OCR is byte-identical to 24 Oct on all 8 samples.** The whole 24-pin loss is code that runs after OCR: the replay of the exact 24 Oct inputs gives 204/245. S4 lost 12 pins with identical strip reads.
2. **Likely culprit, not yet proven:** `ef59544` added `catalog_pin_solver.normalize_graph`, `constrain_reads` / `exclusive_strip_labels`, and `wire_graph.recover_unlabelled_trees` to the end of `recognize()`. Its `N_UNCLAIMED_*` nets match S3's U4.14 failure exactly. The bisect should confirm or refute this; I haven't run it.
3. **Phase 4 as specified fixes 0 of the 4 wrong values.** `AM2910` and `74BCT2244` aren't in the catalog. `AM291C` has 3 distance-1 matches, none correct. `74F103` has 9. `1K05` is a valid E96 value. Snapping would either do nothing or snap to a wrong part.
4. **Phase 5: S1's R1 and R3 are real-text misses.** The references are read at 0.99 confidence, but their values were read as `!x00` and `1K0C`. `digital_vision.py` (around line 1814) drops a reference with no value token nearby. Switches have no printed value, so the same rule always drops them. In S3, S4 and S5 the missed references were never produced by OCR at all.
5. **The wiring metric can't measure S1:** all 56 of its checkpoints carry different labels. Full ground-truth netlists are needed; exact requirements are in `tools/eval/WIRING_METRIC_DRAFT.md` on the proposal branch.
6. **The harness kill didn't fully take.** The queue's bash loop survived and started determinism run 3. I stopped it and its workers (my processes only).
7. **I ran the full test suite while available RAM was 1.52 GB.** I judged it not to be an OCR job.
8. I created only one tag (`pre-phase1-finish`). The other phases made no code changes, so they have no tags.

## Decisions you need to make

1. **Restart the OCR work?** It needs memory headroom: close Opera (about 2.6 GB), or start Claude Code with `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1`. Then run `bash D:/DeCad-main/overnight/queue.sh determinism` and `... bisect`, or tell me to.
2. **After the bisect:** restore the 24 Oct pin behaviour even if that means removing parts of `ef59544`/`73d8ddc`, or keep their features and accept a smaller recovery?
3. **Phase 4:** drop catalog snapping (it fixes nothing here), or approve a narrower passive-value parser (`1K0C`/`!x00` → `1K00` beside R references)? That parser could also recover S1's R1 and R3.
4. **Ground truth:** can the original OrCAD designs for Samples 1–5 be exported as netlists? Hand-transcribing about 1,000+ pins is error-prone.
5. **Review `proposal/wiring-metric`.**
6. **Clean-up (I deleted nothing):**
   - worktrees `D:/DeCad-main/bisect-wt` and `D:/DeCad-main/wiring-wt`
   - `D:/DeCad-main/overnight/`
   - `D:/DeCad-main/baseline-start-memory.txt`
   - `D:/DeCad-main/DeCad_Project_Report_2026-11-29.md.bak-abs-links`
   - `evidence/determinism-20261130/` (partial)
