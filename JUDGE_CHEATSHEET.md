# DeCad live demo

## Startup and preflight

1. Check Task Manager. Wait for other recognition, OCR, uvicorn or Capture work to finish. Close unneeded browser tabs to free RAM. Keep one demo workspace and one saved S4 fallback project.
2. From the repository root in PowerShell, run the setup check and launcher, then preflight. Open the workbench on `localhost:3100`.

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\tools\check_setup.ps1
   powershell -ExecutionPolicy Bypass -File .\start-native.ps1
   powershell -ExecutionPolicy Bypass -File .\tools\demo_preflight.ps1
   ```

3. Look for both services, NVIDIA, KiCad, idle OCR, over 3 GB free RAM and the licensed Capture read. Confirm the installed `ORCAD_ROOT` and keep `VISION_FALLBACK_API_KEY=` blank for the local demo.

## Demo order

1. **Attach the unseen sheet.** Show recognition progress. Treat returned values, refs and nets as a draft.
2. **Fix on sheet.** Press **N** for the next flag and read its reason. Check the source. **Enter** accepts a flag, **Delete** removes a confirmed false part or pin, and **Ctrl+Z** undoes an edit.
3. **Make a quick correction.** In **Components**, select parts and use **Set selected values**, or edit a ref and press **Enter** to carry its pins. On the sheet, **R** fills a pin sequence between two clicked pins on an IC side. **B** lets you drag a box around a missed IC, then click its wire ends and confirm the pin numbers and nets. Press **V** for **Nets**. Check the ranked wiring flags, then merge two nets by clicking them in sequence or merge pins by the printed label.
4. **Save and verify.** Choose **OrCAD · exact pins + wires**. If routing fails, show the warning and use **OrCAD Capture · net labels** for a checked pin-to-net export. Show the number of pin assignments Capture read back and identify any review still pending.
5. **Show Capture and close it.** Open **SCHEMATIC1 → PAGE1** and use **Zoom All**. Close every Capture window opened for the demo. Click **Generate netlist** in DeCad and show the matching counts if verification passes.

## Numbers to say aloud

Final build `demo-v0.7` (3 Dec):
- **Netlist accuracy (full-sheet wiring F1, sum over 8 hand-transcribed sheets): 1.0414 (1 Dec) → 1.3344 (+28%).** Sample 1 .339 → .437, Sample 3 .191 → .278, Sample 4 .388 → .496. The gain comes from recognizing ground symbols, off-page stubs and bus members as shared nets.
- **Unseen development sheets: references read 64 → 102, values 24 → 50**, with phantom parts 46 → 45.
- Pin checkpoints held at **228/245**. Export to OrCAD is **100% faithful**: 785/785 nets and 1,397/1,397 pins matched in the Capture DSN readback and PCB netlist; all 5 samples opened in Capture and netlisted.
- **Held-out test (15 never-seen Bitsavers sheets, run once, cold, no tuning afterwards):** 15/15 completed with no crash or hang (mean 73 s, max 115 s); 12 returned proposals, 3 were refused with a readable message. On the 3 hand-transcribed held-out sheets wiring F1 is 0 and refs matched 4/32 (all on the Sun sheet with 4-digit references). Unseen styles still need the review step: be explicit about that.

- The fresh CUDA soak on four clear sheets scored **228/245 exact pin checkpoints**, **102/117 annotated parts**, and **99/102 exact values among matched parts**. Sample 2 has counts for selected part types and lacks reference-level truth.
- The clear-sheet measures describe recognition against annotated checkpoints. Export verification compares every exported connection to the specific saved review. An accurate export can preserve an error in that review.
- Low-resolution sheets, blur, angled photos and cropped connectors need particular care. S4 at 300 dpi scored **44/72** checkpoints. A later 200 dpi scanned-PDF run scored **22/72** and introduced **5–7 false parts** across two runs. A blurred 300 dpi run scored **0/72**.

## If a step stalls or fails

- **Recognition is slow or refuses the file.** “The reader could not match the sheet’s references and part numbers in the time available. I’ll show the review and export steps on a saved rehearsal sheet.” Use **Load saved recognition**, choose the saved JSON and matching source, then **Open review**. For a sideways sheet, close the review and choose **Rotate 90° and re-run** on the upload. Both tested sideways sheets recovered their clean-sheet checkpoint scores after rotation.
- **Capture or the PCB check fails.** “The export check flagged this step. Here is the exact warning and the review it used.” Show the warning. Use the preflight-verified fallback if available, and identify it as a separate sheet.

[Demo walkthrough](DEMO.md) · [Overnight validation](evidence/overnight-codex/REPORT.md)
