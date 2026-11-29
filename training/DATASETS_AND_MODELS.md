# Data and model choices for schematic-to-netlist recognition

**Current policy: real data only.** No generated training images, augmentation,
AI-created designs or pseudo-labels. See [actual data and training results](REAL_DATA_RUN_20261021.md).

Checked 2026-10-21. No single source covers every possible IC, symbol style,
package variant and complete circuit topology. Combine source EDA designs,
symbol/pin libraries, scanned schematics and handwriting data. A class-labelled
component image alone cannot supervise physical pin-to-net extraction.

## Sources worth inspecting

| Source | What it provides | What must still be done |
| --- | --- | --- |
| [Official KiCad symbols](https://gitlab.com/kicad/libraries/kicad-symbols/) | Symbol definitions and pin metadata for many component families. | Render examples and construct/export actual circuits. These libraries are not a ready image/netlist dataset. Verify exact package variants. |
| [SparkFun source designs](https://github.com/sparkfun/MicroMod_Processor-RP2040) and [Adafruit design-file guide](https://blog.adafruit.com/2021/09/23/new-guide-accessing-and-using-adafruit-pcb-design-files-adafruitlearningsystem-opensource-adafruit/) | Native board schematics, including named ICs; SparkFun's linked example includes Eagle hardware sources. | Export matching schematic images and authoritative nets/pins. Check each project's licence and source format. Avoid assuming a PDF is paired with any nearby netlist. |
| [Microsoft SchGen dataset](https://huggingface.co/datasets/microsoft/SchGen_dataset) | AI-generated design requests and schematic-generation code. | Excluded under the project's real-only training policy. |
| [CGHD official repository](https://github.com/DFKI/cghd) and [Zenodo release](https://zenodo.org/records/10369173) | Handwritten circuits, symbol/text annotations and some segmentation; some examples have ASC netlists. | Check the selected release and actual paired-netlist coverage. Handwriting coverage is not coverage of every named IC. Keep drafters and circuit variants out of both train and test. |
| [Digitize-HCD](https://data.mendeley.com/datasets/rngcz5wtv8/1) | 1,277 handwritten diagrams, component/text annotations and component-port locations. CC BY 4.0. | Useful for handwriting OCR, symbols and terminal localization. Its limited component categories and port annotations do not establish full industrial IC netlist ground truth. |
| [AMSnet 2.0 project](https://amsnet2-0.github.io/AMSNet2.0.github.io/) | Reports 2,686 analog/mixed-signal circuits, schematic images, Spectre netlists and positional data. | Confirm actual release/download access and fidelity. Analog transistor-level circuits do not fill the digital package/IC coverage gap by themselves. |
| [PCBnet official repository](https://github.com/ECNUACRush/PCBnet) | Offers a 300-example demonstration download; describes a larger internal dataset and schematic recognition tasks. | The full internal dataset is not established as available. The README is inconsistent about release status and says licensing remains to be announced. Inspect files and permissions before training. |

Prioritize native EDA exports and validated pin libraries for the dense digital
sheets supplied here; add handwriting datasets for robustness. Use exact source
images, package pins and net partitions as targets. Manufacturer datasheets are
also useful as retrieved reference material for unfamiliar devices, rather than
trying to memorize every part number in model weights. For example, the
[TI SN74F374 documentation](https://www.ti.com/product/SN74F374/part-details/SN74F374N)
provides package-specific device information.

## Current local data is blocked for a reason

The 729 prepared AMSnet records contain M/V/I/R/C/L reference prefixes and no U/IC
references. A visual check of AMS_0 found `VG` and `+0.1 V` in the source image,
while the target assigns a `5V` source and unsupported MOSFET sizing. We reset
all automatically assigned review flags to `required`, preserved backups
and marked the dataset not training-ready. Other records have not all been
visually reviewed. Repeated generic values are a screening warning, not proof
that every other annotation is incorrect.

The existing ZIP predates this finding and must not be used to bypass the gate.
Correcting an annotation requires authoritative source information; replacing
one guessed value with another is not a repair. Production weights are unchanged.

## Qwen choice

The supplied trainer/adapter uses Qwen2.5-VL-7B; the application's active model
depends on its runtime configuration and is not established by the adapter file
alone. That compatibility was the reason for the
earlier compatibility-based recommendation. No benchmark here established it
as better than newer models on these circuits.

Use these as candidates for a matched baseline experiment before fine-tuning:

- [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B): a smaller multimodal candidate.
- [Qwen3-VL-8B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct): a vision-language candidate whose model card describes improved OCR.
- [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B): another multimodal candidate if actual GPU memory tests permit it.

These are evaluation candidates, not measured winners. Qwen3-VL is the visual
Qwen3 family relevant here; a text-only Qwen3 checkpoint cannot read a schematic
image on its own. Qwen3.5's linked checkpoints include vision support.

Keep Qwen2.5 as a baseline and train a fresh adapter for any new base model.
The existing 2.5 adapter, tokenizer/processor, image budget, inference GGUF and
vision projector cannot simply be assumed compatible with another architecture.
The present launcher supports only its existing 2.5 profiles. Qwen3.5 also needs
an updated compatible Transformers/runtime stack, with its own real GPU fit and
output-schema checks. No 3.x training or migration has been implemented here.

## What to measure on the supplied scans

Four originals are 9917 x 7016 pixels (69.58 MP); the first image is 1600 x 1131.
Preserve source resolution and use coordinated overview/detail views. Forcing a
whole dense sheet into a small image-token budget destroys pin and net-label
detail. Crops must retain global coordinates and electrical continuity; never
merge unrelated boundary wires by proximity or guessed label similarity.

The target is image -> editable OrCAD DSN -> correct exported pin/net graph.
Compare extracted refs, values, package identities, physical pins and all net
partitions against reviewed truth. Report false shorts and missing connections
alongside recall, and require per-sample non-regression against the current app.
A visually convincing drawing or a model's confidence value is insufficient
to assign a numerical full-netlist accuracy; manual source comparison remains
useful evidence and should be recorded at individual pin/connection level.

## Teacher's XML sample

The supplied `NetList.xml` (a copy is `NetList (1).xml` at the workspace root) identifies TD9 TestSequencer, board SDDEMO,
version FVER00001. It has 10 distinct device locations, 129 pin records, two power
net declarations and 39 user-net declarations. It includes pin labels/types,
power-pin flags, used flags, node display names and aliases. These fields need
source/library metadata, not invented defaults.

It is an application-specific XML example, not proof of one universal industry
XML standard. It contains no component-value/BOM table or schematic geometry,
and cannot by itself recover a DSN or establish a part-number accuracy score.
J2 pin 15 is marked used but has an empty net name; preserve and flag that
ambiguity rather than silently assigning it a net. Connector display labels
(e.g. J1_A1) and physical PinNumber (e.g. 1) are different fields.

This small SDDEMO board does not appear to be any of the supplied dense sheets;
use it as an output-format reference unless the matching schematic establishes
otherwise. It is not automatically a training label or an accuracy oracle for
the five supplied images.
