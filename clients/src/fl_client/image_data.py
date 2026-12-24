"""Validated label mappings and safe local X-ray preprocessing."""

import re
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath

import torch
from PIL import Image
from torch.utils.data import Dataset
from torchvision.transforms import InterpolationMode
from torchvision.transforms import functional as vision_functional

from fl_client.label_mapping import LabelMapping
from fl_client.label_mapping import validate_label_mapping as validate_label_mapping


class LocalXrayDataset(Dataset[tuple[torch.Tensor, int]]):
    """Read relative manifest entries below a caller-selected filesystem root.

    Images are converted to RGB, resized with bilinear interpolation to 224x224,
    and scaled to [0, 1]. Path checks do not establish whether the root is backed
    by a local disk or a network filesystem.
    """

    _SUPPORTED_FORMATS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}

    def __init__(
        self,
        root: str | Path,
        manifest: Sequence[tuple[str, int]],
        label_mapping: Mapping[int, str],
    ) -> None:
        root_text = str(root)
        if (
            not root_text
            or "\\" in root_text
            or root_text.startswith("//")
            or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", root_text)
        ):
            raise ValueError("filesystem root must be a local filesystem path")
        if isinstance(label_mapping, LabelMapping):
            self.label_mapping = label_mapping
        else:
            self.label_mapping = validate_label_mapping(label_mapping)
        self.root = Path(root).expanduser().resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("dataset root must be a directory")

        self.entries: list[tuple[Path, int]] = []
        seen: set[Path] = set()
        for relative_path, label in manifest:
            if not isinstance(relative_path, str) or not relative_path:
                raise ValueError("manifest paths must be nonempty relative strings")
            posix_path = PurePosixPath(relative_path)
            if (
                "\\" in relative_path
                or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", relative_path)
                or posix_path.is_absolute()
                or ".." in posix_path.parts
            ):
                raise ValueError("manifest path must be a safe relative path")
            if (
                isinstance(label, bool)
                or not isinstance(label, int)
                or label not in self.label_mapping
            ):
                raise ValueError("manifest label is outside the explicit mapping")

            path = self._resolve_image(self.root / relative_path)
            if path in seen:
                raise ValueError("duplicate image path")
            seen.add(path)
            self.entries.append((path, label))

    def __len__(self) -> int:
        return len(self.entries)

    def _resolve_image(self, path: Path) -> Path:
        path = path.resolve(strict=False)
        if not path.is_relative_to(self.root):
            raise ValueError("manifest path escapes the dataset root")
        if not path.is_file():
            raise ValueError("manifest path does not refer to an existing file")
        if path.suffix.lower() not in self._SUPPORTED_FORMATS:
            raise ValueError("unsupported image format")
        return path

    def __getitem__(self, index: int) -> tuple[torch.Tensor, int]:
        path, label = self.entries[index]
        image_path = self._resolve_image(path)
        try:
            with Image.open(image_path) as image:
                rgb = image.convert("RGB")
                resized = vision_functional.resize(
                    rgb, [224, 224], interpolation=InterpolationMode.BILINEAR
                )
                tensor = vision_functional.pil_to_tensor(resized).to(torch.float32).div_(255.0)
        except (OSError, ValueError) as exc:
            raise ValueError(f"unable to read image: {image_path}") from exc
        return tensor, label
