"""Bounded CPU-only training for explicit local X-ray label mappings."""

import re
from collections.abc import Mapping
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader

from fl_client.image_data import LocalXrayDataset, validate_label_mapping
from fl_client.label_mapping import LabelMapping
from fl_client.models import build_efficientnet_b0, build_efficientnet_b0_for_mapping


def _validate_output_directory(
    output_dir: str | Path, datasets: tuple[LocalXrayDataset, LocalXrayDataset]
) -> Path:
    raw_path = str(output_dir)
    if (
        not raw_path
        or "\\" in raw_path
        or raw_path.startswith("//")
        or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", raw_path)
    ):
        raise ValueError("output directory must be a local filesystem path")

    lexical_path = Path(output_dir).expanduser().absolute()
    path = lexical_path.resolve(strict=False)
    if lexical_path != path:
        raise ValueError("output directory must not contain symlinks")
    if path.exists() and not path.is_dir():
        raise ValueError("output directory must be a directory")
    for dataset in datasets:
        if path == dataset.root or path in dataset.root.parents or dataset.root in path.parents:
            raise ValueError("output directory must not overlap a dataset root")
    if (path / "model.pt").exists():
        raise FileExistsError("checkpoint already exists")
    return path


def _pass(
    model: nn.Module,
    loader: DataLoader,
    criterion: nn.Module,
    optimizer: torch.optim.Optimizer | None,
    num_classes: int,
) -> tuple[float, float]:
    training = optimizer is not None
    model.train(training)
    loss_total = 0.0
    correct_total = 0
    count = 0

    for images, labels in loader:
        images = images.to(device="cpu", dtype=torch.float32)
        labels = labels.to(device="cpu", dtype=torch.long).reshape(-1)
        if training:
            optimizer.zero_grad(set_to_none=True)
        with torch.set_grad_enabled(training):
            logits = model(images)
            if logits.ndim != 2 or logits.shape != (labels.shape[0], num_classes):
                raise ValueError("model output must match batch size and label mapping")
            loss = criterion(logits, labels)
            if training:
                loss.backward()
                optimizer.step()
        batch_size = labels.shape[0]
        loss_total += float(loss.detach()) * batch_size
        correct_total += int((logits.detach().argmax(dim=1) == labels).sum())
        count += batch_size

    if not count:
        raise ValueError("training and evaluation datasets must be nonempty")
    return loss_total / count, correct_total / count


def train_local_classifier(
    train_dataset: LocalXrayDataset,
    eval_dataset: LocalXrayDataset,
    label_mapping: Mapping[int, str],
    output_dir: str | Path,
    *,
    batch_size: int = 1,
) -> dict[str, float]:
    """Train one CPU epoch and evaluate once; save weights only, without data.

    Labels and class count come exclusively from ``label_mapping``. Training and
    evaluation are single passes without augmentation. The returned aggregate
    metrics contain no image paths or identifiers. Output cannot overlap either
    dataset root; mount locality itself is outside this function's guarantees.
    """
    mapping = validate_label_mapping(label_mapping)
    versioned = isinstance(label_mapping, LabelMapping)
    if versioned:
        if (
            train_dataset.label_mapping != label_mapping
            or eval_dataset.label_mapping != label_mapping
        ):
            raise ValueError("dataset and training label mapping contracts must match")
        model_mapping = label_mapping
    else:
        if (
            isinstance(train_dataset.label_mapping, LabelMapping)
            or isinstance(eval_dataset.label_mapping, LabelMapping)
            or train_dataset.label_mapping != mapping
            or eval_dataset.label_mapping != mapping
        ):
            raise ValueError("dataset and training label mappings must match")
        model_mapping = None
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or not 1 <= batch_size <= 32:
        raise ValueError("batch_size must be an integer from 1 to 32")
    if not len(train_dataset) or not len(eval_dataset):
        raise ValueError("training and evaluation datasets must be nonempty")

    destination = _validate_output_directory(output_dir, (train_dataset, eval_dataset))
    if model_mapping is not None:
        model = build_efficientnet_b0_for_mapping(model_mapping, pretrained=False).to("cpu")
    else:
        model = build_efficientnet_b0(len(mapping), pretrained=False).to("cpu")
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.SGD(model.parameters(), lr=1e-3)
    train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=False, num_workers=0)
    eval_loader = DataLoader(eval_dataset, batch_size=batch_size, shuffle=False, num_workers=0)

    train_loss, _ = _pass(model, train_loader, criterion, optimizer, len(mapping))
    eval_loss, eval_accuracy = _pass(model, eval_loader, criterion, None, len(mapping))

    try:
        destination.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise RuntimeError(f"unable to create output directory: {destination}") from exc
    resolved_destination = destination.resolve(strict=True)
    if resolved_destination != destination:
        raise ValueError("output directory must not contain symlinks")
    for dataset in (train_dataset, eval_dataset):
        for image_path, _ in dataset.entries:
            dataset._resolve_image(image_path)
    checkpoint_path = destination / "model.pt"
    try:
        with checkpoint_path.open("xb") as checkpoint_file:
            torch.save(model.state_dict(), checkpoint_file)
    except FileExistsError:
        raise
    except (OSError, RuntimeError) as exc:
        raise RuntimeError(f"unable to save checkpoint: {checkpoint_path}") from exc
    return {
        "train_loss": train_loss,
        "eval_loss": eval_loss,
        "eval_accuracy": eval_accuracy,
    }
