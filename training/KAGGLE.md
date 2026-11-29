# Kaggle training for Schematic2SDN

**Real-only policy:** no AI-generated circuits/images, synthetic augmentation,
pseudo-labels or fabricated values in new training. Use reviewed original data.
The separate OCR run has completed; see [its results](REAL_DATA_RUN_20261021.md).
The Qwen adapter workflow below still requires reviewed matched circuit pairs.

**2026-10-21 source review: the existing AMSnet bundle is not ready for training.**
AMS_0 has target values `V1=5V` and `NMOS W=1u L=1u` unsupported by the visible
image text (`VG`, `+0.1 V`). Its review flag has been reset to `required`, and
the prepared dataset is marked not training-ready. The old ZIP predates this
finding; do not train it by bypassing the review gate. Repair/review the labels
and build a new bundle. See [dataset and model choices](DATASETS_AND_MODELS.md).

Train **Qwen/Qwen2.5-VL-7B-Instruct with QLoRA**, using the original Hugging Face
base weights. The GGUF files are inference artifacts; do not upload them for
training. This trains a vision-language adapter, not the separate CRNN OCR model.
No finite dataset or training run can guarantee 100% accuracy on arbitrary input.

## 1. Fix the training data first

The supplied prepared AMSnet dataset has 729 records: 593 train, 72 validation,
64 test. Its component reference prefixes are M, V, I, R, C and L; there are no
annotated U/IC references. This is a useful analog pilot, **not evidence of named
digital IC coverage**. Its existing review flags do not establish image fidelity.
Check that values/models in the JSON are actually visible in each source image.

For your goal, collect correctly paired schematic images and exact source netlists:

1. Start with native KiCad/OrCAD schematics whose component values, package
   variants and **physical pin numbers** are known. Use your own or licensed data.
2. Cover logic, memory, op-amps, power ICs, MCUs, connectors and discrete devices;
   include rotated/mirrored symbols, multi-unit parts, power pins, buses, junctions
   and crossings. Choose exact package variants using source EDA data/datasheets.
3. Export images and ground-truth JSON. Confirm every annotated item against the
   image and the source netlist. Never use the app's unchecked output as truth.
   Unreadable/absent values must not acquire fabricated defaults.
4. Put related sheets and real captures of the same circuit in the same
   `group`. Keep document families in separate train/validation/test splits;
   hold out some device families to assess generalization to unfamiliar ICs.
   Matching group IDs are checked automatically; incorrect group labels are not.
5. Aim initially for hundreds of diverse source circuits and thousands of reviewed
   regions; these are collection goals, not a sufficient-data or accuracy guarantee.
   Regions must retain visible physical pins and explicit boundary ports. Do not
   label invisible off-crop wires or randomly crop a full-sheet target.
6. Retain real blurry scans plus clean originals. Use actual captures from different
   conditions. Keep difficult real examples in validation and test. Generated
   scan/blur/noise variants are excluded from training under the current policy.

Prepared dataset layout (UTF-8 JSONL, one record per line):

```text
my_dataset/
  train.jsonl
  validation.jsonl
  test.jsonl
  images/<image files>
```

Each record needs `sample_id`, `group`, `image` (relative POSIX path),
`image_sha256`, `circuit`, `netlist_equivalence_verified: true` and
`image_source_review: "verified"`. Set these flags only after actually checking.
`circuit.components` contains `{ref, value, library, footprint}`;
`circuit.nets` contains `{name, nodes: [{ref, pin}]}`. Pins are strings containing
physical pin identifiers, not guessed input/output sequence numbers. Unknown
library/footprint fields are null, never an arbitrary compatible-looking part.
Use the existing records as **format examples**, not as authoritative IC labels.
All component refs must be unique; pins must not appear in multiple nets.

## 2. Prepare the private input bundle

The ready bundle is `training/Schematic2SDN_kaggle_20261021.zip`. It includes the
current analog dataset, source scripts, a notebook and the existing PEFT adapter
for comparison. It excludes .env files, runtime state, production OCR weights,
GGUF weights and credentials. Dataset licensing/permission must be checked by the
uploader; keep the Kaggle dataset private.

To rebuild with your reviewed IC dataset, from the repository root:

```powershell
python training/kaggle_tools.py bundle --dataset D:/path/to/my_dataset --output training/Schematic2SDN_kaggle_IC_v1.zip
```

Use a new output filename for each bundle. No existing model is overwritten.
The manifest verifies file integrity, not annotation correctness.

## 3. Create the Kaggle notebook

1. Sign in to Kaggle. Create a **private dataset**, upload the ZIP and finish
   creating the dataset. Do not make your schematics public by accident.
2. Create a notebook. Use its notebook import/upload option to import
   `training/Train_Schematic2SDN_Kaggle.ipynb` from this computer.
3. Under **Add Input**, attach the private dataset you created.
4. In notebook settings, enable **Internet** to fetch original Hugging Face
   weights and packages. Enable a **GPU** accelerator. Choices and quotas depend
   on your account; use the actual hardware check in the notebook.
5. Run the cells in order. Keep Kaggle's installed CUDA torch/torchvision pair.
   If packages were already imported before installing dependencies, restart the
   notebook session and rerun. If an import fails, retain the error rather than
   repeatedly upgrading torch/CUDA.

## 4. Run the included cells in order

1. Locate/extract the input and verify every manifest hash.
2. Install the bounded training dependencies. Record GPU, package and driver
   versions. The trainer uses **one GPU**; two T4s do not pool their RAM here.
3. Audit all split hashes, IDs and groups. Review images against their targets.
   The default data gate stops because the supplied set lacks U/IC examples.
   Supply reviewed IC data. Set `ALLOW_ANALOG_ONLY_PILOT=True` only for an analog
   workflow experiment, with no claimed improvement in IC recognition.
4. Run the CPU processor preflight for **all** images/targets. Targets longer
   than the configured context are rejected, not silently truncated. Dense full
   sheets usually need correctly annotated smaller regions or a separately
   validated larger-resolution/context profile. Inspect text legibility too:
   passing a token limit does not prove tiny pin numbers survive resizing.
5. Evaluate the supplied adapter on **every validation image** as the baseline.
   This is adapter evaluation using the training prompt, not desktop app accuracy.
   If all requests fail, fix the error before training.
6. Run the one-step GPU memory smoke test. For the same output directory/profile,
   start with **one epoch**, a new rank-16/alpha-32 adapter, batch size 1,
   accumulation 8 and the existing learning rate 2e-4. Change one setting per
   experiment. The trainer keeps the vision encoder frozen.
7. Evaluate the new adapter on the same validation images. Inspect failures and
   the per-sample regression report. A lower training loss alone is insufficient.
   The measured gate requires no metric reductions and at least one improvement.
8. Use validation for selecting data/settings. Once a candidate is selected, run
   the optional final cell to compare both adapters on the **full untouched test
   split**. Repeatedly tuning against this set turns it into validation; reserve
   another unseen set if you do that.
9. Download the candidate ZIP from notebook outputs. Use Kaggle **Save Version**
   and verify successful completion and retained output files. Interactive
   `/kaggle/working` files are not a backup. A new session/run starts training
   afresh; this launcher has no resume-from-checkpoint argument.

T4 profile: `7b-t4`, FP16, at least 13 GiB initially free, 384 image tokens,
3072 total tokens. BF16-capable profile: `7b`, at least 12 GiB initially free,
512 image tokens, 3072 total tokens. Both require the notebook's real GPU smoke
test; those memory thresholds alone do not prove a full run will fit. If it runs
out of memory, stop and inspect the report. Switching to 3B would require a
different base model/adapter and is not continuation of the supplied 7B adapter.

## 5. Measure and integrate carefully

Native KiCad review candidates can be exported with `training/native_pairs.py`.
Supply the source directory, its license, attribution URL and KiCad CLI path.
The exporter preserves native physical pin identifiers, checks the serialized
target against the XML graph, and skips hierarchical roots and child sheets.
It creates `candidates.jsonl` with visual review **required**, not train/test
splits. Check hidden fields, excluded parts, text overlap and scan coverage
before approving a pair. Related boards must remain in the same split.

The reports include per-image components (ref/value/library), physical pin
presence, connected pin pairs and ground-aware net partitions. Exact graph rate
is `100 * exact_graph_matches / samples`; failed predictions count against it.
It excludes package/footprint correctness, non-ground net labels, geometry and
native export. A component-only percentage is not whole-circuit accuracy.

Keep returned weights in a **new candidate directory**. Compare the current app
and candidate on all original samples, degraded variants and a growing unseen
IC corpus. Require no losses in exact parts, values or physical pin connections,
and no increase in false parts or false connections, for each checked sample.
The notebook's adapter-only gate cannot establish this desktop requirement.
Check package pin mappings, named nets, OCR, wire/junction tracing and native EDA
exports separately before selecting the candidate. Do not overwrite
`checkpoints/schematic-ocr/model.onnx` or replace the working GGUF/adapter files.

The app's current OCR/geometry path must actually invoke an improved VLM before
VLM training can affect those outputs. The desktop now supports multiple detail
images; the bounded adapter server currently accepts one image. Multi-view
serving/prompt alignment and GGUF export are separate integration work, not
completed by this notebook.

The existing trainer saves the final epoch adapter rather than selecting the
best validation checkpoint automatically. Start with one epoch. Try additional
epochs in separate runs only when validation and per-sample comparisons justify
them. Correcting data and resolving wiring/pinout failures usually matters more
than maximizing epochs or adapter rank.

Official references: [Kaggle notebooks](https://www.kaggle.com/docs/notebooks),
[Qwen base model](https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct),
[PEFT quantization/QLoRA](https://huggingface.co/docs/peft/developer_guides/quantization).
