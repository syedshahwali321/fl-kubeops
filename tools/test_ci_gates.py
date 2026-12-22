"""Regression checks for AC4 workflow gates and redacted scanner output."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")


def job_body(name):
    match = re.search(
        rf"(?ms)^  {re.escape(name)}:\n(.*?)(?=^  [a-z][a-z0-9-]*:\n|\Z)",
        WORKFLOW,
    )
    if match is None:
        raise AssertionError(f"missing CI job: {name}")
    return match.group(1)


class CiGateTests(unittest.TestCase):
    def test_client_tests_enforce_whole_package_coverage_floor(self):
        job = job_body("client-tests")
        for step in (
            "      - name: Install locked client dependencies\n"
            "        working-directory: clients\n"
            "        run: uv sync --locked --all-groups\n",
            "      - name: Test client with coverage\n"
            "        working-directory: clients\n"
            "        run: uv run --locked pytest --cov=fl_client "
            "--cov-report=term-missing --cov-fail-under=80\n",
            "      - name: Check client dependency tree\n"
            "        working-directory: clients\n"
            "        run: uv pip check --python .venv/bin/python\n",
        ):
            with self.subTest(step=step):
                self.assertIn(step, job)

    def test_hadolint_gate_is_pinned_and_has_no_suppressions(self):
        job = job_body("hadolint")
        self.assertRegex(
            job,
            r"hadolint/hadolint-action@06be81baf89a55ffd0e24b8f04a4185738dd3387 # v3\.5\.0",
        )
        self.assertIn("dockerfile: clients/Dockerfile", job)
        self.assertIn("persist-credentials: false", job)
        self.assertNotRegex(job, r"(?m)^\s+(?:ignore|failure-threshold):")

    def test_secret_gate_scans_only_current_checkout_at_every_severity(self):
        job = job_body("source-secrets")
        self.assertIn(
            "aquasecurity/trivy-action@57a97c7e7821a5776cebc9bb87c984fa69cba8f1",
            job,
        )
        self.assertIn("path: source", job)
        for setting in (
            "version: v0.69.3",
            "scan-type: fs",
            "scan-ref: source",
            "scanners: secret",
            "severity: UNKNOWN,LOW,MEDIUM,HIGH,CRITICAL",
            "exit-code: '1'",
            "format: template",
            "template: '@source/tools/trivy-secret-count.tpl'",
            "persist-credentials: false",
        ):
            with self.subTest(setting=setting):
                self.assertIn(setting, job)
        self.assertNotRegex(
            job,
            r"(?m)^\s+(?:skip-dirs|skip-files|ignorefile|trivyignores|baseline):",
        )

    def test_secret_template_emits_counts_without_finding_content(self):
        template = (ROOT / "tools/trivy-secret-count.tpl").read_text(encoding="utf-8")
        self.assertEqual(
            template,
            '{{- range . }}\n'
            '{{- if .Secrets }}\n'
            '{{ printf "Secret findings: %d\\n" (len .Secrets) }}\n'
            '{{- end }}\n'
            '{{- end }}\n',
        )


if __name__ == "__main__":
    unittest.main()
