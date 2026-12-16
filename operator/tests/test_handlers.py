import kopf

from fl_operator.handlers import accept_flcluster


def valid_spec():
    return {
        "clients": [{"nodeName": f"h{i}", "datasetPath": "/synthetic"} for i in range(1, 5)],
        "aggregationStrategy": "fedavg",
    }


def test_create_persists_pending_before_retry():
    patch = {}
    try:
        accept_flcluster(spec=valid_spec(), status={}, meta={"generation": 1}, patch=patch)
    except kopf.TemporaryError:
        pass
    else:
        raise AssertionError("initial acceptance must yield after setting Pending")
    assert patch["status"]["phase"] == "Pending"


def test_retry_marks_spec_accepted_only():
    patch = {}
    accept_flcluster(
        spec=valid_spec(),
        status={"phase": "Pending", "observedGeneration": 1},
        meta={"generation": 1},
        patch=patch,
    )
    assert patch["status"] == {
        "phase": "Active",
        "reason": "SpecValidated",
        "message": "Specification validated; workloads are not created by this scaffold.",
        "workloadReady": False,
        "observedGeneration": 1,
    }


def test_reapplying_same_generation_is_idempotent():
    patch = {}
    accept_flcluster(
        spec=valid_spec(),
        status={"phase": "Active", "observedGeneration": 4},
        meta={"generation": 4},
        patch=patch,
    )
    assert patch == {}


def test_changed_generation_reenters_pending_then_accepts():
    first_patch = {}
    try:
        accept_flcluster(
            spec=valid_spec(),
            status={"phase": "Active", "observedGeneration": 1},
            meta={"generation": 2},
            patch=first_patch,
        )
    except kopf.TemporaryError:
        pass
    else:
        raise AssertionError("changed spec generation must persist Pending before retry")
    assert first_patch["status"]["phase"] == "Pending"
    second_patch = {}
    accept_flcluster(
        spec=valid_spec(),
        status=first_patch["status"],
        meta={"generation": 2},
        patch=second_patch,
    )
    assert second_patch["status"]["phase"] == "Active"


def test_invalid_update_cannot_remain_active():
    spec = valid_spec()
    spec["aggregationStrategy"] = "unsupported"
    patch = {}
    try:
        accept_flcluster(
            spec=spec,
            status={"phase": "Active", "observedGeneration": 1},
            meta={"generation": 2},
            patch=patch,
        )
    except kopf.PermanentError as error:
        assert "spec.aggregationStrategy" in str(error)
    else:
        raise AssertionError("invalid spec must be a permanent error")
    assert patch["status"]["phase"] == "Pending"
    assert patch["status"]["workloadReady"] is False


def test_native_kopf_mappings_persist_two_steps_and_are_idempotent():
    from kopf import Body, Patch

    from fl_operator.handlers import flcluster_acceptance_handler

    body = Body({"spec": valid_spec(), "metadata": {"generation": 3}, "status": {}})
    patch = Patch()
    import pytest

    with pytest.raises(kopf.TemporaryError):
        flcluster_acceptance_handler(
            spec=body.spec, status=body.status, meta=body.metadata, patch=patch
        )
    assert patch["status"]["phase"] == "Pending"
    persisted = Body(
        {"spec": valid_spec(), "metadata": {"generation": 3}, "status": dict(patch["status"])}
    )
    accepted_patch = Patch()
    flcluster_acceptance_handler(
        spec=persisted.spec, status=persisted.status, meta=persisted.metadata, patch=accepted_patch
    )
    assert accepted_patch["status"]["phase"] == "Active"
    accepted = Body(
        {
            "spec": valid_spec(),
            "metadata": {"generation": 3},
            "status": dict(accepted_patch["status"]),
        }
    )
    repeated_patch = Patch()
    flcluster_acceptance_handler(
        spec=accepted.spec, status=accepted.status, meta=accepted.metadata, patch=repeated_patch
    )
    assert repeated_patch == {}
