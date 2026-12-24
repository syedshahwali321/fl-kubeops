# FL-KubeOps FL Clients

The client provides a CPU readiness self-check, an EfficientNet-B0 factory, a
local image dataset, and bounded training with synthetic-only tests.

## Local image dataset API

`validate_label_mapping(mapping)` accepts a mapping of contiguous integer
indices starting at zero to at least two distinct, nonempty string labels. It
returns a copy. Booleans are not accepted as indices, and labels that become
equal after surrounding whitespace is stripped are rejected.

`LabelMapping` wraps a validated mapping as an immutable, versioned contract
with stable `index_to_label` / `label_to_index` lookups. Use
`build_efficientnet_b0_for_mapping(mapping)` to derive the classifier output
width from `mapping.num_classes`; the existing integer-width model factory
remains available for compatibility.

`LocalXrayDataset(root, manifest, label_mapping)` takes a caller-selected
filesystem directory, a sequence of `(relative_path, class_index)` pairs, and
that explicit label mapping. The root must already exist and be a directory.
Manifest paths must be unique, existing files beneath the root, and use PNG,
JPEG, BMP, or TIFF extensions. Paths must be relative and cannot contain
parent-directory traversal. Labels must be integer indices in the supplied
mapping. The dataset revalidates each resolved path when it reads the image, so
replacing an entry with a symlink that escapes the root raises `ValueError`.
Each item is a deterministic RGB `float32` tensor shaped `(3, 224, 224)`,
resized with bilinear interpolation and scaled to `[0, 1]`, plus its integer
class index. Grayscale and alpha-channel images are converted to RGB by Pillow.

## Local training API

`train_local_classifier(train_dataset, eval_dataset, label_mapping, output_dir,
*, batch_size=1)` runs one CPU training epoch and one evaluation pass using an
EfficientNet-B0 initialized without pretrained weights. It uses the supplied
explicit mapping, no augmentation, and a batch size from 1 through 32. It
returns aggregate `train_loss`, `eval_loss`, and `eval_accuracy` metrics and
saves only the model state dictionary to `output_dir/model.pt`. Existing
checkpoint paths are rejected, and a missing output directory is created.
Output directories may not overlap either dataset root and may not contain
symlinks. Dataset paths are revalidated before checkpoint saving.

These checks assume a trusted filesystem that is not concurrently mutated.
They do not establish mount locality, data residency, clinical approval, or
validation of a clinical label contract. The project currently exposes a
versioned provisional engineering contract, `provisional-pneumonia-finding`
version `1.0.0`: index `0` is `no_pneumonia` and index `1` is `pneumonia`.
This mapping is not institutionally approved, clinically validated, or for
medical use. It is a demo/engineering convention only; do not treat it as an
approved hospital label without written institutional/advisor evidence.

## Container image

The client image uses the CPU-only lock configuration; the verified runtime reports PyTorch `2.15.0+cpu`.

## Runtime self-check

Run `python -m fl_client` from the client environment. A supported Python 3.12
runtime with CPU-only `torch==2.15.0+cpu` prints the versions and `selfcheck: ok`.
Unsupported Python or torch versions, missing torch, and CUDA-enabled builds are
reported on stderr with a nonzero exit status.
