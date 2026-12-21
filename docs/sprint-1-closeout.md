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
- **AC4 — historical hosted lint/block evidence only:** Temporary PR [#9](https://github.com/syedshahwali321/fl-kubeops/pull/9) contained an intentional lint failure. GitHub reported the `lint` check failed and the PR was `BLOCKED`; it was then closed with `mergedAt=null`, so it was not merged. This proves the old lint-failure/block case, not the new Dockerfile-lint or source-secret gates.
- **AC4 — new gates, local evidence only:** AC4 commit `792b2a275553cf5570f175eb79f8ea197c112d4c` implements SHA-pinned Hadolint and Trivy source-secret gates with count-only secret reporting. Its candidate was independently reviewed and locally verified with clean and synthetic-negative controls (review record `t_65e0fbec`). The exact commit was cherry-picked with provenance as `09f476c777080a3926ecae97cc61132375e606ba` into a separate local closeout candidate; the original closeout worktree was preserved. These new gates have **NOT yet been hosted/PR-tested**. AC4 is **not fully passed**; Sprint 1 remains **IN PROGRESS**. No additional task flags are changed by this local integration. The sole-machine cluster walkthrough and `sprint-01` tag above still refer to `a26f78a`, not this integrated candidate.
- **AC5:** The evidence bundle (`AC5-reproducibility.md` and `AC5-evidence.tar.gz`) records eight isolated clean installs from the four committed component/lockfile combinations with byte-identical `pip freeze` results and passing package checks. The paired run was on Ubuntu 26.04.1 LTS, Python 3.12.16, and uv 0.13.7. Ubuntu 26.04.1 differs from the CI Ubuntu 24.04 image, and no clean VM was used for this evidence.
- **AC6:** Merged PR [#1](https://github.com/syedshahwali321/fl-kubeops/pull/1), at the tested merge commit, had all eight hosted checks pass: client tests, dependency audit, docs, docs-sync, image, lint, operator tests, and offline smoke. The recorded image job included the image runtime/content checks and fixable-critical vulnerability scan; the operator test job included the coverage gate.
- **AC7:** ADR 0003 is accepted and recommends Flower SecAgg+. Advisor acknowledgement is recorded here as owner-reported; this note does not present a separate acknowledgement artifact.

## Local AC4 integration verification (2026-12-21)

Candidate worktree: `/home/syedshahwali/fl-kubeops-sprint1-closeout-ac4`, branch `docs/sprint-1-closeout-ac4`, HEAD `09f476c777080a3926ecae97cc61132375e606ba`. The integration commit has the same tree as source commit `792b2a275553cf5570f175eb79f8ea197c112d4c` and records its cherry-pick provenance. The prior closeout edits were then transplanted without conflict and remain uncommitted. The original worktree's three closeout files were verified byte-identical by SHA-256 before and after integration.

Local checks on this candidate:

- `make docs`: `docs written; all checks passed`.
- `make docs-check`: `docs OK`.
- `make test-tools`: `Ran 49 tests` / `OK` (the image-gate rejection messages are expected negative tests).
- `make lint`: `All checks passed!`.
- `git diff --check`: exit 0.
- Scratch-installed actionlint 1.7.12 on `.github/workflows/ci.yml`: exit 0.
- Scratch-installed Hadolint 2.15.1 on `clients/Dockerfile`: exit 0; synthetic scratch Dockerfile: exit 1 with `DL3007`.
- Scratch-installed Trivy 0.69.3, secret-only filesystem scanning at all severities with the committed count-only template: candidate checkout and clean scratch control exit 0; two synthetic secret controls exit 1 with `Secret findings: 1` and no fixture values in output. A nested checkout control with a synthetic finding and suppressing config also exited 1; the nested config was not loaded. Offline, update-disabled and telemetry-disabled options were used; synthetic fixtures were deleted afterward.

No hosted CI/PR test, push, PR creation, repository-setting change, cluster operation, new VM run, or image build was performed for this integration. No additional commit of the closeout edits was made. This is an uncommitted closeout candidate for owner review, not a claim of full AC4 acceptance or Sprint 1 completion.

This note records the sole-machine acceptance walkthrough and its stated evidence. It does not claim a VM was tested, a hosted deployment occurred, or an image was published.
