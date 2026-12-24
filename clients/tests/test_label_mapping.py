"""Synthetic-only tests for the provisional engineering label contract."""

import os
import subprocess
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from fl_client.label_mapping import PROVISIONAL_PNEUMONIA_MAPPING, LabelMapping
from fl_client.models import build_efficientnet_b0_for_mapping


def test_label_contract_imports_without_ml_dependencies() -> None:
    result = subprocess.run(
        [
            sys.executable, "-S", "-c",
            "from fl_client.label_mapping import PROVISIONAL_PNEUMONIA_MAPPING; "
            "assert PROVISIONAL_PNEUMONIA_MAPPING.num_classes == 2",
        ],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "PYTHONPATH": str(Path(__file__).parents[1] / "src")},
    )
    assert result.returncode == 0, result.stderr


def test_provisional_mapping_round_trips_labels_and_indices() -> None:
    mapping = PROVISIONAL_PNEUMONIA_MAPPING

    assert mapping.contract_id == "provisional-pneumonia-finding"
    assert mapping.version == "1.0.0"
    assert mapping.approval_status == "provisional-engineering-only"
    assert mapping.index_to_label(0) == "no_pneumonia"
    assert mapping.index_to_label(1) == "pneumonia"
    assert mapping.label_to_index("no_pneumonia") == 0
    assert mapping.label_to_index("pneumonia") == 1
    assert mapping.num_classes == 2


def test_label_mapping_is_immutable() -> None:
    mapping = PROVISIONAL_PNEUMONIA_MAPPING

    with pytest.raises(FrozenInstanceError):
        mapping.version = "2.0.0"  # type: ignore[misc]
    with pytest.raises(TypeError):
        mapping._index_to_label[0] = "changed"  # type: ignore[index]


@pytest.mark.parametrize(
    "invalid_mapping",
    [
        {0: "duplicate", 1: "duplicate"},
        {0: "", 1: "pneumonia"},
        {0: "no_pneumonia", 2: "pneumonia"},
        {0: "no_pneumonia", 1: 2},  # type: ignore[dict-item]
    ],
)
def test_label_mapping_rejects_invalid_class_contract(
    invalid_mapping: dict[int, str],
) -> None:
    with pytest.raises(ValueError):
        LabelMapping(
            invalid_mapping,
            contract_id="test",
            version="1.0.0",
        )


def test_label_mapping_rejects_empty_metadata() -> None:
    with pytest.raises(ValueError, match="metadata must be nonempty strings"):
        LabelMapping({0: "no_pneumonia", 1: "pneumonia"}, contract_id="", version="1.0.0")


def test_local_xray_dataset_accepts_versioned_label_contract(tmp_path) -> None:
    from PIL import Image

    from fl_client.image_data import LocalXrayDataset

    Image.new("RGB", (2, 2), (1, 2, 3)).save(tmp_path / "sample.png")
    dataset = LocalXrayDataset(tmp_path, [("sample.png", 1)], PROVISIONAL_PNEUMONIA_MAPPING)

    assert dataset.label_mapping == PROVISIONAL_PNEUMONIA_MAPPING
    assert dataset.label_mapping.contract_id == "provisional-pneumonia-finding"


def test_model_width_and_logits_follow_mapping_and_decode_prediction() -> None:
    import torch

    model = build_efficientnet_b0_for_mapping(PROVISIONAL_PNEUMONIA_MAPPING)
    model.eval()
    images = torch.rand(1, 3, 224, 224, device="cpu")

    with torch.inference_mode():
        logits = model(images)

    predicted_index = int(logits.argmax(dim=1).item())
    assert model.classifier[-1].out_features == PROVISIONAL_PNEUMONIA_MAPPING.num_classes
    assert logits.shape == (1, 2)
    assert logits.device.type == "cpu"
    assert torch.isfinite(logits).all()
    assert PROVISIONAL_PNEUMONIA_MAPPING.index_to_label(predicted_index) in {
        "no_pneumonia",
        "pneumonia",
    }
