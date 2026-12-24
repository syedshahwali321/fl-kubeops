"""Provisional engineering labels; not institutionally approved or clinically validated."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from types import MappingProxyType


def validate_label_mapping(mapping: Mapping[int, str]) -> dict[int, str]:
    """Require explicit, contiguous indices and distinct nonempty labels."""
    if not isinstance(mapping, Mapping) or len(mapping) < 2:
        raise ValueError("label mapping must contain at least two classes")
    if any(isinstance(index, bool) or not isinstance(index, int) for index in mapping):
        raise ValueError("class indices must be integers")
    if set(mapping) != set(range(len(mapping))):
        raise ValueError("class indices must be contiguous from zero")
    labels = list(mapping.values())
    if any(not isinstance(label, str) or not label.strip() for label in labels):
        raise ValueError("class labels must be nonempty strings")
    if len({label.strip() for label in labels}) != len(labels):
        raise ValueError("class labels must be unique")
    return dict(mapping)


@dataclass(frozen=True, init=False)
class LabelMapping(Mapping[int, str]):
    """Immutable, versioned class-index contract for engineering use only."""

    contract_id: str
    version: str
    approval_status: str
    _index_to_label: Mapping[int, str]
    _label_to_index: Mapping[str, int]

    def __init__(
        self,
        mapping: Mapping[int, str],
        *,
        contract_id: str,
        version: str,
        approval_status: str = "provisional-engineering-only",
    ) -> None:
        normalized = validate_label_mapping(mapping)
        metadata = (contract_id, version, approval_status)
        if any(not isinstance(value, str) or not value.strip() for value in metadata):
            raise ValueError("contract metadata must be nonempty strings")
        object.__setattr__(self, "contract_id", contract_id)
        object.__setattr__(self, "version", version)
        object.__setattr__(self, "approval_status", approval_status)
        object.__setattr__(self, "_index_to_label", MappingProxyType(normalized))
        object.__setattr__(
            self,
            "_label_to_index",
            MappingProxyType({label: index for index, label in normalized.items()}),
        )

    @property
    def num_classes(self) -> int:
        return len(self._index_to_label)

    def __getitem__(self, index: int) -> str:
        return self._index_to_label[index]

    def __iter__(self) -> Iterator[int]:
        return iter(self._index_to_label)

    def __len__(self) -> int:
        return self.num_classes

    def index_to_label(self, index: int) -> str:
        return self._index_to_label[index]

    def label_to_index(self, label: str) -> int:
        return self._label_to_index[label]


PROVISIONAL_PNEUMONIA_MAPPING = LabelMapping(
    {0: "no_pneumonia", 1: "pneumonia"},
    contract_id="provisional-pneumonia-finding",
    version="1.0.0",
)
