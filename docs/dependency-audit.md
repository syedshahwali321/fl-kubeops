# Dependency audit record

## Pillow GHSA-rr9w-vmjp-9cg9

The locked client dependency currently contains `pillow==13.0.0`. The CI command (`pip-audit==2.9.0`, run against the checked-in lockfiles) reports:

```text
pillow 13.0.0  GHSA-rr9w-vmjp-9cg9
Fix Versions: [none reported]
```

The audit remains intentionally failing. No downgrade, ignore rule, or suppression was added. The upstream advisory currently has no patched version reported by pip-audit, so the repository owner must decide whether to wait for an upstream Pillow release, approve a reviewed temporary policy exception, or choose another remediation. Until that decision is recorded and implemented, `dependency-audit` must not be represented as passing.

The PyTorch CPU wheels are also reported as not found on PyPI by pip-audit; they are sourced from the explicit PyTorch CPU index and are not the failing vulnerability.
