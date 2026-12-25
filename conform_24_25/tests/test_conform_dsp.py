"""Unit tests for conform_dsp command builders and safety gates."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../src")))

from conform_dsp import (
    RATIO_24_TO_25_SR,
    RATIO_23976_TO_25_SR,
    SOXR_PRECISION,
    TARGET_SAMPLE_RATE,
    build_rubberband_cmd,
    build_soxr_resample_cmd,
    get_conform_sample_rate,
    get_time_ratio,
)


@pytest.mark.parametrize(
    ("source_fps", "expected_sr"),
    [
        ("23.976", RATIO_23976_TO_25_SR),
        ("24", RATIO_24_TO_25_SR),
        ("24.000", RATIO_24_TO_25_SR),
        (" 23.976 ", RATIO_23976_TO_25_SR),
    ],
)
def test_get_conform_sample_rate(source_fps: str, expected_sr: int) -> None:
    assert get_conform_sample_rate(source_fps) == expected_sr


def test_get_conform_sample_rate_invalid() -> None:
    with pytest.raises(ValueError, match="Unsupported source_fps"):
        get_conform_sample_rate("29.97")


@pytest.mark.parametrize(
    ("source_fps", "expected_sr"),
    [("23.976", 50050), ("24", 50000)],
)
def test_get_time_ratio(source_fps: str, expected_sr: int) -> None:
    assert get_time_ratio(source_fps) == pytest.approx(TARGET_SAMPLE_RATE / expected_sr)


@pytest.mark.parametrize(
    ("source_fps", "expected_sr"),
    [("23.976", 50050), ("24", 50000), ("24.000", 50000)],
)
def test_build_soxr_resample_cmd_precision_and_no_limiter(
    source_fps: str, expected_sr: int
) -> None:
    cmd = build_soxr_resample_cmd(Path("in.wav"), Path("out.wav"), source_fps)
    assert cmd[0] == "ffmpeg"
    assert "-af" in cmd
    af = cmd[cmd.index("-af") + 1]
    assert f"asetrate={expected_sr}" in af
    assert f"aresample={TARGET_SAMPLE_RATE}:resampler=soxr:precision={SOXR_PRECISION}" in af
    for limiter_token in ("alimiter", "loudnorm", "dynaudnorm", "compand"):
        assert limiter_token not in af


def test_build_rubberband_cmd_no_auto_formant_flag() -> None:
    cmd = build_rubberband_cmd(Path("in.wav"), Path("out.wav"), "23.976")
    assert cmd[0] == "rubberband-r3"
    assert cmd[1] == "-t"
    assert cmd[2] == f"{TARGET_SAMPLE_RATE / RATIO_23976_TO_25_SR:.8f}"
    assert "-F" not in cmd
    assert cmd[-2:] == ["in.wav", "out.wav"]


def test_build_rubberband_cmd_explicit_formant_flag() -> None:
    cmd = build_rubberband_cmd(
        Path("in.wav"), Path("out.wav"), "24", preserve_formants=True
    )
    assert cmd[0] == "rubberband-r3"
    assert cmd[1] == "-t"
    assert cmd[2] == f"{TARGET_SAMPLE_RATE / RATIO_24_TO_25_SR:.8f}"
    assert "-F" in cmd
