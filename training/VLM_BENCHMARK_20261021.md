# Real VLM pilot, 21 October 2026

This is an actual CUDA inference benchmark, not a new training run or application
deployment. Production OCR and circuit adapters remain unchanged.

[Private Kaggle notebook](https://www.kaggle.com/code/mithunkumarjagan/schematic2sdn-real-vlm-benchmark-20261021)
version 1 runs Qwen3.5-4B and Qwen2.5-VL-7B-Instruct base models sequentially.
Each uses a pinned Hugging Face revision, four-bit NF4 weights, FP16 computation,
an explicit CUDA device and eager attention. The existing Qwen2.5 adapter is not
part of this comparison. Actual runtime versions and peak memory are recorded.

Nine original schematic regions cover the five supplied scans and a separate
Seeed Wio hardware design, whose CC BY-SA source license is preserved. The Seeed
images are native exports of the original human hardware design, not AI designs.
No generated circuit, augmentation or model-created label is used for training.

This pilot supplies each component reference and requested physical pin numbers.
It measures conditional reading of part markings and visible net labels; it does
not measure blind component detection, wire reconstruction across an entire
sheet, handwritten circuitry, native DSN export or complete netlist accuracy.
An additional independent handwriting benchmark remains necessary.

Only **seven part markings and 47 pin/net labels** are scored. The last glyph of
the S4 U31 marking is ambiguous and excluded from part scoring; the existing
interpreted device ground truth is unchanged. The low-resolution S2 reference is
not independently readable and that case remains an unscored diagnostic. Other
labels were visually compared with original crops by the assistant. Native pin
targets were also checked against their source XML; KiCad's top-level `/` path
prefix is absent from the printed net names. Unnamed intermediate nets are not
invented. This visual review is not represented as human annotation.

The uploaded input contains no answer keys. Targets stay on the PC in
`../evidence/kaggle-20261021/vlm-pilot-targets.json`; predictions are never fed back
as training labels. Failed and missing cases remain in the scored denominator.
Strict output parsing and numeric pin keys prevent accepting explanatory prose
or silently renumbering a predicted pin. Extra unverified pin claims are counted.

The model benchmark has a 1,800-second budget, per-case generation is bounded,
and Kaggle terminates the session after 2,400 seconds including setup. These limits
bound resource use; they do not imply that both models will finish all cases.
Do not call a partial run an accuracy winner.

`Benchmark_Real_VLM_Kaggle.ipynb` is the executed notebook source.
`benchmark_vlm.py` contains the local reusable runtime. The exact uploaded
runtime snapshot is preserved as `vlm-pilot-executed-runtime.py` in the evidence
folder, since local parser fixes may subsequently differ. `score_vlm_benchmark.py`
scores returned JSON against the held-local answers. Results and submission
status are saved under `../evidence/kaggle-20261021/`.

## Runtime findings

Version 1 completed both base models. Qwen3.5 returned some correct component
markings and requested pin labels, but confused vertical net text and physical
pin associations. Its U11 reply duplicated pin keys; strict local revalidation
rejects that response. Qwen2.5 produced malformed repetitive output throughout.
These observations do not establish that the newer architecture is superior:
the Qwen2.5 runtime needs validation before a useful comparison.

The attempted version 2 excludes the vision encoder from quantization and keeps
it in FP32. The post-load assertion caught that `visual` alone did not exclude
`model.visual.blocks.*`. No image cases were evaluated under that configuration.
The corrected version 3 uses the full module path and verifies exclusion before
loading weights, then checks the loaded encoder and generation scores. Language
linear layers remain NF4; the output head is also excluded from quantization.
It stops repeating unusable inference if a model's first two outputs fail.
Original input images, references, requested pins and prompts remain unchanged.

Completed version 1's full printed report is preserved from authenticated Kaggle
stdout under `vlm-v1/`, together with its log hash. The CLI parsed a version suffix
but ignored it when requesting outputs; explicit SDK version-label output returned
404. This report is not represented as a downloaded/checksummed output ZIP.

## Separate native export check

The accepted S4 recognizer output was exported through Capture's native database,
reopened, and scored against the existing partial source ground truth. The first
export attempt returned an error after saving; a diagnostic retry succeeded with
six writer/dump process calls returning zero. No production exporter code changed.

The reopened DSN retains 64/72 annotated pin matches and both supplemental fixes:
U15.1 = PRAD7 and U28.4 = INST7. Native PCB netlist generation returns zero errors.
Generated symbols, corrected/dropped invalid recognized pins and remaining source
mismatches are explicitly retained in the report; export success is not full
recognition correctness. No VLM predictions were applied to this DSN. See
`../evidence/kaggle-20261021/current-S4-native-diagnostics/source-comparison.json`
and `pcb-netlist-verification.json` in that folder.

## More original native data

Four additional MIT hardware design pairs were prepared locally: a 12AU7
amplifier, Raccoon automotive interfaces, a Raspberry Pi CM4 card and a triple-555
board. Together they contain 179 components and 916 physical pin connections.
All four now have upstream Git blob identity evidence. The CM4 dataset copy
differed from the original only in line endings; the original CRLF bytes were
downloaded at the pinned tree and independently verified before re-export.

The CM4 import exposed valid mixed-case references such as `Module1`, which the
application's uppercase reference schema rejected. The native-data converter now
uses a bijective uppercase reference mapping, retains original aliases, and
rejects case collisions. Values (including unit case), physical pin numbers,
original source files and production recognizer behavior remain unchanged.
Six converter tests pass, including physical-node preservation and case-collision
rejection. The CM4 conversion now succeeds. Detailed annotation review and
independent train/validation/test preparation still remain; these files are not
self-approved for training. Evidence is in `additional-native-review-summary.json`
and `cm4-original-native-identity.json` under the evidence folder.
