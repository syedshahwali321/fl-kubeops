#!/usr/bin/env bash
set -Eeuo pipefail

readonly NAMESPACE="fl-system"
readonly MANIFEST="${MANIFEST:-deploy/k3s/manifests.yaml}"
KUBECTL_BIN="${KUBECTL_BIN:-kubectl}"

fail() {
    printf 'smoke: %s\n' "$1" >&2
    exit 1
}

[[ -f "${MANIFEST}" ]] || fail "manifest '${MANIFEST}' was not found"

for required in \
    'kind: Namespace' \
    '  name: fl-system' \
    '    pod-security.kubernetes.io/enforce: restricted' \
    'kind: ConfigMap' \
    '  name: fl-client-config' \
    'CLIENT_IMAGE: fl-kubeops-client:local' \
    'CLIENT_COMMAND: python -m fl_client' \
    '  name: fl-client-h1' \
    '  name: fl-client-h2' \
    '  name: fl-client-h3' \
    '  name: fl-client-h4' \
    'fl-kubeops.io/hospital: h1' \
    'fl-kubeops.io/hospital: h2' \
    'fl-kubeops.io/hospital: h3' \
    'fl-kubeops.io/hospital: h4' \
    'image: fl-kubeops-client:local' \
    'command: ["python", "-m", "fl_client"]' \
    'runAsNonRoot: true' \
    'readOnlyRootFilesystem: true' \
    'allowPrivilegeEscalation: false' \
    'drop: [ALL]'; do
    grep -Fq -- "${required}" "${MANIFEST}" \
        || fail "manifest is missing required line: ${required}"
done
job_count="$(grep -c '^kind: Job$' "${MANIFEST}")"
[[ "${job_count}" -eq 4 ]] || fail "expected 4 Jobs, found ${job_count}"
printf 'smoke: offline manifest validation passed (4 Jobs)\n'

command -v "${KUBECTL_BIN}" >/dev/null 2>&1 \
    || { [[ "${SMOKE_LIVE:-0}" != "1" ]] && exit 0; fail "required command '${KUBECTL_BIN}' was not found for live validation"; }

"${KUBECTL_BIN}" apply --dry-run=client -f "${MANIFEST}" >/dev/null \
    || fail "kubectl manifest validation failed"

if [[ "${SMOKE_LIVE:-0}" != "1" ]]; then
    exit 0
fi

"${KUBECTL_BIN}" apply -f "${MANIFEST}" >/dev/null \
    || fail "could not apply smoke workload"
cleanup() {
    "${KUBECTL_BIN}" delete -f "${MANIFEST}" --ignore-not-found >/dev/null || true
}
trap cleanup EXIT

"${KUBECTL_BIN}" wait --for=condition=complete --timeout=180s \
    -n "${NAMESPACE}" jobs -l app.kubernetes.io/name=fl-client \
    || fail "one or more FL client Jobs did not complete"

mapfile -t nodes < <("${KUBECTL_BIN}" get pods -n "${NAMESPACE}" \
    -l app.kubernetes.io/name=fl-client -o jsonpath='{range .items[*]}{.spec.nodeName}{"\n"}{end}')
[[ "${#nodes[@]}" -eq 4 ]] || fail "expected 4 client pods, found ${#nodes[@]}"

if [[ "$(printf '%s\n' "${nodes[@]}" | sort -u | wc -l)" -ne 4 ]]; then
    fail "client pods are not spread across four distinct nodes"
fi

for hospital in h1 h2 h3 h4; do
    pod_name="$(${KUBECTL_BIN} get pods -n "${NAMESPACE}" \
        -l "fl-kubeops.io/hospital=${hospital}" -o jsonpath='{.items[0].metadata.name}')"
    [[ -n "${pod_name}" ]] || fail "no pod found for ${hospital}"
    output="$(${KUBECTL_BIN} logs -n "${NAMESPACE}" "${pod_name}")"
    grep -Fxq 'selfcheck: ok' <<<"${output}" \
        || fail "${hospital} did not report selfcheck: ok"
done

printf 'smoke: live validation passed\n'
