"""Minimal fail-closed gates for downmix_51_20 infrastructure."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from integrity import IntegrityError, require_finite

PYTHON = Path(sys.executable)
DISK_GUARD = SRC_DIR / "disk_guard.py"
JOB_RUNNER = SRC_DIR / "job_runner.py"
INTEGRITY = SRC_DIR / "integrity.py"
FINALIZE = SRC_DIR / "finalize.py"
FFPROBE = PROJECT_ROOT / "bin" / "ffprobe.exe"


def run_python_script(
    script: Path, arguments: list[str]
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(PYTHON), str(script), *arguments],
        cwd=PROJECT_ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )


@pytest.mark.parametrize("protected_name", ["work", "bin"])
def test_export_rejects_work_or_bin_overlap(
    protected_name: str,
) -> None:
    workspace = PROJECT_ROOT.parent
    export = workspace / "work" if protected_name == "work" else PROJECT_ROOT / "bin"

    result = run_python_script(
        DISK_GUARD,
        [
            "--headless",
            "--input",
            str(SRC_DIR),
            "--export",
            str(export),
            "--workspace",
            str(PROJECT_ROOT.parent),
        ],
    )

    assert result.returncode == 2
    assert "must not overlap protected zone" in result.stderr


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Job Object required")
def test_nonzero_job_exit_is_fail_closed(tmp_path: Path) -> None:
    result = run_python_script(
        JOB_RUNNER,
        [
            "--cwd",
            str(tmp_path),
            "--timeout",
            "30",
            str(PYTHON),
            "-c",
            "raise SystemExit(7)",
        ],
    )

    assert result.returncode == 2
    assert "Process failed with exit code 7" in result.stderr


@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite_values_are_rejected(bad_value: float) -> None:
    with pytest.raises(IntegrityError, match="NaN|infinite"):
        require_finite([bad_value])


def test_sha256_mismatch_is_rejected(tmp_path: Path) -> None:
    source = tmp_path / "source.bin"
    source.write_bytes(b"downmix integrity payload")

    result = run_python_script(
        INTEGRITY,
        [str(source), "--sha256", "0" * 64],
    )

    assert result.returncode == 2
    assert "SHA-256 mismatch" in result.stderr


def test_integrity_directory_is_rejected(tmp_path: Path) -> None:
    result = run_python_script(INTEGRITY, [str(tmp_path)])

    assert result.returncode == 2
    assert "Expected a regular file" in result.stderr


def test_integrity_missing_file_is_rejected(tmp_path: Path) -> None:
    missing = tmp_path / "missing.bin"

    result = run_python_script(INTEGRITY, [str(missing)])

    assert result.returncode == 2
    assert "Cannot access file" in result.stderr


def test_missing_part_is_rejected(tmp_path: Path) -> None:
    missing_part = tmp_path / "missing.part"
    final_output = tmp_path / "missing.wav"

    result = run_python_script(
        FINALIZE,
        [
            str(missing_part),
            str(final_output),
            "--ffprobe",
            str(FFPROBE),
        ],
    )

    assert result.returncode == 2
    assert "Cannot access .part file" in result.stderr
