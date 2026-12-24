# Contributing to FL-KubeOps

## Scope
Sprint 1 establishes the local K3s/client foundation. Keep training, datasets, registries, and hosted deployments out of this sprint's changes.

## Before opening a pull request

```sh
make docs-check
make test-tools
make lint
```

For client changes, run the locked suite with the coverage floor:

```sh
cd clients
uv run --locked pytest --cov=fl_client --cov-report=term-missing --cov-fail-under=80
```

Keep component environments and lockfiles separate. Do not commit credentials, patient data, or generated documentation edits made outside `project.toml`; run `make docs` after changing project facts or task evidence.

## Pull requests

Use a focused branch and explain the evidence and limitations. All required GitHub checks and an approving review must pass before merging to `main`. Do not merge synthetic negative controls or temporary verification branches.
