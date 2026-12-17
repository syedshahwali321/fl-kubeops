"""FLCluster spec-acceptance handler; no workload resources are created."""

import logging

import kopf

from fl_operator.event_logging import log_event
from fl_operator.validation import SpecValidationError, validate_spec

MESSAGE = "Specification validated; workloads are not created by this scaffold."
_LOGGER = logging.getLogger(__name__)


def _log_lifecycle_event(logger, *, event, outcome):
    log_event(
        _LOGGER if logger is None else logger,
        event=event,
        actor_id="fl-kubeops-operator",
        outcome=outcome,
    )


def _set_status(patch, **fields):
    patch.setdefault("status", {}).update(fields)


def accept_flcluster(*, spec, status, meta, patch, logger=None, **_kwargs):
    generation = meta.get("generation")
    phase = status.get("phase")
    observed_generation = status.get("observedGeneration")

    try:
        validate_spec(spec)
    except SpecValidationError as error:
        _set_status(
            patch,
            phase="Pending",
            reason="ValidationFailed",
            message=str(error),
            workloadReady=False,
        )
        _log_lifecycle_event(logger, event="spec_validation", outcome="rejected")
        raise kopf.PermanentError(str(error)) from error

    if phase == "Active" and observed_generation == generation:
        return

    if phase != "Pending" or observed_generation != generation:
        _set_status(
            patch,
            phase="Pending",
            reason="SpecValidationInProgress",
            message="Specification validation is in progress.",
            workloadReady=False,
            observedGeneration=generation,
        )
        _log_lifecycle_event(logger, event="spec_validation", outcome="pending")
        raise kopf.TemporaryError("Persist Pending status before acceptance.", delay=0)

    _set_status(
        patch,
        phase="Active",
        reason="SpecValidated",
        message=MESSAGE,
        workloadReady=False,
        observedGeneration=generation,
    )
    _log_lifecycle_event(logger, event="spec_validated", outcome="accepted")


@kopf.on.create(group="fl.kubeops.io", version="v1alpha1", plural="flclusters")
@kopf.on.update(group="fl.kubeops.io", version="v1alpha1", plural="flclusters")
@kopf.on.resume(group="fl.kubeops.io", version="v1alpha1", plural="flclusters")
def flcluster_acceptance_handler(spec, status, meta, patch, logger=None, **kwargs):
    """Accept the spec in separate persisted Pending then Active steps."""
    return accept_flcluster(
        spec=spec, status=status, meta=meta, patch=patch, logger=logger, **kwargs
    )
