from fl_operator.validation import validate_spec


def valid_spec():
    return {
        "clients": [{"nodeName": f"h{i}", "datasetPath": "/synthetic"} for i in range(1, 5)],
        "aggregationStrategy": "fedavg",
    }


def test_valid_spec():
    assert validate_spec(valid_spec()) is None


def test_spec_requires_object():
    import pytest

    from fl_operator.validation import SpecValidationError

    with pytest.raises(SpecValidationError, match=r"^spec:.*object"):
        validate_spec(None)


def test_clients_requires_array():
    import pytest

    from fl_operator.validation import SpecValidationError

    spec = valid_spec()
    spec["clients"] = -1
    with pytest.raises(SpecValidationError, match=r"^spec.clients:.*array"):
        validate_spec(spec)


def test_exactly_four_clients():
    import pytest

    from fl_operator.validation import SpecValidationError

    spec = valid_spec()
    spec["clients"].pop()
    with pytest.raises(SpecValidationError, match=r"^spec.clients:.*exactly four"):
        validate_spec(spec)


def test_strategy_is_required_enum():
    import pytest

    from fl_operator.validation import SpecValidationError

    spec = valid_spec()
    spec["aggregationStrategy"] = "unsupported"
    with pytest.raises(SpecValidationError, match=r"^spec.aggregationStrategy:.*fedavg.*fedprox"):
        validate_spec(spec)


def test_client_entry_requires_object():
    import pytest

    from fl_operator.validation import SpecValidationError

    spec = valid_spec()
    spec["clients"][1] = False
    with pytest.raises(SpecValidationError, match=r"^spec.clients\[1\]:.*object"):
        validate_spec(spec)


def test_client_fields_required_strings():
    import pytest

    from fl_operator.validation import SpecValidationError

    spec = valid_spec()
    del spec["clients"][2]["datasetPath"]
    with pytest.raises(SpecValidationError, match=r"^spec.clients\[2\].datasetPath:.*string"):
        validate_spec(spec)


def test_path_requires_absolute_posix_syntax():
    import pytest

    from fl_operator.validation import SpecValidationError

    spec = valid_spec()
    spec["clients"][0]["datasetPath"] = "//host/private"
    with pytest.raises(
        SpecValidationError, match=r"^spec.clients\[0\].datasetPath:.*absolute POSIX"
    ) as error:
        validate_spec(spec)
    assert "private" not in str(error.value)


def test_node_names_unique_and_kubernetes_dns_subdomain_form():
    import pytest

    from fl_operator.validation import SpecValidationError

    spec = valid_spec()
    spec["clients"][1]["nodeName"] = spec["clients"][0]["nodeName"]
    with pytest.raises(SpecValidationError, match=r"^spec.clients\[1\].nodeName:.*unique"):
        validate_spec(spec)


def test_network_uri_and_unc_paths_rejected_without_echo():
    import pytest

    from fl_operator.validation import SpecValidationError

    for path in ("https://example.invalid/data", r"\\server\share", "relative/data"):
        spec = valid_spec()
        spec["clients"][0]["datasetPath"] = path
        with pytest.raises(SpecValidationError) as error:
            validate_spec(spec)
        assert "clients[0].datasetPath" in str(error.value)
        assert path not in str(error.value)


def test_absolute_posix_path_and_fedprox_allowed():
    spec = valid_spec()
    spec["aggregationStrategy"] = "fedprox"
    spec["clients"][0]["datasetPath"] = "/mnt/local/../dataset//images"
    assert validate_spec(spec) is None


def test_valid_node_name_forms_include_max_length_subdomain_candidate():
    spec = valid_spec()
    spec["clients"][0]["nodeName"] = "a" * 63 + "." + "b" * 63 + "." + "c" * 63 + "." + "d" * 61
    assert validate_spec(spec) is None


def test_malformed_values_are_rejected_with_field_paths():
    import pytest

    from fl_operator.validation import SpecValidationError

    cases = [
        (None, "spec"),
        (False, "spec"),
        ([], "spec"),
        ({"clients": None, "aggregationStrategy": "fedavg"}, "spec.clients"),
        ({"aggregationStrategy": "fedavg"}, "spec.clients"),
        ({"clients": -1, "aggregationStrategy": "fedavg"}, "spec.clients"),
        ({"clients": [None] * 4, "aggregationStrategy": "fedavg"}, "spec.clients[0]"),
    ]
    for spec, field in cases:
        with pytest.raises(SpecValidationError) as error:
            validate_spec(spec)
        assert field in str(error.value)


def test_strategy_must_be_string_and_required():
    import pytest

    from fl_operator.validation import SpecValidationError

    for strategy in (None, False, 1):
        spec = valid_spec()
        spec["aggregationStrategy"] = strategy
        with pytest.raises(SpecValidationError, match=r"^spec.aggregationStrategy:"):
            validate_spec(spec)
    spec = valid_spec()
    del spec["aggregationStrategy"]
    with pytest.raises(SpecValidationError, match=r"^spec.aggregationStrategy:"):
        validate_spec(spec)


def test_unknown_fields_are_not_rejected_by_python_validator():
    spec = valid_spec()
    spec["futureField"] = {"opaque": True}
    assert validate_spec(spec) is None


def test_invalid_kubernetes_node_name_form_rejected():
    import pytest

    from fl_operator.validation import SpecValidationError

    spec = valid_spec()
    spec["clients"][0]["nodeName"] = "Uppercase"
    with pytest.raises(SpecValidationError, match=r"^spec.clients\[0\].nodeName:.*DNS"):
        validate_spec(spec)


def test_literal_backslashes_in_absolute_posix_path_are_allowed():
    spec = valid_spec()
    for path in (r"/data/batch\one", r"/\literal", "/data/http://literal"):
        spec["clients"][0]["datasetPath"] = path
        assert validate_spec(spec) is None


def test_client_counts_zero_three_and_five_are_rejected():
    import pytest

    from fl_operator.validation import SpecValidationError

    for count in (0, 3, 5):
        spec = valid_spec()
        spec["clients"] = spec["clients"][:count]
        if count == 5:
            spec["clients"].append({"nodeName": "h5", "datasetPath": "/data"})
        with pytest.raises(SpecValidationError, match=r"^spec.clients:.*exactly four"):
            validate_spec(spec)
