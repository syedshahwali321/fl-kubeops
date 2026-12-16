"""Pure specification validation; never access datasets or the filesystem."""

import re
from collections.abc import Mapping

NODE_NAME_PATTERN = r"[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?(\.[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?)*"


class SpecValidationError(ValueError):
    """A safe, field-specific specification error."""


def validate_spec(spec):
    """Accept a specification or raise SpecValidationError."""
    if not isinstance(spec, Mapping):
        raise SpecValidationError("spec: must be an object")
    clients = spec.get("clients")
    if not isinstance(clients, list):
        raise SpecValidationError("spec.clients: must be an array")
    if len(clients) != 4:
        raise SpecValidationError("spec.clients: must contain exactly four clients")
    strategy = spec.get("aggregationStrategy")
    if not isinstance(strategy, str) or strategy not in ("fedavg", "fedprox"):
        raise SpecValidationError("spec.aggregationStrategy: must be fedavg or fedprox")
    seen_names = set()
    for index, client in enumerate(clients):
        field = f"spec.clients[{index}]"
        if not isinstance(client, Mapping):
            raise SpecValidationError(f"{field}: must be an object")
        for name in ("nodeName", "datasetPath"):
            if not isinstance(client.get(name), str):
                raise SpecValidationError(f"{field}.{name}: must be a string")
        node_name = client["nodeName"]
        if len(node_name) > 253 or re.fullmatch(NODE_NAME_PATTERN, node_name) is None:
            raise SpecValidationError(
                f"{field}.nodeName: must be a valid DNS subdomain (max 253 chars)"
            )
        if node_name in seen_names:
            raise SpecValidationError(f"{field}.nodeName: must be unique among clients")
        seen_names.add(node_name)
        path = client["datasetPath"]
        if not path.startswith("/") or path.startswith("//"):
            raise SpecValidationError(f"{field}.datasetPath: must use absolute POSIX path syntax")
    return None
