"""Synthetic-only tests for the configurable torchvision model factory."""

from pathlib import Path

import pytest
import torch
from torchvision.models import EfficientNet

from fl_client.models import build_efficientnet_b0


@pytest.mark.parametrize("num_classes", [2, 14])
def test_efficientnet_b0_returns_finite_cpu_logits(num_classes: int) -> None:
    model = build_efficientnet_b0(num_classes)
    model.eval()

    torch.manual_seed(7)
    images = torch.rand(1, 3, 224, 224, device="cpu")
    with torch.inference_mode():
        logits = model(images)

    assert logits.shape == (1, num_classes)
    assert logits.device.type == "cpu"
    assert torch.isfinite(logits).all()


@pytest.mark.parametrize("num_classes", [True, 2.0, "2"])
def test_efficientnet_b0_rejects_non_integer_class_count(num_classes: object) -> None:
    with pytest.raises(TypeError, match="num_classes must be a positive integer"):
        build_efficientnet_b0(num_classes)  # type: ignore[arg-type]


def test_efficientnet_b0_rejects_nonpositive_class_count() -> None:
    with pytest.raises(ValueError, match="num_classes must be a positive integer"):
        build_efficientnet_b0(0)


def test_efficientnet_b0_default_does_not_request_pretrained_weights(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from torchvision.models import EfficientNet_B0_Weights, efficientnet_b0

    calls: list[EfficientNet_B0_Weights] = []
    state_dict = efficientnet_b0(weights=None).state_dict()

    def record_weight_request(
        weights: EfficientNet_B0_Weights, **kwargs: object
    ) -> dict[str, torch.Tensor]:
        calls.append(weights)
        return state_dict

    def reject_download(*args: object, **kwargs: object) -> None:
        pytest.fail("model construction attempted to download weights")

    monkeypatch.setattr(EfficientNet_B0_Weights, "get_state_dict", record_weight_request)
    monkeypatch.setattr(torch.hub, "download_url_to_file", reject_download)

    model = build_efficientnet_b0(2)

    assert isinstance(model, EfficientNet)
    assert model.classifier[-1].out_features == 2
    assert calls == []


def test_efficientnet_b0_pretrained_selects_official_default_without_downloading(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from torchvision.models import EfficientNet_B0_Weights, efficientnet_b0

    default_weights = EfficientNet_B0_Weights.DEFAULT
    selected_weights: list[EfficientNet_B0_Weights] = []
    state_dict = efficientnet_b0(weights=None).state_dict()

    def provide_test_state_dict(
        weights: EfficientNet_B0_Weights, **kwargs: object
    ) -> dict[str, torch.Tensor]:
        selected_weights.append(weights)
        return state_dict

    def reject_download(*args: object, **kwargs: object) -> None:
        pytest.fail("pretrained model construction attempted a network download")

    monkeypatch.setenv("TORCH_HOME", str(tmp_path))
    monkeypatch.setattr(EfficientNet_B0_Weights, "get_state_dict", provide_test_state_dict)
    monkeypatch.setattr(torch.hub, "download_url_to_file", reject_download)

    model = build_efficientnet_b0(3, pretrained=True)

    assert isinstance(model, EfficientNet)
    assert model.classifier[-1].out_features == 3
    assert selected_weights == [default_weights]
