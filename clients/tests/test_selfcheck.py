"""Behavior-focused tests for the FL client self-check."""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from fl_client import SelfCheckError, selfcheck
from fl_client.__main__ import main

ROOT = Path(__file__).parents[1]


def torch_module(
    version: str = "2.15.0+cpu", cuda: bool = False, cuda_build: str | None = None
) -> SimpleNamespace:
    return SimpleNamespace(
        __version__=version,
        cuda=SimpleNamespace(is_available=lambda: cuda),
        version=SimpleNamespace(cuda=cuda_build),
    )


def test_selfcheck_reports_supported_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "version_info", (3, 12, 4, "final", 0))
    monkeypatch.setattr("fl_client._import_torch", lambda: torch_module())

    assert selfcheck() == (
        "selfcheck: ok\n"
        "python: 3.12.4\n"
        "torch: 2.15.0+cpu\n"
        "cuda: unavailable"
    )


@pytest.mark.parametrize("version_info", [(3, 11, 9), (3, 13, 0)])
def test_selfcheck_rejects_unsupported_python(
    monkeypatch: pytest.MonkeyPatch, version_info: tuple[int, int, int]
) -> None:
    monkeypatch.setattr(sys, "version_info", version_info)
    monkeypatch.setattr("fl_client._import_torch", lambda: torch_module())

    with pytest.raises(SelfCheckError, match="unsupported Python version: expected 3.12"):
        selfcheck()


def test_selfcheck_rejects_mismatched_torch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("fl_client._import_torch", lambda: torch_module("2.14.0+cpu"))

    with pytest.raises(SelfCheckError, match="unsupported torch version: expected 2.15.0\\+cpu"):
        selfcheck()


def test_selfcheck_rejects_missing_torch(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing_torch() -> None:
        raise ImportError("torch unavailable")

    monkeypatch.setattr("fl_client._import_torch", missing_torch)

    with pytest.raises(SelfCheckError, match="torch is missing or cannot be imported"):
        selfcheck()


def test_selfcheck_rejects_cuda_build(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("fl_client._import_torch", lambda: torch_module("2.15.0+cpu", cuda_build="12.4"))

    with pytest.raises(SelfCheckError, match="CUDA-enabled torch build is not supported"):
        selfcheck()


def test_cli_main_reports_failure_on_stderr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail_selfcheck() -> str:
        raise SelfCheckError("torch is missing or cannot be imported")

    monkeypatch.setattr("fl_client.__main__.selfcheck", fail_selfcheck)

    assert main() == 1
    assert capsys.readouterr().err == "selfcheck: failed: torch is missing or cannot be imported\n"


def test_module_cli_exits_nonzero_when_torch_cannot_import(tmp_path: Path) -> None:
    (tmp_path / "torch.py").write_text('raise ImportError("simulated missing torch")\n')
    result = subprocess.run(
        [sys.executable, "-m", "fl_client"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        env={"PYTHONPATH": f"{tmp_path}:{ROOT / 'src'}"},
    )

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == "selfcheck: failed: torch is missing or cannot be imported\n"


def test_ac4_synthetic_failure_control() -> None:
    """Temporary AC4 control: this test must fail in hosted client-tests."""
    assert False, "synthetic AC4 test failure control"


def test_module_cli_runs_as_a_process() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "fl_client"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        env={"PYTHONPATH": str(ROOT / "src")},
    )

    assert result.returncode == 0
    assert result.stdout == (
        "selfcheck: ok\n"
        f"python: {sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}\n"
        "torch: 2.15.0+cpu\n"
        "cuda: unavailable\n"
    )
    assert "selfcheck: failed:" not in result.stderr
