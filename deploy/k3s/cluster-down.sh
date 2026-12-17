#!/usr/bin/env bash
set -Eeuo pipefail

readonly CLUSTER_NAME="${K3D_CLUSTER_NAME:-fl-kubeops}"
readonly K3D_VERSION="v5.9.0"
readonly KUBECONFIG_PATH="${KUBECONFIG_PATH:-${HOME}/.kube/${CLUSTER_NAME}.config}"
readonly KUBECONFIG_MARKER="${KUBECONFIG_PATH}.fl-kubeops-managed"
K3D_BIN="${K3D_BIN:-k3d}"

fail() {
    printf 'cluster-down: %s\n' "$1" >&2
    exit 1
}

check_k3d_version() {
    local version_output
    version_output="$(${K3D_BIN} version 2>/dev/null || true)"
    grep -Eq "(^|[[:space:]])${K3D_VERSION}([[:space:]]|$)" <<<"${version_output}" \
        || fail "k3d ${K3D_VERSION} is required (found: ${version_output:-unknown})"
}

command -v docker >/dev/null 2>&1 || fail "required command 'docker' was not found; install it before retrying"
command -v "${K3D_BIN}" >/dev/null 2>&1 \
    || fail "required command '${K3D_BIN}' was not found; install k3d ${K3D_VERSION} before retrying"
check_k3d_version
docker info >/dev/null 2>&1 || fail "Docker daemon is unavailable; start Docker and retry"

if ! clusters="$(${K3D_BIN} cluster list --no-headers 2>/dev/null)"; then
    fail "could not inspect k3d clusters; refusing to delete '${CLUSTER_NAME}'"
fi
if awk -v expected="${CLUSTER_NAME}" '$1 == expected { found = 1 } END { exit !found }' <<<"${clusters}"; then
    printf "cluster-down: deleting '%s'\n" "${CLUSTER_NAME}"
    "${K3D_BIN}" cluster delete "${CLUSTER_NAME}" \
        || fail "k3d could not delete cluster '${CLUSTER_NAME}'"
else
    printf "cluster-down: cluster '%s' is already absent\n" "${CLUSTER_NAME}"
fi

if [[ -e "${KUBECONFIG_PATH}" ]]; then
    [[ -e "${KUBECONFIG_MARKER}" ]] \
        || fail "refusing to remove unmanaged kubeconfig '${KUBECONFIG_PATH}'"
    rm -f -- "${KUBECONFIG_PATH}" "${KUBECONFIG_MARKER}" \
        || fail "could not remove managed kubeconfig '${KUBECONFIG_PATH}'"
    printf 'cluster-down: removed kubeconfig %s\n' "${KUBECONFIG_PATH}"
fi
