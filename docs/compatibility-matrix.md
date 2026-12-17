# Compatibility and implementation status

This matrix records repository constraints, not a claim that every environment has been independently validated. Provenance is the checked-in configuration and evidence noted below.

| Component | Required / pinned | Evidence and status |
|---|---|---|
| Python | 3.12 (`>=3.12,<3.13`) | `clients/pyproject.toml`, `operator/pyproject.toml`; client tests assert 3.12. Runtime self-check supports only 3.12. |
| PyTorch | `torch==2.15.0`, CPU build; expected runtime string `2.15.0+cpu` | Client `pyproject.toml` routes torch to the explicit `https://download.pytorch.org/whl/cpu` index; `uv.lock` records the source; Dockerfile build assertion checks `2.15.0+cpu`. This does not imply a host install has been tested. |
| Dependency tooling | `uv==0.13.7`; exact pins and hashed `requirements.lock` for the client and operator | The client and operator each have a `pyproject.toml`, `uv.lock`, and `requirements.lock`; `project.toml` records the chosen generator (`uv pip compile --generate-hashes`). The pipeline is still only a placeholder and has no dependency environment. Never share component environments. |
| Lint | Ruff `0.17.4` | `ruff.toml`, `project.toml`; run `make lint`. |
| Tests | pytest `9.2.0`, pytest-cov `7.1.0` | Client and operator dependency groups; run both locked suites with coverage as shown in `dev-setup.md` (`PYTHONPATH=src` is required for the operator). Client tests and mocked operator unit tests exist; the pipeline has no dependency/test environment. |
| Container base | `python:3.12-slim-bookworm@sha256:1475c4f5b6bcb7d35e57661d6f5d7429ec4041275633c15f2b49350ac898276d` | `clients/Dockerfile`; digest is pinned. Image build has an in-build CPU torch assertion. |
| Docker | Docker daemon required | `deploy/k3s/cluster-up.sh` checks `docker info`; Docker is also required for image build and k3d. No Docker Engine version is pinned by repository configuration. |
| k3d | `v5.9.0` | `deploy/k3s/cluster-up.sh` requires exact version. |
| K3s | `v1.36.6+k3s1` | Cluster script pins `rancher/k3s:v1.36.6-k3s1` and validates all node versions. |
| kubectl | Required; no version pin in repo | Cluster and smoke scripts invoke `kubectl`; no repository-enforced kubectl version. |

## Evidence boundary

The client readiness self-check and its unit tests exist. Existing recorded live-cluster evidence is summarized in `FYP-HANDOFF.md`; this document's checks are run in the current environment only when their outputs are explicitly reported. The operator provides an FLCluster CRD, spec validation, a kopf acceptance scaffold and lifecycle JSON logging, with mocked unit tests. It creates no workloads and performs no training or round orchestration; `Active` means spec acceptance with `workloadReady=false`. Dataset path checks validate syntax only and do not prove host filesystem locality. The client only provides a CPU readiness self-check. The following are **not implemented**: end-to-end federated-learning training, Flower SecAgg+ integration, Kubeflow Pipelines, and MLflow. ADR 0003 selects Flower SecAgg+ as a future design; it is not a working integration.

CI smoke is explicitly offline-only. Offline success is not live acceptance; the manual live path in `dev-setup.md` is not CI-gated.

## Proposed SRS amendments (not approved)

For advisor/team review only. No source SRS document has been edited, and none of these proposals is represented as advisor-approved:

- Correct stale statements that Sprints 1–5 are complete and that the CI scaffold already exists; report status from the repository and acceptance evidence.
- Clarify quorum as at least 3 of 4 clients (75%), tolerating one dropout, wherever SRS wording conflicts.
- State the constrained Python 3.12 and K3s `v1.36.6+k3s1` development compatibility requirements, while distinguishing required design from tested host deployment.
- Separate implementation, test evidence, and acceptance/approval status; file presence or a selected library is not acceptance or integration.

## Unresolved prerequisites

The VM operating system, access method, network, and resource environment remain unspecified. A clean-VM walkthrough and any VM-specific setup commands require those facts and a named reviewer. Hosted CI has not been established as passing merely by local checks.
