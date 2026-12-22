# Local developer setup

This guide covers the configured local client and K3s smoke path. It is not a VM installation recipe: the VM operating system and access details are unspecified. Do not run this on a VM until its owner confirms those prerequisites. Commands below assume a POSIX shell, Git checkout root, Python 3.12, uv 0.13.7, Ruff 0.17.4, Docker, k3d 5.9.0 and kubectl available on `PATH`; the repo pins only versions explicitly noted in `project.toml` and `deploy/k3s/cluster-up.sh`.

## Dependency setup and local checks

Use separate environments for the components that have dependency environments. From the repository root:

```sh
cd clients
uv sync --locked --all-groups
uv run --locked pytest --cov=fl_client --cov-report=term-missing --cov-fail-under=80
uv pip check --python .venv/bin/python
cd ../operator
uv sync --locked --all-groups
PYTHONPATH=src uv run --locked pytest tests --cov=fl_operator --cov-report=term-missing --cov-fail-under=80
uv pip check --python .venv/bin/python
cd ..
make test-tools
make lint
make docs-check
```

`clients/pyproject.toml` selects the explicit PyTorch CPU wheel index (`https://download.pytorch.org/whl/cpu`); `clients/uv.lock` pins the resolved source and artifacts. The client and operator each have their own `pyproject.toml`, `uv.lock`, and hashed `requirements.lock`; the pipeline is still only a placeholder and has no dependency environment. `uv sync --locked --all-groups` uses the checked-in uv lock; do not regenerate or modify dependency versions as part of setup. No shared environment is used. Both suites run locally without a cluster; operator tests use mocked handler inputs and loggers. The operator has no installed-package build configuration, so `PYTHONPATH=src` is required.

## Build and self-check the client image

```sh
docker build -t fl-kubeops-client:local ./clients
docker run --rm --read-only --security-opt=no-new-privileges --cap-drop=ALL fl-kubeops-client:local
```

The Dockerfile itself checks that imported torch reports exactly `2.15.0+cpu` during build. The runtime command should print `selfcheck: ok`, Python and torch versions, and `cuda: unavailable`. The image uses UID/GID 10001; the Kubernetes Jobs additionally set `runAsNonRoot`, `readOnlyRootFilesystem`, `allowPrivilegeEscalation: false`, drop all capabilities, and use `RuntimeDefault` seccomp. No patient data or credentials belong in the image or build context.

## Create cluster and run smoke

This is a manual live path and is not CI-gated. CI runs only the explicitly offline smoke check below; offline success is not live acceptance.

```sh
make cluster-up
export KUBECONFIG="$HOME/.kube/fl-kubeops.config"
kubectl get nodes -o wide
k3d image import fl-kubeops-client:local -c fl-kubeops
SMOKE_LIVE=1 make smoke
```

The image import is a local Docker-to-k3d operation and must use the repository image name and the managed cluster name before a live smoke run. It is not part of the manifest-only/offline checks below. The default walkthrough uses the default cluster name `fl-kubeops` and its managed kubeconfig; selecting that kubeconfig explicitly prevents `kubectl` or smoke from using a pre-existing current context.

For a network-free, manifest-only check, use the smoke script with kubectl unavailable; the script then performs its built-in checks for the four Jobs and required security settings. This check does not import an image, contact Kubernetes, or run a workload:

```sh
SMOKE_LIVE=0 KUBECTL_BIN=__missing__ make smoke
```

With kubectl installed, plain `make smoke` also runs `kubectl apply --dry-run=client`, which may contact the configured API server to fetch its schema; it is not guaranteed to be offline. A live run requires the cluster, matching kubeconfig, and the local image imported into the matching k3d cluster. The primary walkthrough above performs the import before the live command.

```sh
K3D_CLUSTER_NAME=fl-kubeops-dev KUBECONFIG_PATH="$HOME/.kube/fl-kubeops-dev.config" make cluster-up
export KUBECONFIG="$HOME/.kube/fl-kubeops-dev.config"
k3d image import fl-kubeops-client:local -c fl-kubeops-dev
K3D_CLUSTER_NAME=fl-kubeops-dev KUBECONFIG_PATH="$HOME/.kube/fl-kubeops-dev.config" SMOKE_LIVE=1 make smoke
```

The custom example keeps the same `K3D_CLUSTER_NAME` and `KUBECONFIG_PATH` for cluster creation and smoke; it also uses the same cluster name for image import. Import to the cluster (all its nodes), not only the host Docker daemon. The live smoke applies four restricted Jobs, waits for completion and distinct node placement, checks each self-check log, then deletes the resources it applied.

`cluster-up.sh` exports the cluster kubeconfig to `$HOME/.kube/fl-kubeops.config` by default, directory mode `0700`, file mode `0600`. It refuses to overwrite an unmanaged kubeconfig. To use a different private location, set `KUBECONFIG_PATH` consistently for the bootstrap command and subsequent kubectl/smoke commands, for example:

```sh
export K3D_CLUSTER_NAME=fl-kubeops-dev
export KUBECONFIG_PATH="$HOME/.kube/fl-kubeops-dev.config"
export KUBECONFIG="$KUBECONFIG_PATH"
make cluster-up
k3d image import fl-kubeops-client:local -c "$K3D_CLUSTER_NAME"
SMOKE_LIVE=1 make smoke
```

When using custom values, pass the same `K3D_CLUSTER_NAME` and `KUBECONFIG_PATH` to teardown as well:

```sh
K3D_CLUSTER_NAME=fl-kubeops-dev KUBECONFIG_PATH="$HOME/.kube/fl-kubeops-dev.config" make cluster-down
```

Do not loosen kubeconfig permissions or share it; it grants cluster access. Keep credentials out of shell history and repository files.

## Teardown

```sh
make cluster-down
```

The default teardown removes the managed `fl-kubeops` cluster and `$HOME/.kube/fl-kubeops.config`. For a custom cluster, use the matching values shown above; the teardown script is guarded and removes only the managed local cluster and its managed kubeconfig. Verify the cluster has been removed before reusing a similarly named environment.

## Scope and acceptance status

The live smoke checks a client CPU readiness workload. The operator already provides an FLCluster CRD, spec validation, a kopf acceptance scaffold and lifecycle JSON logging, with mocked unit tests. It creates no workloads and performs no training or round orchestration; `Active` means spec acceptance and `workloadReady` remains false. Dataset path validation checks syntax only and does not prove host filesystem locality. End-to-end FL training, Flower SecAgg+ integration, Kubeflow Pipelines, and MLflow are **not implemented**. Flower SecAgg+ is a chosen design only. A successful local run is not a clean-VM acceptance result or hosted-CI result. The VM environment and non-author clean-VM walkthrough remain prerequisites; hosted CI results require an actual authorized workflow run. See `compatibility-matrix.md` for proposed SRS amendments (not advisor-approved).
