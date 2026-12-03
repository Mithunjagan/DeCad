# Demo day — 4 Dec 2026

Final tag: **`demo-v0.7.7`** (= `demo-v0.7` + recognition animation, automatic upright for sideways sheets, static welcome canvas, OrCAD welcome page, DeCad icon opens the desktop window with editable KiCad) (`repair/main-plan`). Safe fallback: **`demo-v0.6`**, then `demo-v0.5`.

## 1. Before the judges arrive (10 min)

1. Close ChatGPT, Codex, extra browsers and Teams (the 4 GB GPU and 7.3 GB RAM are shared).
2. Log in to Cadence/OrCAD once: open Capture from the Start menu, complete the login, then close it.
   Before login, Capture opens a window but never loads a design.
3. Start DeCad: double-click the DeCad icon (opens the DeCad desktop window with the editable KiCad editor docked in the centre; set `DECAD_BROWSER=1` for the browser window), or from the repository root:
   ```powershell
   powershell -ExecutionPolicy Bypass -File start-native.ps1
   ```
   The first start of the day can stop once on a Next.js upgrade notice; the script restarts the web app
   automatically. If the window still does not load, run the same command again.
4. Preflight (expect 7/7; "Free RAM > 3 GB" fails only while other apps are open):
   ```powershell
   powershell -ExecutionPolicy Bypass -File tools\demo_preflight.ps1
   ```

## 2. Demo flow

Upload a schematic image or PDF → review (parts, values, pins; **V** Nets, **C** Connect, **X** Split) → pick the target at the bottom of the review: **OrCAD · exact pins + wires** reproduces the paper layout (parts at their measured positions, wires drawn); **KiCad project** (the default) writes the parts and nets into the docked KiCad editor at their positions on the paper (net labels plus wires where a clear route exists) →
**Open in Capture** (close Capture afterwards) → **Create Netlist** (verified against the reviewed graph).
Details and talking points: [JUDGE_CHEATSHEET.md](JUDGE_CHEATSHEET.md), [DEMO.md](DEMO.md).

Inputs that work: clean scans, 300 dpi PDFs, rotated pages (turned upright automatically; portrait uploads take about twice as long), slight skew.
Known limitation: **phone photos are refused** on this laptop ("ran out of GPU memory"): use a scan or PDF.

## 3. Backup plan

| Problem | Do this |
|---|---|
| Recognition slow, refused or wrong | **Load saved recognition** → pick `evidence/demo-day/S<n>/recognized.json` and `samples/orcad/Sample <n>.jpg.jpeg` → **Open review**. All 5 samples are saved there (local only: `evidence/` run folders are git-ignored; copies in the session scratch `v07/gate`) and were exported, opened in Capture and netlisted 5/5 on the final build. |
| Capture does not open the design | Check the Cadence login (step 1.2); close any Capture window and click **Open in Capture** again. |
| Netlist step fails once | Click **Create Netlist** again (one transient failure in 11 runs on 3 Dec, passed on retry). |
| The new build misbehaves | `git checkout demo-v0.6` (or `demo-v0.5`), restart with `start-native.ps1`. |

## 4. Measured numbers (3 Dec)

Replay 228/245 pins; wiring F1 sum 1.3344 (1 Dec: 1.0414); export 100% (5/5 samples in Capture); held-out 15/15 no crash, 12 proposals, 3 clear refusals, unseen-sheet wiring F1 0. See the final table in [JUDGE_CHEATSHEET.md](JUDGE_CHEATSHEET.md#numbers-to-say-aloud) and PROGRESS.md "Final day".

The Next.js development overlay (its "1 Insight" upgrade bubble) is hidden; upgrade Next.js after the demo, not before.
