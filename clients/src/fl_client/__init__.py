"""Minimal FL client runtime self-check."""

import sys
from typing import Any

EXPECTED_PYTHON = (3, 12)
EXPECTED_TORCH = "2.15.0+cpu"


class SelfCheckError(RuntimeError):
    """Raised when the client runtime does not meet its supported matrix."""


def _import_torch() -> Any:
    import torch

    return torch


def selfcheck() -> str:
    """Validate the runtime and return deterministic human-readable status."""
    if (sys.version_info[0], sys.version_info[1]) != EXPECTED_PYTHON:
        raise SelfCheckError("unsupported Python version: expected 3.12")

    try:
        torch = _import_torch()
    except Exception as exc:
        raise SelfCheckError("torch is missing or cannot be imported") from exc

    cuda_available = bool(torch.cuda.is_available())
    cuda_build = getattr(getattr(torch, "version", None), "cuda", None) is not None
    if cuda_available or cuda_build or "+cu" in str(torch.__version__):
        raise SelfCheckError("CUDA-enabled torch build is not supported")
    if str(torch.__version__) != EXPECTED_TORCH:
        raise SelfCheckError(f"unsupported torch version: expected {EXPECTED_TORCH}")

    return (
        "selfcheck: ok\n"
        f"python: {sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}\n"
        f"torch: {torch.__version__}\n"
        "cuda: unavailable"
    )
