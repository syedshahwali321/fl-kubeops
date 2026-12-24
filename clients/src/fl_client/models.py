"""Configurable model factories for the FL client."""

import torch.nn as nn
from torchvision.models import EfficientNet_B0_Weights, efficientnet_b0

from fl_client.label_mapping import LabelMapping


def build_efficientnet_b0(num_classes: int, *, pretrained: bool = False) -> nn.Module:
    """Build an EfficientNet-B0 classifier with a configurable output width."""
    if isinstance(num_classes, bool) or not isinstance(num_classes, int):
        raise TypeError("num_classes must be a positive integer")
    if num_classes <= 0:
        raise ValueError("num_classes must be a positive integer")

    weights = EfficientNet_B0_Weights.DEFAULT if pretrained else None
    model = efficientnet_b0(weights=weights)
    classifier = model.classifier[-1]
    model.classifier[-1] = nn.Linear(classifier.in_features, num_classes)
    return model


def build_efficientnet_b0_for_mapping(
    mapping: LabelMapping, *, pretrained: bool = False
) -> nn.Module:
    """Build EfficientNet-B0 with output width derived from a label contract."""
    if not isinstance(mapping, LabelMapping):
        raise TypeError("mapping must be a LabelMapping")
    return build_efficientnet_b0(mapping.num_classes, pretrained=pretrained)
