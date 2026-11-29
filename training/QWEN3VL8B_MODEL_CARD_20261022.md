# Qwen3-VL-8B real OCR adapter

Base: `Qwen/Qwen3-VL-8B-Instruct`, pinned revision
`0c351dd01ed87e9c1b53cbc748cba10e6187ff3b`.

This base led the project's nine-region comparison: 7/7 exact requested markings
against the source-reviewed reference (6/7 against the original mistaken marking),
42/47 checked physical-pin labels, and 9/9 parseable JSON responses. Eighteen
additional pin claims remain unverified. The comparison supplies the crop and
target reference; it does not establish arbitrary-input or whole-netlist accuracy.

## Training scope

The separate rank-8 language adapter is trained on exact original-author text
from real CGHD/Digitize-HCD photographs/scans and original verified schematic PDF
text. Source attributions and licenses accompany the data. No AI images, generated
labels, image augmentation, or benchmark answer labels are trained. The base and
vision encoder remain frozen. This is **literal text transcription fine-tuning**;
it is not a newly trained full-netlist reconstruction model.

The dataset has 1,200 training crops. Each optimizer update presents four original
crops. For the urgent run, validation and test use 32 cases each selected by a
fixed sample-ID hash independent of their labels. The report records actual
updates; a planned step count must not be presented as completed training. Source
groups remain separate, but circuit-family independence is not established for
all handwriting sources.

Validation selects the checkpoint and confidence-routing rule before held-out
evaluation. Lost previously correct readings are reported individually. A low
training loss is not an accuracy percentage. Production OCR weights and the
existing circuit adapter are preserved.

## Artifacts and execution

The training notebook is `Train_Real_Qwen3VL8B_Urgent_Kaggle.ipynb`; its exact
runtime is `train_qwen3vl8b_ocr.py`. The Kaggle output contains the selected PEFT
adapter, last adapter, training log, validation selection, held-out predictions,
and a separate source-image schematic check. Download verification and the final
release decision are recorded under `../evidence/kaggle-20261022/`.

A PEFT adapter requires its matching 8B base; it cannot be attached to the existing
Qwen2.5-VL-7B GGUF model. The tested runtime uses two Kaggle T4 GPUs, NF4 language
weights and an unquantized FP32 vision encoder. Local-laptop deployment has not
been validated. The existing application is not automatically switched to this
adapter. The final training and evaluation report determines whether any measured
improvement can be claimed.

## Final decision

100 of 150 planned updates completed before the time guard; checkpoint 50 was selected. Real text test: base 22/32, raw adapter 23/32 (two gains, one loss), frozen routing 22/32 (no changes). Source-reviewed schematic pin check: base 42/47, adapter 31/47, eleven losses and zero gains. Both match 7/7 requested markings after the documented S1-U43 reference correction. **Rejected for activation. Full-netlist training has not happened, and the requested general reconstruction model has not been delivered.**

See `../checkpoints/candidates/qwen3vl8b-real-ocr-20261022/README_RESULT.md` and `../evidence/kaggle-20261022/qwen3vl8b-final-decision.json`. Downloaded archive SHA256: `820545de25a589cfd95f95fc4d8a749e38483258feb2a3e4c26df3e6b7993bb7`.
