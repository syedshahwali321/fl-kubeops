"""Format operator events as a single JSON record.

Callers must use fixed nonsensitive values. Production integration uses actor
``fl-kubeops-operator``, events ``spec_validation`` / ``spec_validated``, and
outcomes ``pending`` / ``accepted`` / ``rejected``. The formatter cannot identify
secrets placed inside approved string fields. The 256-codepoint bound is a local
policy, not an SRS mandate. This module supplies neither an immutable sink nor
full NFR-S04 compliance.
"""

import json
from datetime import UTC, datetime


def format_event(*, event: str, actor_id: str, outcome: str) -> str:
    """Return only timestamp, event, actor_id and outcome, without a newline."""
    fields = {"event": event, "actor_id": actor_id, "outcome": outcome}
    for name, value in fields.items():
        if not isinstance(value, str) or not value or len(value) > 256:
            raise (TypeError if not isinstance(value, str) else ValueError)(
                f"{name} must be a nonempty string of at most 256 codepoints"
            )
    return json.dumps(
        {
            "timestamp": datetime.now(UTC).isoformat(),
            "event": event,
            "actor_id": actor_id,
            "outcome": outcome,
        }
    )


def log_event(logger, *, event: str, actor_id: str, outcome: str) -> None:
    """Emit one INFO record containing a formatted event."""
    logger.info(format_event(event=event, actor_id=actor_id, outcome=outcome))
