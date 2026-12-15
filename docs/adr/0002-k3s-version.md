# ADR 0002: Local K3s version

- **Status:** Accepted project constraint; clean-VM acceptance remains pending.
- **Decision:** Use K3s `v1.36.6+k3s1` in local development, one server plus four agents, provisioned through k3d `v5.9.0` with image `rancher/k3s:v1.36.6-k3s1`.
- **Context:** The platform's local test environment needs four separate simulated hospital nodes. `deploy/k3s/cluster-up.sh` pins k3d and the K3s image, labels the four agents `h1`–`h4`, and checks node count/readiness/version.
- **Consequences:** Use `make cluster-up` and `make cluster-down`; kubeconfig is written under `$HOME/.kube` by default with mode `0600`, and the parent directory is mode `0700`. An existing unmanaged kubeconfig is not overwritten. Docker must be available. `kubectl` is required but its version is not pinned by this repo.
- **Evidence boundary:** The script validates the expected cluster; this does not imply that any arbitrary VM is prepared or that clean-VM acceptance has passed. The exact VM OS, network, and access details remain open. No VM-specific provisioning recipe is specified.
- **Not implied:** This cluster foundation does not implement FL training, operator/CRD behavior, Flower SecAgg+ integration, Kubeflow, or MLflow.
