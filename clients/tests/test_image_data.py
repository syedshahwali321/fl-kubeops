"""Synthetic-only tests for local image datasets and preprocessing."""

from pathlib import Path

import pytest
import torch

from fl_client.image_data import validate_label_mapping


def test_label_mapping_accepts_contiguous_unique_labels() -> None:
    assert validate_label_mapping({0: "clear", 1: "finding"}) == {
        0: "clear",
        1: "finding",
    }


def test_label_mapping_rejects_gaps() -> None:
    with pytest.raises(ValueError, match="contiguous"):
        validate_label_mapping({0: "clear", 2: "finding"})


def test_label_mapping_rejects_labels_equal_after_whitespace_normalization() -> None:
    with pytest.raises(ValueError, match="unique"):
        validate_label_mapping({0: " finding ", 1: "finding"})


def test_local_xray_dataset_returns_scaled_rgb_tensor(tmp_path: Path) -> None:
    from PIL import Image

    from fl_client.image_data import LocalXrayDataset

    image_path = tmp_path / "sample.png"
    Image.new("RGB", (2, 3), (255, 128, 0)).save(image_path)

    dataset = LocalXrayDataset(
        tmp_path,
        [("sample.png", 1)],
        {0: "clear", 1: "finding"},
    )

    image, label = dataset[0]
    assert image.shape == (3, 224, 224)
    assert image.dtype == torch.float32
    assert label == 1
    assert torch.allclose(image[:, 0, 0], torch.tensor([1.0, 128 / 255, 0.0]))


def test_local_xray_dataset_normalizes_grayscale_and_rgba_deterministically(
    tmp_path: Path,
) -> None:
    from PIL import Image

    from fl_client.image_data import LocalXrayDataset

    Image.new("L", (3, 2), 127).save(tmp_path / "gray.png")
    Image.new("RGBA", (3, 2), (200, 100, 50, 0)).save(tmp_path / "transparent.png")
    dataset = LocalXrayDataset(
        tmp_path,
        [("gray.png", 0), ("transparent.png", 1)],
        {0: "clear", 1: "finding"},
    )

    gray_first, _ = dataset[0]
    gray_second, _ = dataset[0]
    rgba, _ = dataset[1]
    assert torch.equal(gray_first, gray_second)
    assert gray_first.shape == rgba.shape == (3, 224, 224)
    assert torch.allclose(gray_first[:, 0, 0], torch.full((3,), 127 / 255))
    assert torch.allclose(rgba[:, 0, 0], torch.tensor([200, 100, 50]) / 255)


def test_local_xray_dataset_rejects_uri_and_unc_roots() -> None:
    from fl_client.image_data import LocalXrayDataset

    for root in ("file:///tmp/xrays", "\\\\server\\share\\xrays"):
        with pytest.raises(ValueError, match="filesystem root"):
            LocalXrayDataset(root, [], {0: "clear", 1: "finding"})


def test_local_xray_dataset_rejects_unsafe_manifest_paths(tmp_path: Path) -> None:
    from fl_client.image_data import LocalXrayDataset

    invalid_paths = [
        "https://example.invalid/image.png",
        "\\\\server\\share\\image.png",
        "C:\\image.png",
        str(tmp_path / "absolute.png"),
        "../image.png",
    ]
    for path in invalid_paths:
        with pytest.raises(ValueError, match="safe relative"):
            LocalXrayDataset(tmp_path, [(path, 0)], {0: "clear", 1: "finding"})


def test_local_xray_dataset_rejects_missing_duplicate_and_invalid_entries(
    tmp_path: Path,
) -> None:
    from PIL import Image

    from fl_client.image_data import LocalXrayDataset

    Image.new("RGB", (2, 2), (1, 2, 3)).save(tmp_path / "sample.png")
    cases = [
        ([('missing.png', 0)], "existing file"),
        ([('sample.png', 2)], "outside"),
        ([('sample.png', 0), ('sample.png', 1)], "duplicate"),
    ]
    for manifest, message in cases:
        with pytest.raises((ValueError, FileNotFoundError), match=message):
            LocalXrayDataset(tmp_path, manifest, {0: "clear", 1: "finding"})

    (tmp_path / "notes.txt").write_text("not an image")
    with pytest.raises(ValueError, match="unsupported"):
        LocalXrayDataset(tmp_path, [("notes.txt", 0)], {0: "clear", 1: "finding"})


def test_local_xray_dataset_rejects_symlink_escape_at_construction(tmp_path: Path) -> None:
    from PIL import Image

    from fl_client.image_data import LocalXrayDataset

    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside.png"
    Image.new("RGB", (2, 2), (1, 2, 3)).save(outside)
    (root / "escape.png").symlink_to(outside)

    with pytest.raises(ValueError, match="escapes"):
        LocalXrayDataset(root, [("escape.png", 0)], {0: "clear", 1: "finding"})


def test_local_xray_dataset_rejects_symlink_escape_when_reading(tmp_path: Path) -> None:
    from PIL import Image

    from fl_client.image_data import LocalXrayDataset

    root = tmp_path / "root"
    root.mkdir()
    Image.new("RGB", (2, 2), (1, 2, 3)).save(root / "sample.png")
    outside = tmp_path / "outside.png"
    Image.new("RGB", (2, 2), (4, 5, 6)).save(outside)
    dataset = LocalXrayDataset(root, [("sample.png", 0)], {0: "clear", 1: "finding"})
    (root / "sample.png").unlink()
    (root / "sample.png").symlink_to(outside)

    with pytest.raises(ValueError, match="escapes"):
        dataset[0]



def test_local_training_rejects_mismatched_explicit_mapping(tmp_path: Path) -> None:
    from PIL import Image

    from fl_client.image_data import LocalXrayDataset
    from fl_client.training import train_local_classifier

    root = tmp_path / "images"
    root.mkdir()
    Image.new("RGB", (2, 2), (0, 0, 0)).save(root / "one.png")
    dataset = LocalXrayDataset(root, [("one.png", 0)], {0: "synthetic_a", 1: "synthetic_b"})

    with pytest.raises(ValueError, match="mappings must match"):
        train_local_classifier(
            dataset,
            dataset,
            {0: "different_a", 1: "different_b"},
            tmp_path / "output",
        )


def test_local_training_rejects_same_labels_with_different_contract_version(
    tmp_path: Path,
) -> None:
    from PIL import Image

    from fl_client.image_data import LocalXrayDataset
    from fl_client.label_mapping import LabelMapping
    from fl_client.training import train_local_classifier

    root = tmp_path / "images"
    root.mkdir()
    Image.new("RGB", (2, 2), (0, 0, 0)).save(root / "one.png")
    dataset_contract = LabelMapping(
        {0: "no_pneumonia", 1: "pneumonia"},
        contract_id="provisional-pneumonia-finding",
        version="1.0.0",
    )
    training_contract = LabelMapping(
        {0: "no_pneumonia", 1: "pneumonia"},
        contract_id="provisional-pneumonia-finding",
        version="2.0.0",
    )
    dataset = LocalXrayDataset(root, [("one.png", 0)], dataset_contract)

    with pytest.raises(ValueError, match="contract"):
        train_local_classifier(dataset, dataset, training_contract, tmp_path / "output")


def test_local_training_rejects_output_directory_inside_dataset(tmp_path: Path) -> None:
    from PIL import Image

    from fl_client.image_data import LocalXrayDataset
    from fl_client.training import train_local_classifier

    root = tmp_path / "images"
    root.mkdir()
    Image.new("RGB", (2, 2), (0, 0, 0)).save(root / "one.png")
    dataset = LocalXrayDataset(root, [("one.png", 0)], {0: "synthetic_a", 1: "synthetic_b"})

    with pytest.raises(ValueError, match="overlap"):
        train_local_classifier(
            dataset, dataset, dataset.label_mapping, root / "output", batch_size=1
        )


def test_local_training_runs_one_cpu_batch_and_saves_weights_only_in_output_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image

    from fl_client.image_data import LocalXrayDataset
    from fl_client.training import train_local_classifier

    root = tmp_path / "images"
    root.mkdir()
    Image.new("RGB", (8, 8), (220, 30, 40)).save(root / "one.png")
    Image.new("L", (8, 8), 90).save(root / "two.png")
    before = {path.name for path in root.iterdir()}
    dataset = LocalXrayDataset(
        root,
        [("one.png", 0), ("two.png", 1)],
        {0: "synthetic_a", 1: "synthetic_b"},
    )
    output_dir = tmp_path / "model-output"

    def reject_download(*args: object, **kwargs: object) -> None:
        pytest.fail("local training attempted a network download")

    monkeypatch.setattr(torch.hub, "download_url_to_file", reject_download)
    result = train_local_classifier(
        dataset,
        dataset,
        {0: "synthetic_a", 1: "synthetic_b"},
        output_dir,
        batch_size=2,
    )

    assert torch.isfinite(torch.tensor([result["train_loss"], result["eval_loss"]])).all()
    assert 0.0 <= result["eval_accuracy"] <= 1.0
    assert (output_dir / "model.pt").is_file()
    checkpoint = torch.load(output_dir / "model.pt", map_location="cpu", weights_only=True)
    assert checkpoint["classifier.1.weight"].shape[0] == 2
    assert {path.name for path in root.iterdir()} == before
    assert {path.name for path in output_dir.iterdir()} == {"model.pt"}



def test_local_training_uses_provisional_contract_for_checkpoint_width(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PIL import Image

    from fl_client.image_data import LocalXrayDataset
    from fl_client.label_mapping import PROVISIONAL_PNEUMONIA_MAPPING
    from fl_client.training import train_local_classifier

    def reject_download(*args: object, **kwargs: object) -> None:
        pytest.fail("local training attempted a network download")

    monkeypatch.setattr(torch.hub, "download_url_to_file", reject_download)
    root = tmp_path / "images"
    root.mkdir()
    Image.new("L", (2, 2), 32).save(root / "first.png")
    Image.new("L", (2, 2), 64).save(root / "second.png")
    contract = PROVISIONAL_PNEUMONIA_MAPPING
    dataset = LocalXrayDataset(root, [("first.png", 0), ("second.png", 1)], contract)
    output = tmp_path / "output"

    train_local_classifier(dataset, dataset, contract, output, batch_size=2)

    checkpoint = torch.load(output / "model.pt", map_location="cpu", weights_only=True)
    assert checkpoint["classifier.1.weight"].shape[0] == contract.num_classes


def test_local_training_rejects_output_directory_symlink_escape(tmp_path: Path) -> None:
    from PIL import Image

    from fl_client.image_data import LocalXrayDataset
    from fl_client.training import train_local_classifier

    root = tmp_path / "images"
    root.mkdir()
    Image.new("RGB", (2, 2), (0, 0, 0)).save(root / "one.png")
    dataset = LocalXrayDataset(root, [("one.png", 0)], {0: "a", 1: "b"})
    outside = tmp_path / "outside"
    outside.mkdir()
    output = tmp_path / "output-link"
    output.symlink_to(outside, target_is_directory=True)

    with pytest.raises(ValueError, match="symlink"):
        train_local_classifier(dataset, dataset, dataset.label_mapping, output)


def test_local_training_rejects_checkpoint_symlink(tmp_path: Path) -> None:
    from PIL import Image

    from fl_client.image_data import LocalXrayDataset
    from fl_client.training import train_local_classifier

    root = tmp_path / "images"
    root.mkdir()
    Image.new("RGB", (2, 2), (0, 0, 0)).save(root / "one.png")
    dataset = LocalXrayDataset(root, [("one.png", 0)], {0: "a", 1: "b"})
    output = tmp_path / "output"
    output.mkdir()
    target = tmp_path / "outside.pt"
    (output / "model.pt").symlink_to(target)

    with pytest.raises(FileExistsError):
        train_local_classifier(dataset, dataset, dataset.label_mapping, output)


def test_local_training_revalidates_image_before_saving(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image

    import fl_client.training as training
    from fl_client.image_data import LocalXrayDataset

    root = tmp_path / "images"
    root.mkdir()
    Image.new("RGB", (2, 2), (0, 0, 0)).save(root / "one.png")
    dataset = LocalXrayDataset(root, [("one.png", 0)], {0: "a", 1: "b"})
    outside = tmp_path / "outside.png"
    Image.new("RGB", (2, 2), (0, 0, 0)).save(outside)
    output = tmp_path / "output"

    real_pass = training._pass
    pass_count = 0

    def mutate_after_evaluation(*args: object, **kwargs: object) -> tuple[float, float]:
        nonlocal pass_count
        result = real_pass(*args, **kwargs)
        pass_count += 1
        if pass_count == 2:
            (root / "one.png").unlink()
            (root / "one.png").symlink_to(outside)
        return result

    monkeypatch.setattr(training, "_pass", mutate_after_evaluation)

    with pytest.raises(ValueError, match="escapes"):
        training.train_local_classifier(dataset, dataset, dataset.label_mapping, output)
    assert not (output / "model.pt").exists()


@pytest.mark.parametrize(
    "mapping",
    [
        {False: "a", 1: "b"},
        {0: " ", 1: "b"},
        {0: "a", 1: "a"},
        {0: "a"},
    ],
)
def test_label_mapping_rejects_invalid_indices_or_labels(mapping: dict[object, str]) -> None:
    with pytest.raises(ValueError):
        validate_label_mapping(mapping)  # type: ignore[arg-type]
