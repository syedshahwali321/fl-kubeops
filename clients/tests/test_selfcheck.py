"""Tests for the minimal FL client self-check."""

import subprocess
import sys
from pathlib import Path

from fl_client import selfcheck

ROOT = Path(__file__).parents[1]


def test_selfcheck_returns_expected_message() -> None:
    assert selfcheck() == "selfcheck: ok"


def test_module_cli_prints_expected_message() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "fl_client"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        env={"PYTHONPATH": str(ROOT / "src")},
    )

    assert result.stdout == "selfcheck: ok\n"
    assert result.stderr == ""
