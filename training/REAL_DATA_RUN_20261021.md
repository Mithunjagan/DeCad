# Real-only training, 21 October 2026

This run uses original scanned pixels, lossless crops and existing human labels.
It uses no generated images, augmentation, AI labels or teacher predictions.
Normal resizing for the OCR input is the only model preprocessing. The existing
baseline was fine-tuned; its previous pretraining history was not erased.

## Latest completed run: original document labels, 3,000 steps

[Kaggle version 4](https://www.kaggle.com/code/mithunkumarjagan/schematic2sdn-real-ocr-training-20261021)
completed actual CRNN optimizer training, validation-only threshold selection,
held-out testing and ONNX export. It does not train Qwen or generate native DSN files.
The saved run reports `COMPLETE`; the candidate ZIP was downloaded and its
11,462,448-byte size and SHA256 were verified:
`a38fe1d55d47b7615825c5102918c8d6b8ad463692f92c12c0ac47eb6f3f9322`.

This stricter run contains 4,483 crops: **3,567 training / 382 validation / 534 test**.
Training uses 3,260 original Digitize-HCD annotations and 307 crops labeled by text
objects in original, upstream Git-verified schematic PDFs. The two training PDFs
come from [Miniature-CM4-Cluster](https://github.com/will127534/Miniature-CM4-Cluster).
Four original PDFs from [pl_test_pcb](https://github.com/sdp8483/pl_test_pcb) supply
92 held-out test crops from a different project. Original MIT licenses are retained.
Related project sheets stay in the same split.

All 407 proposed PDF crops were visually compared with their original text by the
assistant. Eight clipped or contaminated crops were excluded, leaving 399; exact
source labels were never rewritten. The prior run's 47 printed training crops
were excluded because their original author-label provenance was not established.
Its 26 reviewed printed evaluation cases remain evaluation only. Most handwriting
labels rely on the dataset authors' annotation; our 24-crop check is a spot check.
Writer and circuit-family independence for handwriting is not established.

The standalone fine-tuned reader loses some baseline-correct validation cases,
so it is not a safe unconditional replacement. Validation alone selected fallback
thresholds: baseline confidence below 0.9 and candidate confidence at least 0.95.
The frozen rule was then tested; test data were not used to tune thresholds.

| Held-out protocol | Baseline exact | Fallback exact | Lost correct cases |
| --- | ---: | ---: | ---: |
| Kaggle confidence rule; locally reproduced ONNX | 94/534 (17.6%) | 202/534 (37.8%) | 0 |
| Existing app scopes: quantities and 74-series headers | 94/534 (17.6%) | 183/534 (34.3%) | 0 |

The unrestricted diagnostic includes 19 gains in other original printed text;
those are deliberately rejected by the current app scope. The two protocols must
not be conflated. All 89 scoped gains are handwritten quantity crops; scoped
printed readings stay at 25/107. The digital schematic pipeline currently requests
fallback only for part headers, so handwriting crop gains alone do not establish
an improvement in that pipeline. The scoped rule also changes nine already incorrect readings
to different incorrect strings; the unrestricted rule does so for 15. Zero lost
correct cases is not equivalent to every proposed correction being correct.
Every baseline, candidate and ensemble decoded string agrees
between Kaggle PyTorch and local CPU ONNX on all 534 cases. These are **OCR crop
metrics, not full-circuit, IC coverage, pin connectivity or DSN accuracy**.

Candidate weights: `../checkpoints/candidates/real-ocr-documents-20261021/`.
Evidence: `../evidence/kaggle-20261021/document-ocr-reproducible-test.json`,
`document-ocr-parity-comparison.json`, and `visible-run-status.json`.
Application regression results are stored in `document-ocr-app-gate/`; passing
crop evaluation alone does not activate the candidate. Fresh serialized CUDA
evaluation of S1-S5, S4-scan300, S4-scan200 and S4-blur300 passed the strict gate:
all eight complete component/net graphs are identical to the accepted baseline,
and no checked fact regressed. This establishes preservation on those cases,
not improvement in digital circuit recognition. Since no digital pipeline gain
was measured, the candidate remains an opt-in evaluation artifact. Production
weights and the default reader remain unchanged.

After training, Kaggle reports 0.55 GPU hours used, 0 hours reserved and **29.45
hours remaining**. This is the measured account snapshot in
`gpu-quota-after-training.json`, not an estimate of future availability.

For repeat runs, `Train_Real_OCR_Kaggle.ipynb` uses private dataset version 2's
single `real-ocr-input.bin` archive, verifies its hash and extracts to local
working storage. This avoids scanning/copying thousands of expanded input files.
The local setup revision was compiled, not submitted as another GPU job;
completed Kaggle version 4 retains the actually executed source and output.

## Earlier 1,000-step run (historical comparison)

## Data actually trained

- Digitize-HCD v1: 1,277 real handwritten circuit images and original author text
  annotations, CC BY 4.0. [Original dataset](https://data.mendeley.com/datasets/rngcz5wtv8/1).
  The published archive SHA256 was verified before cropping.
- 4,058 representable original handwriting labels were retained. Another 7,878
  labels were excluded because the current alphabet cannot preserve their exact
  characters/case. Units were never silently transliterated.
- 73 visually reviewed real printed part crops were added: 47 training, 11
  validation and 15 test. One known incorrect existing annotation was excluded.
- Total: 4,131 crops; 3,307 train / 382 validation / 442 test. Groups are disjoint
  by original image hash. Writer and circuit-family independence is not established.
  Printed replay includes S1/S3 in training, so those sheets cannot establish
  unseen-circuit generalization. Only a handwriting spot check was performed by us;
  remaining handwriting labels use original author ground truth.

Provenance and exclusions: `real_ocr_digitize_v1/audit.json` and
`../evidence/kaggle-20261021/real-data-audit.json`.

## Completed GPU run and measured result

The private Kaggle notebook completed 1,000 CUDA training steps on a Tesla T4.
The owned session was stopped after downloading the candidate to conserve quota.
Weights are in `../checkpoints/candidates/real-ocr-20261021/`.
The protected production `checkpoints/schematic-ocr/model.onnx` was not replaced.

The standalone candidate lost some previously correct validation readings and was
rejected as a replacement. A confidence fallback was selected using validation
only: consult the candidate when baseline minimum character confidence is below
0.6, and accept it only at confidence at least 0.95.

On 442 held-out real crops, this rule improved exact text matches from 84/442
(19.0%) to 108/442 (24.4%), with 24 gains and zero lost correct cases. This is
OCR crop accuracy, not full-circuit or netlist accuracy. A later output-scope guard
retained those same counts, while rejecting unsupported pin/net-label predictions.
The test split was not used to tune the thresholds. Low absolute performance means
more alphabet coverage and real data are still needed.

## App activation status

The first global fallback experiment changed unverified wiring and added an
invalid physical-pin reading. It is rejected even though the older partial
ground-truth counter reported no losses. The candidate is not enabled by default.
Scoped evaluation permits fallback only for printed 74-series part headers;
references, physical pin numbers and net labels retain the primary reader.
The regression gate now supports `--require-identical-graphs` to catch changes
outside the partial ground truth. Results are recorded under
`../evidence/kaggle-20261021/ocr-after-scoped/`.

The scoped comparison exposed an existing order-dependent label ambiguity on S4:
`U28.4` can receive `INST1` or `INSI1` from the same OCR tokens and pin readings.
The existing `strip_label_options(['INS1'], vocab)` returns those alternatives
in different orders with `PYTHONHASHSEED=0` versus `10`. The caller takes the
first alternative. This was not evidence that the new model improved the wire.
A separate deterministic family ordering and narrowly corroborated row-index
correction now resolve the ambiguity. Fresh, serialized CUDA checks on S1-S5 and
three S4 scan variants preserve all previously checked facts. Seven complete
graphs remain identical; S4 changes only `U15.1: PRA1 -> PRAD7` and
`U28.4: INSI1 -> INST7`, both verified against the original image. The supplemental
two-pin source review is evaluation evidence, not new training labels. See
`../evidence/kaggle-20261021/wiring-review.json`. No default fallback manifest
has been installed; this accepted wiring fix uses the original production weights.

No new Qwen adapter training or verified native DSN/netlist accuracy improvement
has been established by this OCR run.

## Additional sources collected for review, not trained

- 39 native schematics from [Open Schematics](https://huggingface.co/datasets/bshada/open-schematics),
  with 18 original license files found. Requests were rate limited before the
  intended 100 candidates. Every source still needs original-license and real-design
  provenance review; an aggregate dataset license does not replace project licenses.
- Six Seeed native design pairs: 301 components and 1,541 physical pins. Hierarchical
  pages were excluded. Image/target review remains required.
- The OmniSch public sample archive contains five board folders, not the full
  advertised corpus. Original design licenses still require review. Generated and
  degraded renderer variants are excluded from training.
- CGHD v13 is fully downloaded (3,844,311,275 bytes) and its published checksum
  verified. Its 2,837 XML files include component boxes and some original text
  transcriptions; only 12 ASC circuit files are present. It still needs paired
  task review and was not used in either completed training run. Original source
  README instructions were read as documentation; downloaded code was not executed.
  XML inspection finds 84,876 text boxes: 60,410 exact transcriptions fit the
  current alphabet, 18,518 do not, and 5,948 lack transcription. All original image
  paths resolve inside the archive. These are annotation counts, not reviewed
  training crops or evidence of named-IC physical pin coverage; see
  `../evidence/kaggle-20261021/cghd-annotation-review.json`.
- OrCAD/KiCad catalogs are reference data only. A catalog of IC names is neither
  an image dataset nor verified package pin maps. No proprietary OLB binaries were
  uploaded as training data.
- SchGen is excluded because its designs were AI generated. Existing AMSnet pairs
  are blocked pending image/annotation review; a parser cannot self-approve them.

## Repeat a bounded OCR run

Use a new output directory; the trainer refuses to overwrite an existing one:

```sh
python training/train_real_ocr.py --dataset training/real_ocr_documents_final_20261021 --baseline checkpoints/schematic-ocr --output checkpoints/candidates/NEW-REAL-RUN --steps 3000 --defer-test
```

The trainer requires CUDA, verifies crop hashes and disjoint source groups, and
rejects generated data and pseudo-labels. It creates a candidate only. Evaluate
exact text matches, lost correct cases and full-sheet graphs before activation.

Reproduce the completed candidate's frozen CPU ONNX crop evaluation:

```sh
python training/evaluate_real_ocr.py --dataset training/real_ocr_documents_final_20261021 --baseline checkpoints/schematic-ocr/model.onnx --routing checkpoints/candidates/real-ocr-documents-20261021/routing-app-test.json --output evidence/real-ocr-recheck.json
```

This reads the saved thresholds and does not tune them against test data.
Use `--scope-policy confidence_only` only to reproduce the unrestricted Kaggle
diagnostic. It does not enable that policy in the application.
