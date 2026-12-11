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

if [[ "${SMOKE_LIVE:-0}" != "1" ]]; then
    grep -q '^kind: Namespace$' "${MANIFEST}" || fail "namespace manifest is missing"
    [[ "$(grep -c '^kind: Job$' "${MANIFEST}")" -eq 4 ]] || fail "expected four Job manifests"
    for hospital in h1 h2 h3 h4; do
        grep -q "fl-kubeops.io/hospital: ${hospital}" "${MANIFEST}" \
            || fail "manifest is missing ${hospital}"
    done
    printf 'smoke: offline manifest validation passed\n'
    exit 0
fi

command -v "${KUBECTL_BIN}" >/dev/null 2>&1 \
    || fail "required command '${KUBECTL_BIN}' was not found"

"${KUBECTL_BIN}" apply --dry-run=client -f "${MANIFEST}" >/dev/null \
    || fail "manifest validation failed"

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
