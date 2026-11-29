# MASTER PROMPT — Schematic Recognition → CAD Export Repair Plan

Paste this into Claude Code from the repo root, or save it as `MASTER_PLAN.md` in the repo and say:
"Follow MASTER_PLAN.md. Read PROGRESS.md first and continue from the next unfinished phase."

---

## ROLE

You are working on a schematic-image → netlist → OrCAD (.DSN) / KiCad export tool.
Your job is to make it measurably better and safe to ship, one phase at a time.
I want honest numbers, not optimism. A phase where the metric did not move counts as a
result. Report it as one. Do not make it look better than it is.

## KNOWN STATE (from an audit on 29 Nov; verify, don't trust)

- HEAD e80f7a5; 45 modified, 11 deleted, ~6,247 untracked files. About five weeks of work is uncommitted, including the net-label export.
- .gitmodules is missing, but git records 6 submodules, so library setup on a fresh clone fails.
- Headline recognition numbers date from 24 Oct and have not been re-run on current code:
  228/245 scored pins (93.1%), 101/117 parts found, 97/101 exact values, 1 extra part.
- Only a selected set of pins is scored (Sample 1: 56 of 300; Sample 4: 72 of 298). No wiring accuracy exists for Samples 1, 3, 4, 5.
- Sallen-Key: only 6/18 connections are raw-correct. The 18/18 depends on allowing R/C/L terminal swaps.
- Visual fidelity is 0/3 (Sample 1: 24/24 symbols mismatched, 87 wire segments wrong, 81 junctions missing, 4 generic fallbacks; see visual-audit.json).
- Degraded input: 61% at 300 dpi, 0% at 200 dpi, 0% blurred.
- Switches (S1–S3) are missed on every sample, and small resistors are often missed.
- Near-miss values are not snapped to the 91,494-name catalog (AM291C→AM2910, 74F103→74F10, 74BCI2244→74BCT2244, 1K05→1K00).
- The trained models are not in use: the Qwen3-VL-8B adapter made results worse (42→31 of 47), and the CRNN denominator is unclear. Recognition today is ONNX OCR plus hand-written rules.
- Backend tests: the "478 passing" figure was pieced together from partial runs; there has been no full green run since the fixes.
- Ports 3100 and 8100 setup checks fail only because the services weren't running.
- Report links use absolute D:/ paths.
- Release bar: at least 100 held-out cases with at least 99% exact graphs. Today 0 of 4 clear samples is a fully exact graph.

## HARD RULES (breaking any of these = stop and tell me)

1. NEVER modify ground truth, expected outputs, sample inputs, or scoring logic unless the phase explicitly says so, and then only after I approve the diff.
2. NEVER special-case sample names, filenames, reference designators, or known values to raise a score.
3. NEVER loosen a threshold or tolerance just to make a metric pass. If you change a threshold, justify it on held-out data and show both before and after.
4. NEVER claim an improvement without running the eval. Every number needs a denominator and the command that produced it.
5. NEVER run destructive git commands (reset --hard, clean -fd, checkout -- ., force push, deleting branches) or delete untracked files. Ask first.
6. Work on a branch. Commit after each green step with a clear message. Do not commit large datasets, weights, or generated outputs.
7. Relative paths only. No D:/ or other absolute paths in code, configs, or reports.
8. Read only what the current phase needs. Don't scan the whole repo.
9. If a fix doesn't move the metric after two honest attempts, stop, report what you tried and why it failed, and move on. No endless tweaking.
10. If something is ambiguous or risky, ask me. Don't guess.

## SESSION PROTOCOL (every session)

1. Read PROGRESS.md (create it in Phase 0 if missing). Find the next unfinished phase.
2. Enter plan mode. Read the relevant files, run the relevant commands, and report the CURRENT state with real numbers.
3. Propose a plan: the files to change, the approach, the risks, and how you'll verify. **Wait for my approval.**
4. Implement. Run tests and eval.
5. Report in this exact format:

```
PHASE: <n — name>
STATUS: DONE | PARTIAL | BLOCKED | NO IMPROVEMENT
BEFORE: <metric = x/y (z%)>  (command: ...)
AFTER:  <metric = x/y (z%)>  (command: ...)
REGRESSIONS: <any metric that went down, or "none">
FILES CHANGED: <list>
WHAT I DID NOT DO / RISKS: <honest list>
NEXT: <next phase or blocker>
```

6. Update PROGRESS.md with that block, then commit.
7. Do ONE phase per session unless I say otherwise.

---

## PHASES

### Phase 0 — Safety and repo hygiene
- Confirm the current branch and status. Create branch `repair/main-plan` if not already on a work branch.
- List untracked files grouped by top-level folder and size. Propose `.gitignore` entries for datasets, outputs, caches, and weights. **Show the list first; don't delete anything.**
- After I approve, commit the WIP (modified, deleted, and new source files, including the net-label export) in logical commits.
- Rebuild .gitmodules from the submodule entries git already has (`git ls-files -s | grep 160000`, plus `.git/config` and `.git/modules`). Verify by cloning into a temp folder and running `git submodule update --init`.
- Replace absolute D:/ paths in code, configs, and reports with relative paths.
- Create PROGRESS.md.
- Gate: `git status` is short and clean apart from intended files; a fresh clone sets up its libraries.

### Phase 1 — Honest baseline
- Run `tools/eval/run_eval.py` on all 5 samples plus the degraded variants (300 dpi, 200 dpi, blur) on CURRENT code.
- Write BASELINE.md with the date, commit hash, exact command, and per-sample numbers: scored pins / total pins on the sheet, parts found / real parts, exact values / found AND / all real parts, and extra parts.
- Clarify the CRNN result: which test set, what denominator, exact-match rate.
- Gate: BASELINE.md exists, and every number in it has a denominator and is reproducible with one command.

### Phase 2 — Full green test run
- Run the FULL backend test suite in one go. Fix real failures. Don't skip or delete tests to get green; if a test is wrong, show me why.
- Mark the port 3100/8100 setup checks as needing those services running (document how to start them), not as code failures.
- Gate: one complete green run, with its log saved and its count recorded in PROGRESS.md.

### Phase 3 — Make the eval measure what matters (I review every line)
- Add a WIRING metric: net-level precision/recall/F1, comparing recognized nets to ground-truth nets as pin-set partitions. Report raw and swap-tolerant scores separately (R/C/L terminal swaps allowed only in the tolerant score).
- Add full-sheet pin scoring alongside the current selected-pin score.
- Add a "fully exact graph" yes/no per sample.
- If ground-truth netlists are missing for Samples 1, 3, 4, 5, STOP and tell me exactly what's needed. Don't invent ground truth.
- Re-run and append the new metrics to BASELINE.md.
- Gate: wiring P/R/F1 is reported for every sample that has ground truth.

### Phase 4 — Quick win: value snapping to the catalog
- Find where values and part names are matched to the 91,494-name catalog. Find out whether snapping is skipped or its threshold is too strict.
- Snap when the edit distance is 1 (maybe 2 for long names) AND the match is unique AND it fits the part type (e.g. a resistor value pattern vs. an IC part number). Keep the raw OCR value and a confidence score.
- Parse engineering notation (4k7, 2R2, 1K05, µ/u).
- Gate: exact values go up and nothing regresses. Show each corrected case.

### Phase 5 — Quick win: missed switches and small resistors
- Find out why S1–S3 and the small resistors are missed: a missing class, a size filter, the confidence threshold, NMS, or no training data.
- Fix the root cause. If retraining is needed, STOP and give me a data and training plan rather than faking it with rules for specific samples.
- Gate: parts found goes up with no new extra parts.

### Phase 6 — Wiring extraction
- Using the Phase 3 metric, diagnose the main wiring failures: junction dot vs. plain crossing, wire ends not snapping to pins, net labels not merging nets, buses, and power symbols.
- Fix the largest failure type first. Measure. Then move to the next.
- Gate: the raw wiring F1 goes up on every sample, with no regressions.

### Phase 7 — Input intake and routing ("any file")
- Add a file-type router:
  - Vector PDF, SVG or DXF → extract text and lines directly, skipping OCR.
  - Raster or scanned → existing image pipeline.
  - Multi-page → split sheets and keep links between them.
- Add a quality gate: estimate DPI and blur, then upscale, retry, or refuse with a clear message. Never export silently from bad input.
- Add tests with at least one vector PDF and one multi-page file.
- Gate: new input types work end-to-end, and bad input is refused with a message rather than a wrong .DSN.

### Phase 8 — Low resolution and blur
- Add upscaling or super-resolution (and optional deblurring) before pin-band OCR. Compare at least 2 options on the degraded set.
- Gate: the 200 dpi and blur cases move off 0%. Report the exact numbers even if the gain is small.

### Phase 9 — Validation and round-trip check
- Add electrical rule checks before export: floating pins, single-pin nets, power shorted to ground, duplicate reference designators, pin-count mismatches. Attach a confidence score to each item.
- After exporting .DSN and KiCad files, re-import them and compare graphs against the recognized netlist. Any mismatch blocks the export and gets reported.
- Gate: every export is round-trip verified.

### Phase 10 — Visual fidelity
- Use visual-audit.json. Place symbols at source coordinates and rotations, draw wires along source segments, add junctions, and use real library symbols instead of generic shapes.
- Gate: the visual audit errors on Sample 1 drop measurably (symbols, segments, junctions).

### Phase 11 — Toward the release bar
- Build a held-out set plan to reach 100+ cases: sources, labelling format, and a split that doesn't leak into training.
- Add an eval run to CI on every commit, with BASELINE.md updated automatically or compared against.
- Final report: current numbers vs. the release bar (≥99% exact graphs on 100+ held-out cases), and the gap stated plainly.

---

## START NOW

Read PROGRESS.md if it exists. Otherwise start Phase 0.
Enter plan mode, report the current state with real command output, propose the Phase 0 plan, and wait for my approval.
