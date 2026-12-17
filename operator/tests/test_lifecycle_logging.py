"""Lifecycle audit events use fixed, non-sensitive structured fields."""

import json
import logging

import kopf
import pytest

from fl_operator.handlers import accept_flcluster, flcluster_acceptance_handler


class RecordingLogger:
    def __init__(self):
        self.messages = []

    def info(self, message):
        self.messages.append(message)


def valid_spec():
    return {
        "clients": [{"nodeName": f"h{i}", "datasetPath": "/synthetic"} for i in range(1, 5)],
        "aggregationStrategy": "fedavg",
    }


def events(logger):
    return [json.loads(message) for message in logger.messages]


def assert_event(record, *, event, outcome):
    assert set(record) == {"timestamp", "event", "actor_id", "outcome"}
    assert record["event"] == event
    assert record["actor_id"] == "fl-kubeops-operator"
    assert record["outcome"] == outcome


def test_pending_transition_logs_fixed_event():
    logger = RecordingLogger()
    patch = {}

    try:
        accept_flcluster(
            spec=valid_spec(),
            status={},
            meta={"generation": 1},
            patch=patch,
            logger=logger,
        )
    except kopf.TemporaryError:
        pass
    else:
        raise AssertionError("initial acceptance must yield after setting Pending")

    assert patch["status"]["phase"] == "Pending"
    assert len(events(logger)) == 1
    assert_event(events(logger)[0], event="spec_validation", outcome="pending")


def test_accepted_transition_logs_fixed_event():
    logger = RecordingLogger()
    patch = {}

    accept_flcluster(
        spec=valid_spec(),
        status={"phase": "Pending", "observedGeneration": 1},
        meta={"generation": 1},
        patch=patch,
        logger=logger,
    )

    assert patch["status"]["phase"] == "Active"
    assert patch["status"]["reason"] == "SpecValidated"
    assert patch["status"]["workloadReady"] is False
    assert len(events(logger)) == 1
    assert_event(events(logger)[0], event="spec_validated", outcome="accepted")


def test_rejected_spec_logs_fixed_event():
    logger = RecordingLogger()
    spec = valid_spec()
    spec["aggregationStrategy"] = "synthetic-secret-strategy"
    patch = {}

    try:
        accept_flcluster(
            spec=spec,
            status={},
            meta={"generation": 1},
            patch=patch,
            logger=logger,
        )
    except kopf.PermanentError as error:
        assert "spec.aggregationStrategy" in str(error)
    else:
        raise AssertionError("invalid spec must be a permanent error")

    assert patch["status"]["phase"] == "Pending"
    assert patch["status"]["reason"] == "ValidationFailed"
    assert patch["status"]["workloadReady"] is False
    assert len(events(logger)) == 1
    assert_event(events(logger)[0], event="spec_validation", outcome="rejected")


def test_same_generation_retry_emits_no_duplicate_event():
    logger = RecordingLogger()
    patch = {}

    accept_flcluster(
        spec=valid_spec(),
        status={"phase": "Active", "observedGeneration": 4},
        meta={"generation": 4},
        patch=patch,
        logger=logger,
    )

    assert patch == {}
    assert logger.messages == []


def test_changed_generation_emits_pending_then_accepted():
    logger = RecordingLogger()
    pending_patch = {}

    with pytest.raises(kopf.TemporaryError):
        accept_flcluster(
            spec=valid_spec(),
            status={"phase": "Active", "observedGeneration": 1},
            meta={"generation": 2},
            patch=pending_patch,
            logger=logger,
        )

    accepted_patch = {}
    accept_flcluster(
        spec=valid_spec(),
        status=pending_patch["status"],
        meta={"generation": 2},
        patch=accepted_patch,
        logger=logger,
    )

    assert pending_patch["status"]["observedGeneration"] == 2
    assert accepted_patch["status"]["phase"] == "Active"
    assert [event["outcome"] for event in events(logger)] == ["pending", "accepted"]
    assert_event(events(logger)[0], event="spec_validation", outcome="pending")
    assert_event(events(logger)[1], event="spec_validated", outcome="accepted")


def test_kopf_body_patch_and_injected_logger_receive_transition_events():
    from kopf import Body, Patch

    logger = RecordingLogger()
    body = Body({"spec": valid_spec(), "metadata": {"generation": 3}, "status": {}})
    pending_patch = Patch()

    with pytest.raises(kopf.TemporaryError):
        flcluster_acceptance_handler(
            spec=body.spec,
            status=body.status,
            meta=body.metadata,
            patch=pending_patch,
            logger=logger,
        )

    accepted_body = Body(
        {
            "spec": valid_spec(),
            "metadata": {"generation": 3},
            "status": dict(pending_patch["status"]),
        }
    )
    accepted_patch = Patch()
    flcluster_acceptance_handler(
        spec=accepted_body.spec,
        status=accepted_body.status,
        meta=accepted_body.metadata,
        patch=accepted_patch,
        logger=logger,
    )

    assert accepted_patch["status"]["phase"] == "Active"
    assert [event["outcome"] for event in events(logger)] == ["pending", "accepted"]


def test_missing_injected_logger_uses_module_logger(caplog):
    with caplog.at_level(logging.INFO, logger="fl_operator.handlers"):
        with pytest.raises(kopf.TemporaryError):
            accept_flcluster(spec=valid_spec(), status={}, meta={"generation": 1}, patch={})

    records = [json.loads(record.getMessage()) for record in caplog.records]
    assert len(records) == 1
    assert_event(records[0], event="spec_validation", outcome="pending")


def test_fedprox_is_accepted_and_logged():
    logger = RecordingLogger()
    spec = valid_spec()
    spec["aggregationStrategy"] = "fedprox"
    patch = {}

    accept_flcluster(
        spec=spec,
        status={"phase": "Pending", "observedGeneration": 7},
        meta={"generation": 7},
        patch=patch,
        logger=logger,
    )

    assert patch["status"]["phase"] == "Active"
    assert patch["status"]["reason"] == "SpecValidated"
    assert patch["status"]["workloadReady"] is False
    assert_event(events(logger)[0], event="spec_validated", outcome="accepted")


@pytest.mark.parametrize(
    "case",
    [
        "missing-node-name",
        "malformed-node-name",
        "negative-client-count",
        "zero-clients",
        "three-clients",
        "five-clients",
        "duplicate-node-name",
        "uri-path",
        "unc-path",
    ],
)
def test_invalid_spec_regressions_emit_only_rejection_event(case):
    logger = RecordingLogger()
    spec = valid_spec()
    if case == "missing-node-name":
        del spec["clients"][0]["nodeName"]
    elif case == "malformed-node-name":
        spec["clients"][0]["nodeName"] = None
    elif case == "negative-client-count":
        spec["clients"] = -1
    elif case == "zero-clients":
        spec["clients"] = []
    elif case == "three-clients":
        spec["clients"] = spec["clients"][:3]
    elif case == "five-clients":
        spec["clients"].append({"nodeName": "h5", "datasetPath": "/synthetic"})
    elif case == "duplicate-node-name":
        spec["clients"][1]["nodeName"] = spec["clients"][0]["nodeName"]
    elif case == "uri-path":
        spec["clients"][0]["datasetPath"] = "nfs://server/share"
    elif case == "unc-path":
        spec["clients"][0]["datasetPath"] = r"\\server\share"

    patch = {}
    with pytest.raises(kopf.PermanentError):
        accept_flcluster(
            spec=spec,
            status={},
            meta={"generation": 1},
            patch=patch,
            logger=logger,
        )

    assert patch["status"]["phase"] == "Pending"
    assert patch["status"]["workloadReady"] is False
    assert len(events(logger)) == 1
    assert_event(events(logger)[0], event="spec_validation", outcome="rejected")


def test_rejected_spec_sentinel_never_reaches_log_status_or_error():
    sentinel = "synthetic-private-sentinel"
    logger = RecordingLogger()
    spec = valid_spec()
    spec["clients"][0]["datasetPath"] = f"file:///{sentinel}/patient-data"
    patch = {}
    error_text = ""

    try:
        accept_flcluster(
            spec=spec,
            status={},
            meta={"generation": 1, "name": sentinel, "uid": sentinel},
            patch=patch,
            logger=logger,
        )
    except kopf.PermanentError as error:
        error_text = str(error)
    else:
        raise AssertionError("URI dataset path must be rejected")

    output = " ".join(logger.messages) + repr(patch["status"]) + error_text
    assert sentinel not in output
    assert "patient-data" not in output
    assert_event(events(logger)[0], event="spec_validation", outcome="rejected")
