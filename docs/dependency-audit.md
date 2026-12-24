# Dependency audit record

## Temporary Pillow exception: GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940

The locked client dependency remains `pillow==13.0.0`. The owner approved a
temporary, narrowly scoped exception for the medium-severity Pillow advisory
`GHSA-rr9w-vmjp-9cg9` (CVE-2026-137940). The affected range is Pillow `<=13.0.0`,
and `pip-audit==2.9.0` currently reports no fixed version.

CI uses pip-audit's explicit `--ignore-vuln GHSA-rr9w-vmjp-9cg9` option for this
one advisory only. It preserves the normal audit output and continues to fail
on every other vulnerability; no broad ignore or suppression is used.

This is accepted residual risk, not a clean vulnerability result. The rationale
for the temporary exception is that current code does not use
`PIL.ImageMath` integer divide/modulo. Exposure is limited to approved,
controlled image inputs, and there is no `ImageMath` execution path. Existing
compensating controls remain in force: locked dependencies, CI dependency
auditing, image scanning, and the client image gate.

Remove this exception as soon as a fixed Pillow release is available and
verified in the lockfile. The PyTorch CPU wheels may also be reported as not
found on PyPI by pip-audit; they are sourced from the explicit PyTorch CPU
index and are unrelated to this accepted Pillow risk.
