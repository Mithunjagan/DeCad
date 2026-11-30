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

1. **Attach the judge’s sheet.** Show the recognition stage, elapsed time and provisional counts. Budget about two minutes for a clean sheet. The four fresh CUDA rehearsals took 109–144 s through the review proposal.
2. **Review circuit → Compare source → Show ICs.** Hover an IC to show the source crop and its observed pins. Make a source-supported correction in **Fix on sheet** or **Components** and save.
3. Select **OrCAD · exact pins + wires**, confirm the review, and click **Generate & verify OrCAD .DSN**. Show the readback counts and any symbol or footprint notices.
4. Click **Open in OrCAD Capture**. Expand the design, open **SCHEMATIC1 → PAGE1**, then use **Zoom All**.
5. Save any Capture edits you want included, close the Capture process you opened, and click **Generate netlist** in DeCad. Show the match to the reviewed circuit if verification passes. Filter by a reference or pin and download `pstxnet.dat` or KiCad XML. Disclose any footprint notices before discussing PCB layout.

## Numbers to say aloud

- The fresh CUDA soak on four clear sheets scored **228/245 exact pin checkpoints**, **102/117 annotated parts**, and **99/102 exact values among matched parts**. Sample 2 has counts for selected part types and lacks reference-level truth.
- The clear-sheet measures describe recognition against annotated checkpoints. Export verification compares every exported connection to the specific saved review. An accurate export can preserve an error in that review.
- Low-resolution sheets, blur, angled photos and cropped connectors need particular care. S4 at 300 dpi scored **44/72** checkpoints. A later 200 dpi scanned-PDF run scored **22/72** and introduced **5–7 false parts** across two runs. A blurred 300 dpi run scored **0/72**.

## If a step stalls or fails

- **Recognition is slow or refuses the file.** “This input needs a clearer view or more time. I’ll show the review and export steps from the saved recognition for another sheet.” Use **Load saved recognition**, choose the saved JSON and matching source, then **Open review**. For a sideways sheet, close the review and choose **Rotate 90° and re-run** on the upload. Both tested sideways sheets recovered their clean-sheet checkpoint scores after rotation.
- **Capture or the PCB check fails.** “The export check flagged this step. Here is the exact warning and the review it used.” Show the warning. Use the preflight-verified fallback if available, and identify it as a separate sheet.

[Demo walkthrough](DEMO.md) · [Overnight validation](evidence/overnight-codex/REPORT.md)
