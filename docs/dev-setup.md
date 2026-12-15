# Local developer setup

This guide covers the configured local client and K3s smoke path. It is not a VM installation recipe: the VM operating system and access details are unspecified. Do not run this on a VM until its owner confirms those prerequisites. Commands below assume a POSIX shell, Git checkout root, Python 3.12, uv 0.13.7, Ruff 0.17.4, Docker, k3d 5.9.0 and kubectl available on `PATH`; the repo pins only versions explicitly noted in `project.toml` and `deploy/k3s/cluster-up.sh`.

## Dependency setup and local checks

Use separate environments per component. From the repository root:

```sh
cd clients
uv sync --locked
uv run pytest
cd ../operator
uv sync --locked
uv run pytest
cd ..
make test-tools
make lint
make docs-check
```

`clients/pyproject.toml` selects the explicit PyTorch CPU wheel index (`https://download.pytorch.org/whl/cpu`); `clients/uv.lock` pins the resolved source and artifacts. Each component has its own `pyproject.toml`, `uv.lock`, and hashed `requirements.lock`. `uv sync --locked` uses the checked-in uv lock; do not regenerate or modify dependency versions as part of setup. No shared environment is used. The current operator package is dependency scaffolding only; there is no operator behavior to validate.

## Build and self-check the client image

```sh
docker build -t fl-kubeops-client:local ./clients
docker run --rm --read-only --security-opt=no-new-privileges --cap-drop=ALL fl-kubeops-client:local
```

The Dockerfile itself checks that imported torch reports exactly `2.15.0+cpu` during build. The runtime command should print `selfcheck: ok`, Python and torch versions, and `cuda: unavailable`. The image uses UID/GID 10001; the Kubernetes Jobs additionally set `runAsNonRoot`, `readOnlyRootFilesystem`, `allowPrivilegeEscalation: false`, drop all capabilities, and use `RuntimeDefault` seccomp. No patient data or credentials belong in the image or build context.

## Create cluster and run smoke

```sh
make cluster-up
kubectl get nodes -o wide
make smoke
```

For a network-free manifest-structure check, use the smoke script with kubectl unavailable; the script then performs its built-in checks for the four Jobs and required security settings:

```sh
KUBECTL_BIN=fl-kubeops-kubectl-not-installed make smoke
```

With kubectl installed, plain `make smoke` also runs `kubectl apply --dry-run=client`, which may contact the configured API server to fetch its schema; it is not guaranteed to be offline. A live run requires the cluster and matching kubeconfig:

```sh
SMOKE_LIVE=1 make smoke
```

If the local Docker image is not already available in every k3d node, import it before live smoke:

```sh
k3d image import fl-kubeops-client:local -c fl-kubeops
```

This example uses the script's default cluster name. If `K3D_CLUSTER_NAME` was set for `make cluster-up`, use that same name for `-c`. Import to the cluster (all its nodes), not only the host Docker daemon. The live smoke applies four restricted Jobs, waits for completion and distinct node placement, checks each self-check log, then deletes the resources it applied.

`cluster-up.sh` exports the cluster kubeconfig to `$HOME/.kube/fl-kubeops.config` by default, directory mode `0700`, file mode `0600`. It refuses to overwrite an unmanaged kubeconfig. To use a different private location, set `KUBECONFIG_PATH` consistently for the bootstrap command and subsequent kubectl/smoke commands, for example:

```sh
KUBECONFIG_PATH="$HOME/.kube/fl-kubeops.config" make cluster-up
export KUBECONFIG="$HOME/.kube/fl-kubeops.config"
```

Do not loosen kubeconfig permissions or share it; it grants cluster access. Keep credentials out of shell history and repository files.

## Teardown

```sh
make cluster-down
```

The teardown script is guarded and removes the managed local cluster and its managed kubeconfig. Verify the cluster has been removed before reusing a similarly named environment.

## Scope and acceptance status

This workflow verifies a client readiness smoke workload, not federated learning. End-to-end FL training, operator/CRD behavior, Flower SecAgg+ integration, Kubeflow Pipelines, and MLflow are **not implemented**. A successful local run is not a clean-VM acceptance result or hosted-CI result. The VM environment and non-author clean-VM walkthrough remain prerequisites; hosted CI results require an actual authorized workflow run. See `compatibility-matrix.md` for proposed SRS amendments (not advisor-approved).
