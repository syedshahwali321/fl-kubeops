#!/usr/bin/env bash
set -Eeuo pipefail

readonly CLUSTER_NAME="${K3D_CLUSTER_NAME:-fl-kubeops}"
readonly K3D_VERSION="v5.9.0"
readonly K3S_IMAGE="rancher/k3s:v1.36.6-k3s1"
readonly KUBECONFIG_PATH="${KUBECONFIG_PATH:-${HOME}/.kube/${CLUSTER_NAME}.config}"
readonly KUBECONFIG_MARKER="${KUBECONFIG_PATH}.fl-kubeops-managed"
readonly K3S_VERSION="v1.36.6+k3s1"
K3D_BIN="${K3D_BIN:-k3d}"
KUBECTL_BIN="${KUBECTL_BIN:-kubectl}"
TEMP_KUBECONFIG=""

cleanup() {
    if [[ -n "${TEMP_KUBECONFIG}" && -e "${TEMP_KUBECONFIG}" ]]; then
        rm -f -- "${TEMP_KUBECONFIG}"
    fi
}
trap cleanup EXIT

fail() {
    printf 'cluster-up: %s\n' "$1" >&2
    exit 1
}

require_command() {
    local command_name="$1"
    command -v "${command_name}" >/dev/null 2>&1 || fail "required command '${command_name}' was not found; install it before retrying"
}

cluster_exists() {
    local clusters
    if ! clusters="$(${K3D_BIN} cluster list --no-headers 2>/dev/null)"; then
        fail "could not inspect k3d clusters; refusing to create or reuse '${CLUSTER_NAME}'"
    fi
    awk -v expected="${CLUSTER_NAME}" '$1 == expected { found = 1 } END { exit !found }' <<<"${clusters}"
}

check_k3d_version() {
    local version_output
    version_output="$(${K3D_BIN} version 2>/dev/null || true)"
    grep -Eq "(^|[[:space:]])${K3D_VERSION}([[:space:]]|$)" <<<"${version_output}" \
        || fail "k3d ${K3D_VERSION} is required (found: ${version_output:-unknown})"
}

write_kubeconfig() {
    local kubeconfig_dir
    kubeconfig_dir="$(dirname -- "${KUBECONFIG_PATH}")"
    if [[ -e "${KUBECONFIG_PATH}" && ! -e "${KUBECONFIG_MARKER}" ]]; then
        fail "refusing to overwrite unmanaged kubeconfig '${KUBECONFIG_PATH}'"
    fi
    install -d -m 700 -- "${kubeconfig_dir}"
    TEMP_KUBECONFIG="$(mktemp "${KUBECONFIG_PATH}.tmp.XXXXXX")"
    umask 077
    "${K3D_BIN}" kubeconfig get "${CLUSTER_NAME}" >"${TEMP_KUBECONFIG}" \
        || fail "could not export kubeconfig for cluster '${CLUSTER_NAME}'"
    chmod 600 "${TEMP_KUBECONFIG}"
    mv -f -- "${TEMP_KUBECONFIG}" "${KUBECONFIG_PATH}"
    TEMP_KUBECONFIG=""
    chmod 600 "${KUBECONFIG_PATH}"
    printf '%s\n' "${CLUSTER_NAME}" >"${KUBECONFIG_MARKER}"
    chmod 600 "${KUBECONFIG_MARKER}"
}

validate_cluster() {
    local node_count ready_count version_count label_count hospital
    node_count="$(${KUBECTL_BIN} --kubeconfig "${KUBECONFIG_PATH}" get nodes --no-headers | wc -l)"
    [[ "${node_count}" -eq 5 ]] || fail "expected 5 nodes (1 server + 4 agents), found ${node_count}"
    ready_count="$(${KUBECTL_BIN} --kubeconfig "${KUBECONFIG_PATH}" get nodes --no-headers | awk '$2 == "Ready" { count++ } END { print count + 0 }')"
    [[ "${ready_count}" -eq 5 ]] || fail "expected 5 Ready nodes, found ${ready_count}"
    version_count="$(${KUBECTL_BIN} --kubeconfig "${KUBECONFIG_PATH}" get nodes --no-headers | awk -v expected="${K3S_VERSION}" '$NF == expected { count++ } END { print count + 0 }')"
    [[ "${version_count}" -eq 5 ]] || fail "expected 5 nodes on ${K3S_VERSION}, found ${version_count}"
    for hospital in h1 h2 h3 h4; do
        label_count="$(${KUBECTL_BIN} --kubeconfig "${KUBECONFIG_PATH}" get nodes -l "fl-kubeops.io/hospital=${hospital}" --no-headers | wc -l)"
        [[ "${label_count}" -eq 1 ]] || fail "expected exactly one node labeled fl-kubeops.io/hospital=${hospital}, found ${label_count}"
    done
}

require_command docker
require_command "${K3D_BIN}"
require_command "${KUBECTL_BIN}"
check_k3d_version

docker info >/dev/null 2>&1 || fail "Docker daemon is unavailable; start Docker and retry"

if cluster_exists; then
    printf "cluster-up: cluster '%s' already exists; refreshing kubeconfig\n" "${CLUSTER_NAME}"
else
    printf "cluster-up: creating '%s' with 1 server and 4 agents\n" "${CLUSTER_NAME}"
    "${K3D_BIN}" cluster create "${CLUSTER_NAME}" \
        --servers 1 \
        --agents 4 \
        --image "${K3S_IMAGE}" \
        --k3s-arg '--node-label=fl-kubeops.io/hospital=h1@agent:0' \
        --k3s-arg '--node-label=fl-kubeops.io/hospital=h2@agent:1' \
        --k3s-arg '--node-label=fl-kubeops.io/hospital=h3@agent:2' \
        --k3s-arg '--node-label=fl-kubeops.io/hospital=h4@agent:3' \
        || fail "k3d could not create cluster '${CLUSTER_NAME}'"
fi

write_kubeconfig
export KUBECONFIG="${KUBECONFIG_PATH}"
[[ "$(stat -c '%a' "${KUBECONFIG_PATH}")" == "600" ]] \
    || fail "kubeconfig '${KUBECONFIG_PATH}' does not have mode 0600"

"${KUBECTL_BIN}" --kubeconfig "${KUBECONFIG_PATH}" wait --for=condition=Ready nodes --all --timeout=120s \
    || fail "cluster '${CLUSTER_NAME}' did not make all nodes Ready"
validate_cluster

printf 'cluster-up: ready; kubeconfig=%s\n' "${KUBECONFIG_PATH}"
