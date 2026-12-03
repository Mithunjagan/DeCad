# Cleanup — 3 Dec 2026 (branch `chore/cleanup`)

Method: every tracked source/doc file outside training data, evidence, ground truth, samples, models,
catalogs and `tools/eval` was searched for by file name and module stem across all tracked text files
(imports, scripts, tests, docs, configs) and across the scratch gate tooling and `fix-digital-runs`.
Only files with zero references were considered. Files that may be loaded by a constructed name, parked
features and dependency/provenance tools were kept even with zero references.

| Deleted | Reason |
|---|---|
| `code_for_colab/` (63 files) | Archived Colab training bundle (a copy of backend/training code); referenced by nothing. Recoverable from git history. |
| `tools/build_colab_bundle.py` | Only builds `code_for_colab/`. |
| `tools/evaluate_models.py` | Colab model comparison script; referenced by nothing (its copy lived in `code_for_colab/`). |
| `frontend/app/CircuitReveal.js` | React component never imported. |
| `MORNING_REPORT.md` | 30 Nov status report, superseded by PROGRESS.md / HANDOFF.md. |
| `UPDATE_NOTES.md` | 18 Oct product-update note, superseded by README / DEMO.md. |

Kept although unreferenced by name: `backend/app/orcad_footprints.tcl` (Tcl assets are run by name),
`backend/app/capture_autoload/decad_open_design.tcl` (parked Capture autoload, needs user approval to wire),
`backend/runtime-python-packages.txt` (dependency record), `tools/build_component_index.py` (catalog provenance),
`tools/build_readme_tour.py` (README media provenance), `TEAMMATE_GUIDE.txt`, `frontend/UI_STUDIO.md`.
