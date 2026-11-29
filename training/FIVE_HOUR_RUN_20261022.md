# Five-hour improvement run

Started 2026-10-21 19:52:16 UTC; deadline 2026-10-22 00:52:16 UTC
(22 October 06:22:16 IST). Updates below distinguish accepted application
changes from inactive model candidates. No universal accuracy is established.

## Accepted recognition changes

* Split pin digits fused into adjacent signal labels: fresh OCR on all eight
  original/degraded cases preserves every previously correct annotated fact.
  S4 gains U31.19=ADDA7 and U31.1=PRAD4, from 64 to 66 of 72 annotated pins.
  The other seven component/net graphs are identical.
* Generic literal IC captions: five additional original component references
  recovered across ten real native designs (55 to 60 of 480 references).
  Three added values are exact; two contain O/0 errors. All pin/net graphs
  remain identical. The original eight graphs remain identical too.
* Read-only local reference catalog: 91,494 distinct names from installed KiCad
  and OrCAD metadata, with physical pin facts where available. This is library
  reference knowledge, not model training or coverage of all existing ICs.
  A narrowly guarded caption spelling integration is under evaluation.

Evidence: `../evidence/kaggle-20261022/split-pin-candidate/`,
`native-caption-candidate/`, `caption-original-gate/`, and
`native-catalog-spelling/` in that evidence directory.

## Real-data training completed; candidates inactive

Original-author text labels and original real images only. No generated images,
augmentation, pseudo-labels or VLM-generated labels were used. Underlying circuit
family independence is not established for all handwriting sources. Crop scores
are not full schematic/netlist scores.

* CRNN: 6,000 optimizer updates on 15,637 real training crops, validation 1,215,
  held-out test 1,692. Frozen application-scope routing improves exact test
  readings 230 to 283, 53 gains and zero lost-correct readings. Desktop ONNX
  predictions agree with Kaggle Torch predictions on all 1,692 test cases.
  Unrestricted routing loses a correct case and is rejected. Application-level
  benefit of the new scoped candidate is not yet established.
* Qwen3.5-4B OCR LoRA: 300 optimizer updates, 1,200 training crops, validation
  96 and test 96. Frozen routing improves exact test readings 65 to 74 but loses
  one previously correct word; it therefore fails the no-regression criterion
  and remains inactive. Raw candidate test score is 79/96, also not a safe
  replacement. This is literal text transcription training, not full-netlist
  training.
* Separate nine-region schematic check of that Qwen adapter: 6/7 requested
  markings and 25/47 annotated physical pin labels, versus the smaller base's
  3/7 and 18/47. Eight of nine outputs follow the JSON protocol. Regions and
  component references were supplied; blind detection, full graph correctness,
  and arbitrary-input performance have not been established.

Candidate artifacts are under `../checkpoints/candidates/real-ocr-cghd-20261022/`
and `../checkpoints/candidates/qwen35-real-ocr-20261022/`. Production OCR weights
remain protected and unchanged.

## Resource limits and further evaluation

At 21:31 UTC Kaggle reports 6,777 seconds used of 21,600 allowed, with no reserved
time after the completed training job. This live API limit is six hours, despite
the earlier UI's weekly allowance. A bounded comparison of pinned Qwen3.5-9B
and Qwen3-VL-8B has now been submitted on the same nine real regions, with labels
held locally and no production activation. One owned Kaggle GPU job at a time.

Full native CAD recovery remains incomplete: no complete graph among the ten
new designs has been recovered exactly. The five industrial examples contain
only partial manually checked targets, so their percentages must be labelled
as annotated-part/pin metrics, not whole-app accuracy.

## Accepted final local result and urgent continuation

The user subsequently set a delivery deadline of **22 October 06:58 IST**
(01:28 UTC) and prioritized training a stronger model.

The guarded wider-crop pin repair passed fresh OCR on all eight original/degraded
cases and all ten additional native designs. S4 now has **67/72** annotated pins,
with U31.38=ADDA2 recovered from actual pixels by two readers at two crop widths.
The other seven original graphs and all ten additional native graphs are
identical to their accepted baselines. Catalog spelling correction also passed:
LM317_T0-220 became LM317_TO-220, with no previously correct facts lost.

The saved S4 DSN was independently reopened: **25/30 annotated components,
25 exact checked values, 67/72 annotated pins**. Native PCB netlist generation
passed. The first PST invocation rejected combined command flags; the corrected
invocation uses separate flag/value arguments, and both logs are preserved.
The ready project, preview and native netlists are in
`../deliverables/20261022/Sample4_Improved_Verified/Sample4_Ready_For_Review.zip`.
These pin percentages do not certify the complete source graph. All 69 relevant
application, routing, parser, data-policy and regression tests pass.

The larger-model comparison completed on the same nine real regions:

| Base model | Exact requested markings | Exact checked pin labels | Valid JSON regions |
|---|---:|---:|---:|
| Qwen3.5-9B | 5/7 | 37/47 | 8/9 |
| Qwen3-VL-8B-Instruct | 6/7 | 42/47 | 9/9 |

Both reported 18 additional unverified pin claims. These are requested-component
tests, not blind full-netlist tests. Qwen3-VL-8B is the strongest base tested here.

An urgent **Qwen3-VL-8B LoRA** run was then submitted using the verified real
transcription corpus. The run has 150 planned updates and a strict time bound;
actual completed updates must be read from its final report. Validation and test
subsets contain 32 cases each, chosen by sample-ID hash without consulting labels.
It trains literal text transcription, not full circuit/netlist reconstruction.
The previous uppercase-only expansion experiment was deferred, its code retained
under ignored local state, and the established training code restored unchanged.

The existing local configuration uses Qwen2.5-VL-7B GGUF plus the supplied circuit
adapter. A direct laptop comparison did not return its first region within 100
seconds and was stopped to release local resources. That timeout is **not** an
accuracy result. The larger-model table compares the tested base models, not a
certified head-to-head result against the installed circuit adapter.

## Final model-focused result

User clarified that a reusable general circuit reconstruction model is the deliverable, not exported DSNs. The downloaded 8B LoRA archive passed SHA256 verification. It completed 100 updates (planned 150; time guard), selected step 50. Raw text test 22/32 to 23/32 includes one regression. Separate source-reviewed schematic check regressed 42/47 to 31/47 pins with eleven lost correct readings. Candidate stays inactive. The revised part reference changes legacy 6/7 to 7/7 for both 8B results; all comparison models were rescored consistently and original files retained. Full-netlist fine-tuning was not performed. Universal reconstruction and superiority to the installed adapter are not established. See the model README and final decision.
