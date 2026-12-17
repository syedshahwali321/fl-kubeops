"""Behavior tests for bounded structured operator events."""

import json
import logging
from datetime import UTC, datetime, timedelta

import pytest


def test_format_event_accepts_256_codepoints_including_unicode():
    from fl_operator.event_logging import format_event

    parsed = json.loads(format_event(event="界" * 256, actor_id="a" * 256, outcome="o" * 256))
    assert len(parsed["event"]) == len(parsed["actor_id"]) == len(parsed["outcome"]) == 256


def test_format_event_fields_and_current_utc_timestamp():
    from fl_operator.event_logging import format_event

    before = datetime.now(UTC)
    record = format_event(
        event="spec_validation", actor_id="fl-kubeops-operator", outcome="pending"
    )
    after = datetime.now(UTC)
    parsed = json.loads(record)
    assert set(parsed) == {"timestamp", "event", "actor_id", "outcome"}
    assert parsed["event"] == "spec_validation"
    assert parsed["actor_id"] == "fl-kubeops-operator"
    assert parsed["outcome"] == "pending"
    timestamp = datetime.fromisoformat(parsed["timestamp"])
    assert timestamp.utcoffset() == timedelta(0)
    assert before <= timestamp <= after


class MustNotStringify:
    def __str__(self):
        raise AssertionError("must not stringify input")

    def __repr__(self):
        raise AssertionError("must not represent input")


@pytest.mark.parametrize("field", ["event", "actor_id", "outcome"])
@pytest.mark.parametrize(
    "value",
    [None, 1, True, 1.5, b"synthetic", [], {}, MustNotStringify(), "", "x" * 257, "界" * 257],
)
def test_reject_invalid_fields_without_echo(field, value):
    from fl_operator.event_logging import format_event

    fields = dict(event="spec_validation", actor_id="fl-kubeops-operator", outcome="pending")
    fields[field] = value
    with pytest.raises((TypeError, ValueError)) as caught:
        format_event(**fields)
    assert str(caught.value) == f"{field} must be a nonempty string of at most 256 codepoints"


def test_escaping_round_trips_and_single_line():
    from fl_operator.event_logging import format_event

    record = format_event(event='quote " newline \n', actor_id="é", outcome="界")
    assert "\\n" in record and "\n" not in record
    assert json.loads(record)["event"] == 'quote " newline \n'


def test_unknown_kwargs_rejected():
    from fl_operator.event_logging import format_event

    with pytest.raises(TypeError) as caught:
        format_event(event="e", actor_id="a", outcome="o", secret="synthetic-secret")
    assert "synthetic-secret" not in str(caught.value)


def test_log_event_single_info_message_and_no_exception_context(caplog):
    from fl_operator.event_logging import log_event

    logger = logging.getLogger("event-test")
    with pytest.raises(RuntimeError):
        try:
            raise RuntimeError("context")
        except RuntimeError:
            with caplog.at_level(logging.INFO, logger="event-test"):
                log_event(
                    logger,
                    event="spec_validated",
                    actor_id="fl-kubeops-operator",
                    outcome="accepted",
                )
            raise
    assert len(caplog.records) == 1
    assert caplog.records[0].levelno == logging.INFO
    assert not caplog.records[0].exc_info


def test_log_event_rejects_invalid_input_and_unknown_fields_without_emission():
    from fl_operator.event_logging import log_event

    class RecordingLogger:
        def __init__(self):
            self.messages = []

        def info(self, message, **kwargs):
            self.messages.append((message, kwargs))

    logger = RecordingLogger()
    with pytest.raises(ValueError):
        log_event(logger, event="x" * 257, actor_id="actor", outcome="pending")
    with pytest.raises(TypeError) as caught:
        log_event(
            logger,
            event="e",
            actor_id="a",
            outcome="o",
            secret="synthetic-secret",
        )
    assert "synthetic-secret" not in str(caught.value)
    assert logger.messages == []


def test_log_event_uses_one_message_argument():
    from fl_operator.event_logging import log_event

    class MessageOnlyLogger:
        def __init__(self):
            self.messages = []

        def info(self, message):
            self.messages.append(message)

    logger = MessageOnlyLogger()
    log_event(logger, event="spec_validation", actor_id="actor", outcome="pending")

    assert len(logger.messages) == 1
    assert json.loads(logger.messages[0])["outcome"] == "pending"
