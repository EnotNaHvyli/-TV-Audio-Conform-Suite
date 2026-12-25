"""Unit tests for ui_conform helper functions (no GUI window opened)."""

from __future__ import annotations

from unittest.mock import patch

from conform_24_25.src.ui_conform import (
    check_binaries,
    format_analysis_report,
    validate_inputs,
)


def test_validate_inputs_flags_missing_fields() -> None:
    errors = validate_inputs("", "", "")
    assert len(errors) == 3
    assert any("Input audio" in e for e in errors)
    assert any("Output path" in e for e in errors)
    assert any("25 fps reference video" in e for e in errors)


def test_validate_inputs_passes_when_all_present() -> None:
    assert validate_inputs("a.wav", "b.wav", "ref.mp4") == []


def test_check_binaries_reports_missing() -> None:
    with patch("shutil.which", side_effect=lambda name: None):
        result = check_binaries()
    assert result == {"ffmpeg": None, "ffprobe": None}


def test_format_analysis_report_includes_fps_lufs_and_metadata() -> None:
    report = format_analysis_report(
        ref_fps="25/1",
        lufs="I: -23.0 LUFS",
        sample_rate=48000,
        channels=2,
        bwf_metadata={"originator": "TV_SUITE"},
    )
    assert "25/1" in report
    assert "-23.0 LUFS" in report
    assert "48000 Hz / 2 ch" in report
    assert "originator=TV_SUITE" in report
