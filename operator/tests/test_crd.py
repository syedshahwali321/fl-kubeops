from pathlib import Path

import yaml

CRD_PATH = Path(__file__).parents[2] / "deploy" / "k3s" / "flcluster-crd.yaml"


def test_crd_identity_and_version():
    crd = yaml.safe_load(CRD_PATH.read_text())
    assert crd["metadata"]["name"] == "flclusters.fl.kubeops.io"
    assert crd["spec"]["group"] == "fl.kubeops.io"
    assert crd["spec"]["names"]["kind"] == "FLCluster"
    version = crd["spec"]["versions"][0]
    assert version["name"] == "v1alpha1"
    assert version["served"] is True
    assert version["storage"] is True


def _limited_schema_errors(schema, value, field="spec"):
    """Evaluate only the OpenAPI subset used by this CRD test, not Kubernetes."""
    errors = []
    expected = schema.get("type")
    matches_type = {
        "object": lambda item: isinstance(item, dict),
        "array": lambda item: isinstance(item, list),
        "string": lambda item: isinstance(item, str),
    }
    if expected in matches_type and not matches_type[expected](value):
        return [f"{field}: expected {expected}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{field}: enum")
    if expected == "string":
        import re

        if "pattern" in schema and not re.fullmatch(schema["pattern"], value):
            errors.append(f"{field}: pattern")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{field}: maxLength")
    if expected == "array":
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{field}: minItems")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{field}: maxItems")
        item_schema = schema.get("items", {})
        for index, item in enumerate(value):
            errors.extend(_limited_schema_errors(item_schema, item, f"{field}[{index}]"))
        if schema.get("x-kubernetes-list-type") == "map":
            keys = schema.get("x-kubernetes-list-map-keys", [])
            values = [tuple(item.get(key) for key in keys) for item in value]
            if len(values) != len(set(values)):
                errors.append(f"{field}: duplicate map key")
    if expected == "object":
        for name in schema.get("required", []):
            if name not in value:
                errors.append(f"{field}.{name}: required")
        for name, child_schema in schema.get("properties", {}).items():
            if name in value:
                errors.extend(_limited_schema_errors(child_schema, value[name], f"{field}.{name}"))
    return errors


def test_schema_matches_required_spec_contract():
    import copy

    crd = yaml.safe_load(CRD_PATH.read_text())
    version = crd["spec"]["versions"][0]
    assert version["subresources"] == {"status": {}}
    schema = version["schema"]["openAPIV3Schema"]["properties"]["spec"]
    valid = {
        "clients": [{"nodeName": f"h{i}", "datasetPath": "/data"} for i in range(4)],
        "aggregationStrategy": "fedavg",
    }
    assert _limited_schema_errors(schema, valid) == []

    invalid_specs = [
        {"clients": [], "aggregationStrategy": "fedavg"},
    ]
    wrong_strategy = copy.deepcopy(valid)
    wrong_strategy["aggregationStrategy"] = "unsupported"
    invalid_specs.append(wrong_strategy)
    invalid_specs.append({"clients": -1, "aggregationStrategy": "fedavg"})
    invalid_specs.append({"clients": valid["clients"][:3], "aggregationStrategy": "fedavg"})
    invalid_specs.append(
        {"clients": valid["clients"] + [valid["clients"][0]], "aggregationStrategy": "fedavg"}
    )
    missing_dataset = copy.deepcopy(valid)
    del missing_dataset["clients"][0]["datasetPath"]
    invalid_specs.append(missing_dataset)
    duplicate_node = copy.deepcopy(valid)
    duplicate_node["clients"][1]["nodeName"] = duplicate_node["clients"][0]["nodeName"]
    invalid_specs.append(duplicate_node)
    for invalid in invalid_specs:
        assert _limited_schema_errors(schema, invalid)


def test_schema_status_and_resource_envelope():
    crd = yaml.safe_load(CRD_PATH.read_text())
    assert crd["apiVersion"] == "apiextensions.k8s.io/v1"
    assert crd["kind"] == "CustomResourceDefinition"
    assert crd["spec"]["scope"] == "Namespaced"
    assert crd["spec"]["names"]["plural"] == "flclusters"
    schema = crd["spec"]["versions"][0]["schema"]["openAPIV3Schema"]
    assert "spec" in schema["required"]
    assert _limited_schema_errors(schema, {})
    status = schema["properties"]["status"]["properties"]
    assert status["observedGeneration"] == {"type": "integer", "format": "int64"}
    assert status["workloadReady"]["type"] == "boolean"


def test_crd_describes_selected_scope_and_locality_limits():
    crd = yaml.safe_load(CRD_PATH.read_text())
    schema = crd["spec"]["versions"][0]["schema"]["openAPIV3Schema"]
    spec = schema["properties"]["spec"]
    assert "four" in spec["properties"]["clients"]["description"]
    assert (
        "locality"
        in spec["properties"]["clients"]["items"]["properties"]["datasetPath"]["description"]
    )
    assert "not created" in schema["description"]


def test_schema_and_validator_path_and_node_parity():
    import pytest

    from fl_operator.validation import SpecValidationError, validate_spec

    schema = yaml.safe_load(CRD_PATH.read_text())["spec"]["versions"][0]["schema"][
        "openAPIV3Schema"
    ]["properties"]["spec"]
    cases = (
        [
            ("nodeName", name, False)
            for name in (
                "",
                "Uppercase",
                "-node",
                "node-",
                ".node",
                "node.",
                "a..b",
                "a.-b",
                "a_.b",
                "a/b",
                "a" * 254,
                "node\n",
                "a" * 64 + ".b",
            )
        ]
        + [
            ("nodeName", "1-node.example", True),
            ("nodeName", "a" * 63 + "." + "b" * 63 + "." + "c" * 63 + "." + "d" * 61, True),
        ]
        + [
            ("datasetPath", path, False)
            for path in (
                "",
                "relative",
                "file:///data",
                "nfs://host/data",
                "//host/share",
                r"\\host\share",
            )
        ]
        + [
            ("datasetPath", path, True)
            for path in (
                "/",
                "/mnt/nfs",
                "/a/../b//c",
                r"/data/batch\one",
                r"/\literal",
                "/data/http://literal",
                "/data/line\nbreak",
            )
        ]
    )
    for field, value, accepted in cases:
        spec = {
            "clients": [{"nodeName": f"h{i}", "datasetPath": "/data"} for i in range(4)],
            "aggregationStrategy": "fedprox",
        }
        spec["clients"][0][field] = value
        assert (not _limited_schema_errors(schema, spec)) == accepted
        if accepted:
            assert validate_spec(spec) is None
        else:
            with pytest.raises(SpecValidationError):
                validate_spec(spec)
