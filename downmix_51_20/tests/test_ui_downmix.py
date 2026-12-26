"""Unit tests for ui_downmix helper functions (no GUI window opened)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from downmix_51_20.src.ui_downmix import (
    build_downmix_ffmpeg_cmd,
    build_pan_filter,
    check_binaries,
    detect_surround_layout,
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
    with patch("downmix_51_20.src.ui_downmix.find_binary", return_value=None):
        result = check_binaries()
    assert result == {"ffmpeg": None, "ffprobe": None}


def test_detect_surround_layout_uses_layout_then_channels_fallback() -> None:
    assert detect_surround_layout("5.1(side)", 6) == "5.1"
    assert detect_surround_layout("7.1", 8) == "7.1"
    assert detect_surround_layout("", 6) == "5.1"
    assert detect_surround_layout(None, 8) == "7.1"


def test_build_pan_filter_separate_51_and_71_with_lfe_control() -> None:
    p51_off = build_pan_filter("5.1", include_lfe=False)
    p51_on = build_pan_filter("5.1", include_lfe=True)
    p71_off = build_pan_filter("7.1", include_lfe=False)
    assert "LFE" not in p51_off
    assert "LFE" in p51_on
    assert "BL" in p71_off and "BR" in p71_off


def test_build_downmix_ffmpeg_cmd_decodes_compressed_to_float_first() -> None:
    cmd = build_downmix_ffmpeg_cmd(
        Path("in.eac3"),
        Path("out.wav"),
        codec_name="eac3",
        layout="7.1",
        include_lfe=False,
    )
    joined = " ".join(cmd)
    assert "aformat=sample_fmts=flt:sample_rates=48000" in joined
    assert "pcm_s24le" in joined
    assert "-write_bext 1" in joined


def test_format_analysis_report_includes_fps_lufs_and_metadata() -> None:
    report = format_analysis_report(
        ref_fps="25/1",
        lufs="I: -23.0 LUFS",
        metadata={"sample_rate": "48000", "channels": "6"},
    )
    assert "25/1" in report
    assert "-23.0 LUFS" in report
    assert "channels=6" in report
    assert "sample_rate=48000" in report
