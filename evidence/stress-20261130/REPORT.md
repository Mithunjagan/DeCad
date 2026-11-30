# Stress test (D) — 20 unseen images, 30 Nov 2026

Command: `backend/.venv/Scripts/python.exe tools/eval/stress/stress_run.py --cases tools/eval/stress/web --out evidence/stress-20261130`
(+ corrected textbook variants in `tools/eval/stress/web-fixed`). Each file goes through the real upload path (intake + hybrid GPU recognition).
Sources: 14 Wikimedia Commons images (fetched as 1920-px thumbnails, ~115 dpi for full sheets) and 6 generated phone-photo / old-textbook variants.

| Image | What it is | Outcome | Verdict |
|---|---|---|---|
| web01 | OrCAD-style line-interface sheet, colour, 1920 px | refused: no refs+part numbers readable (text a few px) | correct refusal; too low-res |
| web02 | FCC exam figure, numbered callouts | refused: not a schematic (no labels/little wiring) | acceptable |
| web03, web04 | textbook block diagrams (U, R, "remaining circuit") | refused: no refs readable | correct refusal (no designators) |
| web05 | 4000-series oscillator, refs IC1a/IC2/R1/C1 | refused (schema: ref `IC1A` invalid) | **bug**: multi-unit refs reject the whole sheet |
| web06 | stripboard layout (not a schematic) | refused | correct |
| web08 | oscillator comparison (SVG render) | refused: no refs readable | weak spot (analog, small text) |
| web09 | Multisim 74LS151 multiplexer | refused: no refs readable (1090 px) | weak spot (low-res) |
| web12, web16, web17 | photos of chips / bridge rectifiers | refused (not schematic / no refs) | correct |
| web14 | Wurlitzer organ schematic, 1920 px | refused: text a few px | correct refusal; too low-res |
| web18 | TL494 ATX PSU — file is a GIF named .jpg | refused: GIF unsupported | correct, clear message |
| web21 | 555 siren, values only, no designators | refused: no refs readable | weak spot (no refs) |
| phone-web01/14/21 | phone photos of the above | refused: no refs readable | weak spot (photo + low-res source) |
| textbook-web08, -web18 | yellowed, grainy, skewed scans | refused | weak spot |
| textbook-web09 | yellowed scan of the 74LS151 sheet | **recognized 3/9 parts** (R2–R4 10k; missed U1, R1, S1–S3, LED1) | **partial result** — looks plausible, incomplete |
| phone-web02 | photo of the FCC figure | refused: not a schematic | acceptable |

Totals: 20 + 3 corrected = 23 runs, **0 crashes**, 22 refused with a reason, 1 partial recognition. 0 confidently wrong full results.

## Weak spots (what judges can hit)
1. **Anything that is not an OrCAD-style digital sheet with designators + part numbers** (analog/textbook drawings, values without refs) is refused: the hybrid profile has no fallback to the discrete/analog recognizer.
2. **Low resolution**: whole sheets at ~1000–2000 px (text a few px tall) are refused. Bring 300-dpi scans or full-resolution photos.
3. **Multi-unit references (IC1a, U7E)** make the result fail schema validation, so the whole sheet is refused.
4. **Phone photos of large sheets**: cropped/straightened correctly, but recognition reads few parts (photo of S4: 8/30).
5. **Partial results look plausible**: a sheet where only some parts are read is returned for review without a "most of the sheet was not read" warning.

## Proposed fixes (not done — need approval)
- Fallback to the discrete recognizer when hybrid finds no parts (routing change).
- Accept unit-suffixed refs (IC1A -> ref IC1 unit A) instead of failing the schema.
- Coverage warning when recognized parts cover a small share of the drawing's components/ink.
