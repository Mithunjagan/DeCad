# ACCURACY_SPRINT.md: maximum accuracy before the code freeze (2 Dec, 12:00 IST)

Both agents read this whole file first, then PROGRESS.md and COORDINATION_CODEX.md.
Claude Code = "CLAUDE". Codex = "CODEX".

## 1. Situation (measured, 1 Dec)

The competition: judges hand us ANY schematic, live. We must recognize it, export an OrCAD DSN, generate the
netlist in Capture and show it. The netlist IS the result, so **full-sheet wiring is the #1 metric.**

| Sheet | Full-sheet wiring F1 (demo-v0.5) |
|---|---|
| Sample 4 (our own sample) | 38.8% |
| sun2_50_p007 (unseen) | 8.45% |
| sgi_iris_ip2_p004 (unseen) | 3.87% |
| mit_cadr_p060, osborne_occ2_p012, sun3_160_p010 (unseen) | 0% |

Other facts:
- Checkpoint pin labels on S1–S5: 93%. Parts 92%, values 89%. Export to OrCAD is 100% faithful to the reviewed graph.
- Blind test (15 unseen dev sheets): refs 43%, values 22%, pin labels 64% on same-style sheets. Speckled scans read 0 refs.
- Known causes: narrow part-number regex (PART_RE), non-"U+digits" designators (location codes 1A29/K1A9,
  letter-grid UB25, 4-digit U1329 truncated), speckle noise, off-by-one pin numbers, nets not joined
  (net labels / buses / off-page connectors), phantom/merged parts unflagged.
- Pins and labels are often right while wiring is near zero, so **net JOINING is the biggest single lever.**

## 2. Rules (both agents, no exceptions)

1. **GLOBAL fixes only**, based on universal schematic conventions (net labels join pins; bus notation
   D[0:15], A<1..23>, D0-D15; off-page connectors; junction dots vs crossings; pin numbers beside leads;
   reference designator formats). Never tune to one sheet. No sheet names, refs or values in code.
2. **Validation set for EVERY kept change.** Report a per-sheet table; **no sheet may get worse:**
   - S1/S3/S4/S5 replay: pins ≥ 54/63/69/42; parts/values not lower; false parts not higher.
   - Full-sheet wiring F1 on ALL truth fixtures in tools/eval/ground_truth/ (Sample 4, sun2_50_p007,
     sgi_iris_ip2_p004, mit_cadr_p060, osborne_occ2_p012, sun3_160_p010, plus any added).
   - DEV crop scores on the 15 dev sheets (refs, values, pins, phantoms) per sheet.
   - Full backend suite green; frontend tests green if UI touched.
   A change that helps one source and hurts another is REJECTED.
3. **HELD-OUT set is sacred:** 15 new Bitsavers sheets (CODEX prepares them). Nobody runs recognition on them or
   looks at their results until the FINAL TEST. Never tune on them.
4. **Copyright:** Bitsavers images never go into git or the repo. Netlist-only fixtures are fine.
5. **Machine:** 7.3 GB RAM. ONE heavy job at a time (OCR, recognition, test suite, Capture), always via
   D:\DeCad-main\fix-digital-runs\run_when_idle.sh or an equivalent idle check. Close every Capture you open.
   No browsers. If RAM < 1.5 GB, wait.
6. **Git:** each agent works on its own branch/worktree. No reset/rebase/force/branch deletion. Never move
   demo tags. Don't merge into repair/main-plan (the merge happens in Phase 4).
7. **No external services:** Gemini/vision fallback stays OFF. Nothing leaves the machine.
8. **Credits:** no polling chatter. Start long jobs, record command + log path, continue other light work.
   Short reports. Write progress to PROGRESS.md (and COORDINATION_CODEX.md for cross-agent notes)
   after every step, so work survives context compaction or a limit hit.
9. **Honesty:** every number has a denominator and a command. If something didn't improve, say so and revert.

## 3. Ownership (no overlap)

- **CLAUDE owns recognition:** backend/app/digital_vision.py, wire_graph.py, ocr_*, catalog matching,
  net building. Branch: its generalisation worktree (wt-gen), from the latest repair/main-plan.
- **CODEX owns measurement, review UI, export and flags:** tools/eval/, frontend/, observed_export/orcad_*,
  a separate post-recognition checks module. Branch: feat/fast-correction.
- Cross-agent requests go in COORDINATION_CODEX.md (dated, short).

## 4. Plan

### Phase 1: Diagnose (CODEX, first, ~45 min)
For Sample 4 and sun2_50_p007, classify every missing or wrong pin pair against the transcriptions into:
(a) same net label not merged, (b) bus member not mapped, (c) off-page connector not linked,
(d) drawn wire not traced or broken, (e) junction/crossing error, (f) wrong pin number,
(g) wrong or missing ref, (h) scorer identity mismatch (same physical pin named differently, e.g. U_n).
Counts + 3 examples each. Confirm (h) isn't inflating misses (fix the scorer if it is). Write the result to
COORDINATION_CODEX.md. CLAUDE may start on obvious net-joining work meanwhile, but reads this before
committing.

### Phase 2: Wiring (CLAUDE, top priority, until it stops improving)
Fix the largest categories from Phase 1 with global rules, most likely in this order:
1. Net-label merging: all pins whose wires end at the same label text are one net (normalize case,
   ~, -, overbars, trailing '-' active-low markers consistently).
2. Bus expansion: parse bus names (D[0:15], A<1..23>, D0-D15, PA[13]:2-style taps) and map each
   bus-entry label to its member net.
3. Off-page connectors and hierarchical flags: same name = same net within the sheet.
4. Wire tracing: broken lines in scans (gap healing with limits), junction dot vs plain crossing,
   wires ending on text vs pins.
5. Pin-to-wire attachment: nearest lead end on the correct side; reject attachments to title-block or
   note text.
Gate per rule 2. Target: Sample 4 full wiring ≥ 70%, and every unseen fixture clearly above its baseline.

### Phase 3: Reading (CLAUDE, after wiring gains flatten)
1. PART_RE: real part-number shapes (F/S/AS/ALS/LS/HC/HCT/ACT/FCT families with or without 74/54,
   PAL/GAL like P20L8/16L8/22V10, PROM/EPROM/RAM like 27S29/27512/2816/4256/2148/6264, interface like
   1488/1489A/4066/7406, resistor packs/SIMMs). Confirm against the catalog where possible. Stop accepting
   mangled pure-digit tokens as IC values.
2. Designators: never truncate 4-digit refs; keep letter-grid refs (UB25); accept location refs
   (1A29, K1A9, E27, 2B04).
3. Speckled scans: detect speckle and despeckle (small-blob removal/median) before OCR, only on those sheets.
4. Pin numbers: off-by-one rows, digits merged with neighbouring text.
5. Passives: keep decimal points (2.2K), read small R/C refs.

### Phase 2/3 support (CODEX, in parallel)
1. Flags (post-recognition module, shown first in review): R/C/D pins other than 1/2; a ref owning more pins
   than its package; a part overlapping another IC body; a net label seen once; single-pin nets; refusal
   text that wrongly blames resolution.
2. Edit-reduction tools, driven by the Phase 1 categories: "merge all pins with this net label",
   "apply bus pattern D0…D15 to these pins in order", "accept the OCR labels along this IC side",
   "copy the pin map from an identical IC". Re-measure scripted edits (target ≥ 50% fewer) and human
   seconds (3 s per action).
3. Held-out prep: choose 15 NEW Bitsavers schematic pages from ≥ 6 systems (none of the 15 dev; no
   mechanical drawings or parts lists). Full-netlist transcribe 3 of them. Don't run recognition on them.
4. Add more truth fixtures for the validation set if time allows (Sample 1, Sample 3), so wiring on
   our own samples is measured on 3 sheets, not 1.

### Phase 4: Merge + final exam (2 Dec, 08:00–12:00; whichever agent is free first, the other verifies)
1. Merge CLAUDE's branch, then CODEX's into repair/main-plan (normal merges, keep both sides).
2. Full gate (rule 2) + export-fidelity audit (100% nets/pins) + live soak on S1/S3/S4/S5 +
   saved-recognition check.
3. FINAL TEST: run the 15 held-out sheets cold ONCE. Report refs/values/pins (crop-scored) and full
   wiring F1 on the 3 transcribed held-out sheets, next to the demo-v0.5 baseline.
4. Tag demo-v0.6. Update DEMO.md + JUDGE_CHEATSHEET.md with the honest final numbers.
5. Code freeze at 12:00 IST on 2 Dec. After that: bug fixes only, no features.

## 5. Report format (every kept change)

```
CHANGE: <one line>   BRANCH/COMMIT: <...>
WIRING F1 (full): S4 a→b | sun2_p007 a→b | sgi a→b | cadr a→b | osborne a→b | sun3_160 a→b
REPLAY: S1/S3/S4/S5 pins, parts, values, false (before → after)
DEV: refs / values / pins / phantoms (before → after, per sheet if any sheet dropped)
SUITE: passed/skipped   KEPT | REVERTED (why)
```

## 6. Stop conditions
- 23:30 IST tonight: both write a HANDOFF in PROGRESS.md (state, what's kept, what's next) and stop heavy
  jobs unless the user says to continue overnight.
- Any rule-2 regression that can't be fixed within 2 attempts: revert and move to the next item.
