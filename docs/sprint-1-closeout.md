# Sprint 1 closeout evidence

**Evidence date:** 2026-12-18  
**Tested revision:** merge commit `a26f78afa8fd0762f12f9999f00ca809c2e43623` (`a26f78a`); annotated tag `sprint-01` targets the same commit.  
**Transcript:** `/home/syedshahwali/sprint1-a26f78a-final-20261218-150229.log`

## Sole-machine acceptance walkthrough

The acceptance walkthrough used a dedicated local k3d cluster on the sole project machine. The owner reports that Shah Wali personally followed `docs/dev-setup.md` as the non-author for this walkthrough. Per the owner's clarification, this sole-machine scope replaces the VM prerequisite for this walkthrough. It is not a claim that a VM was tested. No VM run, hosted deployment, or container image publication occurred.

The transcript records the following:

- The dedicated target `fl-kubeops-sprint1-final` was created from the tested revision with one server and four agents. The five nodes became `Ready` on K3s `v1.36.6+k3s1`; the agents carried `fl-kubeops.io/hospital=h1`, `h2`, `h3`, and `h4`.
- The managed kubeconfig directory had mode `700`; both the managed kubeconfig and its management marker had mode `600`.
- The locally built client image ran as UID:GID `10001:10001` and reported `selfcheck: ok` with `torch: 2.15.0+cpu`. It was imported into the dedicated cluster.
- `SMOKE_LIVE=1 make smoke` validated four Jobs, waited for `fl-client-h1` through `fl-client-h4` to complete, and reported `smoke: live validation passed`.
- `make cluster-down` deleted the dedicated cluster and its managed kubeconfig. The final `k3d cluster list` retained only the pre-existing `fl-kubeops` cluster.

## Additional closeout evidence

- **Review/demo/retro:** The owner reports that the review, demo, and retrospective occurred on 2026-12-17 with all four members present and no decisions required. The annotated `sprint-01` tag was verified to target `a26f78a`.
- **AC4 — historical hosted lint/block evidence:** Temporary PR [#9](https://github.com/syedshahwali321/fl-kubeops/pull/9) contained an intentional lint failure. GitHub reported `lint` failed and the PR was `BLOCKED`; it was closed with `mergedAt=null`. This is evidence for the historical lint case only.
- **AC4 — new hosted gate results:** Candidate PR [#10](https://github.com/syedshahwali321/fl-kubeops/pull/10), head `15b326ad3bc8e90aa2f9e5f144c1fab8dea91a0c`, was approved on **2026-12-22** and merged on **2026-12-23 12:28 UTC** as merge commit `e6836b914814041e0885966f4940a0e94f28d842`; all 10 hosted checks passed, including `hadolint`, `source-secrets`, client coverage, image runtime/content, and the fixable-critical vulnerability scan. Synthetic draft PR [#11](https://github.com/syedshahwali321/fl-kubeops/pull/11), final head `8500ebd4101efade01bdad4c595e01b056f44211`, added a harmless `RUN cd /app` Hadolint DL3003 control. Only required `hadolint` failed; `source-secrets`, image, and all other checks passed, and GitHub reported `BLOCKED`. Synthetic draft PR [#12](https://github.com/syedshahwali321/fl-kubeops/pull/12), head `27edec6c98d9401037b0995c3a5cee28b7f89e2f`, failed only required `source-secrets`; `hadolint`, image, and all other checks passed. The scanner reported `Secret findings: 2` without printing fixture values, and GitHub reported `BLOCKED`. Synthetic draft PR [#13](https://github.com/syedshahwali321/fl-kubeops/pull/13), head `cc16dd080e79739202d775c279ccf875cd43ab80`, added one deliberate client test failure. Only required `client-tests` failed; `hadolint`, `source-secrets`, image, and all other checks passed, and GitHub reported `BLOCKED`. PRs #11–#13 were closed with `mergedAt=null`; their test branches remain. Each AC4 case now has an isolated hosted failing-check result.
- **AC4 — protection result:** After the repository admin updated the rule, readback confirmed `hadolint` and `source-secrets` are required on `main` alongside the original eight checks (`client-tests`, `docs`, `docs-sync`, `dependency-audit`, `image`, `operator-tests`, `lint`, `smoke-offline`). Strict checks, one approving review, and administrator enforcement remain enabled. Each synthetic PR was a draft, so the evidence establishes isolated required-check failures and `BLOCKED` state, but not a test of an otherwise merge-ready PR with review and draft restrictions removed. AC4 is supported; Sprint 1 is now **COMPLETE** within the approved sole-machine scope. The sole-machine walkthrough and `sprint-01` tag refer to `a26f78a`, not this later candidate.
- **AC5:** The evidence bundle (`AC5-reproducibility.md` and `AC5-evidence.tar.gz`) records eight isolated clean installs from the four committed component/lockfile combinations with byte-identical `pip freeze` results and passing package checks. The paired run was on Ubuntu 26.04.1 LTS, Python 3.12.16, and uv 0.13.7. Ubuntu 26.04.1 differs from the CI Ubuntu 24.04 image, and no clean VM was used for this evidence.
- **AC6:** Historical merged PR [#1](https://github.com/syedshahwali321/fl-kubeops/pull/1) had its eight original hosted checks pass, including image runtime/content and fixable-critical vulnerability checks and the operator coverage gate. The client command did not then enforce the 80% floor. Commit `15b326ad3bc8e90aa2f9e5f144c1fab8dea91a0c` adds `--cov-fail-under=80`; hosted client-tests passed at this head, and local evidence recorded 9 tests passing at 87.88% whole-package coverage plus a scratch control failing at 21.21% solely for being below the floor.
- **AC7:** ADR 0003 is accepted and recommends Flower SecAgg+. Advisor acknowledgement is recorded as owner-reported and accepted within the approved closeout scope; this note does not present a separate acknowledgement artifact.
- **Planning and governance:** Notion now contains `Sprint 01 Closeout Evidence` under the Sprint 01 page, with the repository, merged PR, acceptance summary, and evidence boundaries. The repository owner’s GitHub settings confirm secret scanning, push protection, Dependabot security updates, and the required ten branch checks; Actions workflow permissions were explicitly set through the repository API. `CODEOWNERS` and `CONTRIBUTING.md` are now present in the closeout candidate.

## Local AC4 integration verification (2026-12-21)

Candidate worktree: `/home/syedshahwali/fl-kubeops-sprint1-closeout-ac4`, branch `docs/sprint-1-closeout-ac4`, HEAD `09f476c777080a3926ecae97cc61132375e606ba`. The integration commit has the same tree as source commit `792b2a275553cf5570f175eb79f8ea197c112d4c` and records its cherry-pick provenance. The prior closeout edits were transplanted without conflict and subsequently committed as `3148d01`. The original worktree's three closeout files were verified byte-identical by SHA-256 before and after integration.

Local checks on this candidate:

- `make docs`: `docs written; all checks passed`.
- `make docs-check`: `docs OK`.
- `make test-tools`: `Ran 49 tests` / `OK` (the image-gate rejection messages are expected negative tests).
- `make lint`: `All checks passed!`.
- `git diff --check`: exit 0.
- Scratch-installed actionlint 1.7.12 on `.github/workflows/ci.yml`: exit 0.
- Scratch-installed Hadolint 2.15.1 on `clients/Dockerfile`: exit 0; synthetic scratch Dockerfile: exit 1 with `DL3007`.
- Scratch-installed Trivy 0.69.3, secret-only filesystem scanning at all severities with the committed count-only template: candidate checkout and clean scratch control exit 0; two synthetic secret controls exit 1 with `Secret findings: 1` and no fixture values in output. A nested checkout control with a synthetic finding and suppressing config also exited 1; the nested config was not loaded. Offline, update-disabled and telemetry-disabled options were used; synthetic fixtures were deleted afterward.

At the time of the local integration review, no hosted CI/PR test, push, PR creation, repository-setting change, cluster operation, new VM run, or image build had been performed for that integration. The subsequent hosted results are recorded above. The closeout candidate and its evidence do not claim full AC4 acceptance or Sprint 1 completion.

## Local AC6 client coverage verification (2026-12-21)

Candidate: `/home/syedshahwali/fl-kubeops-sprint1-ac6-coverage`, branch `fix/sprint1-ac6-client-coverage`, commit `15b326ad3bc8e90aa2f9e5f144c1fab8dea91a0c`. CI and the matching developer command specify `--cov-fail-under=80` for the whole `fl_client` package. Existing dependency pins and other CI gates are unchanged. Hosted `client-tests` passed on this exact commit in PR #10.

- From `clients/`, `uv run --locked pytest --cov=fl_client --cov-report=term-missing --cov-fail-under=80`: **9 passed**, 33 statements, 4 missed, **87.88%** total coverage (table rounds to 88%), exit 0. Environment: Python 3.12.16, uv 0.13.7, pytest 9.2.0, pytest-cov 7.1.0.
- `uv pip check --python .venv/bin/python`: **19 packages** checked; all installed packages compatible.
- Below-floor control used only a scratch import-only test, not a repository fixture. From `clients/`: `COVERAGE_FILE="$CONTROL/.coverage" uv run --locked pytest "$CONTROL/test_coverage_control.py" --confcutdir="$CONTROL" -o cache_dir="$CONTROL/.pytest_cache" --cov=fl_client --cov-report=term-missing --cov-fail-under=80`, where `CONTROL=/home/syedshahwali/.hermes/profiles/coder/cache/scratch/ac6-negative-control`. Result: **1 passed**, 33 statements, 26 missed, **21.21%** coverage, exit **1**, with `FAIL Required test coverage of 80% not reached`. Both package modules were measured; there was no import/tool failure. The control imports `fl_client` and asserts its module name; no patient or patient-like data is used.
- Focused regression command `python3 -m unittest tools.test_ci_gates.CiGateTests.test_client_tests_enforce_whole_package_coverage_floor -v`: observed **RED** (`Ran 1 test`, one assertion failure because the client CI command lacked the floor), then **GREEN** (`Ran 1 test`, `OK`).
- `make docs`: `docs written; all checks passed`; `make docs-check`: `docs OK`; `make test-tools`: **50 tests**, `OK`; `make lint`: `All checks passed!`; `git diff --check`: exit 0. Image-gate rejection messages in the tooling suite are expected negative controls.

This verifies the client coverage portion locally, not full AC6 or Sprint 1 acceptance. No image build/vulnerability scan, hosted CI/PR test, commit, push, PR creation, settings change, Wiki/Notion change, or cluster operation was performed for this coverage work. AC wording and task flags remain unchanged; Sprint 1 remains **IN PROGRESS**. The hosted image validation of `15b326a` is recorded separately above.

This note records the sole-machine acceptance walkthrough and its stated evidence. It does not claim a VM was tested, a hosted deployment occurred, or an image was published.
