"""Unit tests for ui_conform helper functions (no GUI window opened)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from conform_24_25.src.ui_conform import (
    build_conform_ffmpeg_cmd,
    check_binaries,
    detect_channel_layout,
    format_analysis_report,
    is_atmos_or_joc,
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


def test_detect_channel_layout_uses_layout_then_channels_fallback() -> None:
    assert detect_channel_layout("5.1(side)", 6) == "5.1"
    assert detect_channel_layout("7.1", 8) == "7.1"
    assert detect_channel_layout("stereo", 2) == "2.0"
    assert detect_channel_layout("mono", 1) == "1.0"
    assert detect_channel_layout("", 6) == "5.1"
    assert detect_channel_layout(None, 8) == "7.1"


def test_is_atmos_or_joc_detection() -> None:
    assert is_atmos_or_joc("eac3", "Dolby Digital Plus + Dolby Atmos") is True
    assert is_atmos_or_joc("eac3", "JOC") is True
    assert is_atmos_or_joc("pcm_s24le", "") is False


def test_build_conform_ffmpeg_cmd_decodes_compressed_to_float_first() -> None:
    cmd = build_conform_ffmpeg_cmd(Path("in.ac3"), Path("out.wav"), "eac3")
    joined = " ".join(cmd)
    assert "aformat=sample_fmts=flt:sample_rates=48000" in joined
    assert "resampler=soxr:precision=28" in joined
    assert "pcm_s24le" in joined
    assert "-write_bext 1" in joined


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
