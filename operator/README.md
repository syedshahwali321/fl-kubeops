# FL-KubeOps Operator scaffold

This scaffold defines and validates the `FLCluster` custom resource and records
specification acceptance status. It does not create client pods, jobs, model
objects, or federation rounds.

## Resource API

The namespaced resource uses `apiVersion: fl.kubeops.io/v1alpha1` and
`kind: FLCluster`. The CRD manifest is `deploy/k3s/flcluster-crd.yaml`. A valid
`spec` has exactly four clients, each with a unique `nodeName` matching
Kubernetes DNS subdomain syntax and an absolute POSIX `datasetPath`, plus a
required `aggregationStrategy` of `fedavg` or `fedprox`:

```yaml
apiVersion: fl.kubeops.io/v1alpha1
kind: FLCluster
metadata:
  name: example
  namespace: fl-system
spec:
  clients:
    - nodeName: h1
      datasetPath: /var/lib/fl-client/data/h1
    - nodeName: h2
      datasetPath: /var/lib/fl-client/data/h2
    - nodeName: h3
      datasetPath: /var/lib/fl-client/data/h3
    - nodeName: h4
      datasetPath: /var/lib/fl-client/data/h4
  aggregationStrategy: fedavg
```

The pure Python validator checks the path's syntax only. It does not inspect the
filesystem or determine whether an absolute path resolves to local storage,
a network mount, or a symlink. Relative paths, URI forms, and UNC paths are
rejected; an ordinary POSIX path may contain literal backslash characters.
NFR-C01 locality remains an operational requirement to verify on the hospital
node.

## Status and handler behavior

Create, update, and resume callbacks validate the spec. A valid new or changed
spec first patches `status.phase` to `Pending`; a Kopf temporary retry then
records `Active`, `reason: SpecValidated`, and `workloadReady: false`. The
message is `Specification validated; workloads are not created by this scaffold.`
The observed generation makes repeated handling of the same accepted spec
idempotent. An invalid spec raises a permanent handler error with a safe,
field-specific message and cannot be left marked `Active` by this callback.

## Lifecycle logging

The handlers emit one JSON event for each actual lifecycle transition, with
only `timestamp`, `event`, `actor_id`, and `outcome` fields. The fixed runtime
actor is `fl-kubeops-operator`: entering `Pending` emits
`spec_validation` / `pending`, accepting a valid spec emits
`spec_validated` / `accepted`, and rejecting an invalid spec emits
`spec_validation` / `rejected`. Reapplying an already accepted generation
emits no duplicate event; a changed generation emits a new pending event and
then an accepted event on retry. The event formatter uses Kopf's injected
logger when available and the ordinary module logger for direct handler calls.
Resource bodies, dataset paths, metadata, exception text, and secrets are not
included in these records. This lifecycle logging does not provide an
immutable audit sink or complete the broader NFR-S04 audit requirement.

These status transitions are covered with direct handler calls, Kopf's `Body`
and `Patch` mappings, and mocked persisted status. The test does not exercise
Kubernetes API persistence, structural schema enforcement by an API server, or
an installed operator deployment.

## Local checks

With the repository's preinstalled operator environment:

```sh
PYTHONPATH=operator/src operator/.venv/bin/python -m pytest \
  operator/tests -q --cov=fl_operator --cov-report=term-missing
```

The CRD schema applies DNS subdomain syntax and uniqueness for `nodeName`
using the Kubernetes list-map schema extension. The CRD test uses a deliberately
limited test-side evaluator for the OpenAPI schema fields present in this
contract. It is not a Kubernetes schema validator, and passing it does not
demonstrate API-server acceptance.

## Design references

- [Kubernetes resource names](https://kubernetes.io/docs/concepts/overview/working-with-objects/names/) defines DNS subdomain syntax and length rules used for `nodeName`.
- [Kubernetes Node names](https://kubernetes.io/docs/concepts/architecture/nodes/) requires Node names to be valid DNS subdomains.
- [CustomResourceDefinition schema documentation](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definitions/) documents structural schemas, the status subresource, and map-list key uniqueness semantics used by the CRD.
