# DeCad — Runbook to Demo Day (4 Dec 2026)
Use this if Claude chat is unavailable. Copy it to the repo root (`D:\DeCad-main\Jrk_DeCad\Schematic2SDN\RUNBOOK.md`) so both agents can read it.

---
## 0. Golden rules (never break)
- Never edit ground truth, scoring, or sample files.
- No `git reset / rebase / --force / branch delete`. Never move demo tags (demo-v0.5 = safe fallback).
- Bitsavers images never go into git. `backend\.env` never committed. Gemini/vision fallback stays OFF.
- One heavy job at a time. Keep **2.5 GB+ RAM free** (close browsers, ChatGPT, Codex app when Claude runs heavy jobs).
- Close OrCAD Capture after every "Open in Capture".
- **New feature is kept ONLY if the gate passes.** Otherwise ship what's safe.

---
## 1. Timeline
| When | Claude Code | Codex | You |
|---|---|---|---|
| **Tue 1 Dec, now → limit ends** | WIP commit, write `WIRING_V2_PLAN.md`, start synthetic generator | Wire-editing UI (Prompt A) | Prep Colab (Drive folder `decad-wiring`, T4 runtime) |
| **Tue night** | (limit out) | After UI is done → Wiring v2 (Prompt B) | Test the wire-edit UI (Section 3) |
| **Wed 2 Dec 04:30** | Limit resets → Prompt C | Continue / idle | Train model on Colab when told (Section 4) |
| **Wed 2 Dec 23:00** | **Decision:** Wiring v2 passes gate → keep; else drop it | | |
| **Thu 3 Dec 08:00–12:00** | Merge + final test + tag + push (Prompt D) | Idle (Codex app closed) | Watch |
| **Thu 3 Dec 12:00** | **CODE FREEZE** | | |
| **Thu 3 Dec afternoon** | — | — | Rehearse (Section 5) |
| **Fri 4 Dec** | — | — | Demo (Section 6) |

---
## 2. Prompts

### Prompt A — Codex: wire-editing UI (give now)
```
On feat/fast-correction, add wire editing to the review UI's Nets view (press V):
1. Click pin A, then pin B → "Connect" (merges their nets).
2. Click a net segment or pin → "Disconnect pin from net" / "Split net here".
3. Rename a net (for net labels).
4. Highlight a net on hover across the image overlay; show low-confidence pins in orange.
5. Edits flow into the existing correction store so Open in Capture and Create Netlist use them; add an export test proving it (edit → DSN → pstswp netlist contains the change).
6. Shortcuts: C = connect, X = split, Esc = cancel. Undo/redo.
Don't touch recognition files (digital_vision.py, wire_graph.py, ocr_*, catalog). Run the full frontend and backend suites, commit, and report in 10 lines.
```

### Prompt B — Codex: continue Wiring v2 (after Prompt A is done and committed)
```
Read WIRING_V2_PLAN.md in the repo root. Continue Wiring v2 exactly from its "next" section, in a separate worktree on branch feat/wiring-v2 (don't disturb feat/fast-correction).
Priorities: (1) finish the synthetic generator (tools/synth_wiring/) and produce the training tiles; (2) the Colab notebook train_colab.ipynb + exact step-by-step Colab instructions for me (what to upload to Drive, which cells, where to put the .onnx); (3) backend/app/wiring_v2.py graph builder behind flag S2SDN_WIRING_V2=1 (default OFF).
Update the plan's status section and commit every ~30 min. Rules: never edit ground truth/scoring, no destructive git, no Bitsavers images in git, keep 2.5 GB RAM free, one heavy job at a time. Don't wait for approval; stop only for the Colab handoff to me. Report in 10 lines.
```

### Prompt C — Claude Code: resume (Wed 2 Dec after 04:30)
```
Limit has reset. Read WIRING_V2_PLAN.md and the latest commits on feat/wiring-v2 (Codex may have continued it). Continue from the "next" section:
1. If the trained ONNX model is in place, wire it into backend/app/wiring_v2.py (tiled CUDA inference → wire/junction/pin-end masks → skeleton → graph: dot or T = connected, crossing without dot = pass-through, wire ends attach to pins; reuse existing net-label/off-page/supply merging and DSU).
2. Validate: synthetic test net F1, then S1/S3/S4 full wiring F1, DEV 15, replay gate. Table: v1 vs v2 per sheet.
3. Keep only if the usual gate passes (replay holds, wiring sum rises, DEV doesn't fall, no fixture drops >1.0 F1 point or 3 pin pairs). If mixed, try a global confidence-based fallback. No per-sheet tuning.
4. Then error-bucket attack on S1/S3/S4 wiring (pin not read / wrong pin / false merge at crossing / missed junction / broken trace / label not matched / bus / other), biggest bucket first, until two in a row give < +1 F1 point.
5. If time remains: designators, despeckle, fix-1 (values only).
Decision deadline Wed 23:00: write HANDOFF.md with final tables and "KEEP v2" or "DROP v2". Don't wait for approval between steps.
```

### Prompt D — Merge, final test, freeze (Thu 3 Dec 08:00; give to whichever agent has credits)
```
Final merge into repair/main-plan. No reset/rebase/force; never move existing demo tags.
1. Merge Claude's branch (feat/generalise, including feat/wiring-v2 only if HANDOFF.md says KEEP), then Codex's feat/fast-correction.
2. Full gate: replay pins ≥ 228/245, parts/values/false-parts not worse than demo-v0.5; full backend + frontend suites; export audit (nets/pins 100% faithful); live soak; saved-recognition check 100%.
3. FINAL TEST: run the 15 held-out sheets cold ONCE + the 3 held-out wiring fixtures. Report the numbers; do not tune anything after seeing them.
4. If a branch breaks the gate and can't be fixed in 1 hour, leave it out and ship without it.
5. Tag demo-v0.6, then: git push mithun repair/main-plan --tags
6. Run tools\eval\demo_preflight.ps1 (must be 7/7). Update DEMO.md and JUDGE_CHEATSHEET.md with final numbers. Code freeze after this.
Report a 10-line summary with the final table.
```

### Prompt E — Quick status check (any time, either agent)
```
Status in 10 lines max: what's done, what's running, last gate table, what's next, any blocker needing me. Don't start new work just to answer.
```

### Prompt F — If an agent is stuck or a gate fails twice
```
Stop this approach. Revert the failed change (git revert or discard uncommitted work — no reset/force), write what failed and why in HANDOFF.md, and move to the next item in the plan.
```

---
## 3. Test the wire-edit UI (Tue night, ~15 min)
1. Open sample S4 → review → press **V** (Nets view).
2. Connect two pins (C), split a net (X), rename a net, undo/redo.
3. Open in Capture → check the wire appears/changes → **close Capture**.
4. Tools → Create Netlist → check the change is in the netlist.
5. Time yourself: fix S4 wiring as far as you can in 3 min. Tell Codex any bug (one prompt, list all bugs).

---
## 4. Colab training (when the agent gives you instructions)
1. Upload what it says into Drive → `decad-wiring`.
2. Runtime → Change runtime type → **T4 GPU**. Run cells in order.
3. Known fixes: `np.trapz` → `np.trapezoid`; ONNX export must use **opset 18**; Drive mount error → move the local folder away, then mount again; add `exist_ok=True` to makedirs.
4. Keep the tab open (phone is fine) for 2–3 h. Download the `.onnx` to the path the agent gave.
5. Tell the agent: "Model is at <path>. Continue."

---
## 5. Rehearsal (Thu 3 Dec afternoon)
- Run each of the 5 samples end-to-end: upload → recognize → quick-fix queue → Nets view wire fixes → Open in Capture → close Capture → Create Netlist → show netlist. Target **< 5 min per sheet**.
- Try 2–3 unseen sheets from Bitsavers to practise fixing.
- Learn JUDGE_CHEATSHEET.md. Your one-liner: *"AI reads ~90%, every uncertain item is flagged, the engineer verifies, and the exported netlist is 100% exact."*
- Slides/pitch done by tonight.

---
## 6. Demo day (Fri 4 Dec)
1. Restart the laptop. Close every other app (browsers, ChatGPT, Codex, Claude).
2. Run `tools\eval\demo_preflight.ps1` → must be **7/7**.
3. Start backend (8100) and frontend (3100).
4. Saved recognitions of the 5 samples ready as backup (load instantly if live recognition is slow).
5. After every Open in Capture → close Capture before the next sheet.
6. If something breaks: switch to the backup saved recognition; worst case check out the **demo-v0.6** (or **demo-v0.5**) tag in a separate worktree — never reset.

---
## 7. If credits run out everywhere
Stop adding features. Whatever is on repair/main-plan with the latest passing tag is the demo. Spend the time on rehearsal — that's worth more than one more fix.
