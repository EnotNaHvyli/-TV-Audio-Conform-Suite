"""Unit tests for conform_pipeline dry-run planning helper."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from conform_24_25.src.conform_pipeline import ConformPlan, build_conform_plan
from conform_24_25.src.probe_audio import AudioProbeResult


def _make_probe(
    *,
    sample_rate: int = 48000,
    bwf_metadata: dict[str, str] | None = None,
) -> AudioProbeResult:
    return AudioProbeResult(
        sample_rate=sample_rate,
        channels=6,
        channel_layout="5.1(side)",
        duration_seconds=120.0,
        codec_name="pcm_s24le",
        format_name="wav,rf64",
        is_rf64=True,
        bwf_metadata=bwf_metadata if bwf_metadata is not None else {},
    )


def test_build_conform_plan_soxr_with_bwf() -> None:
    probe = _make_probe(
        sample_rate=48000,
        bwf_metadata={
            "time_reference": "172800000",
            "originator": "ProTools",
            "origination_date": "2026-12-25",
        },
    )
    plan = build_conform_plan(
        Path("in.wav"),
        Path("out.wav"),
        "23.976",
        mode="soxr",
        probe_result=probe,
    )
    assert isinstance(plan, ConformPlan)
    assert plan.mode == "soxr"
    assert plan.dsp_cmd[0] == "ffmpeg"
    af = plan.dsp_cmd[plan.dsp_cmd.index("-af") + 1]
    assert "asetrate=50050" in af
    assert "aresample=48000:resampler=soxr:precision=28" in af
    assert "alimiter" not in af
    assert plan.scaled_time_reference == 172800000
    assert plan.bwf_cmd is not None
    assert "--Timereference=172800000" in plan.bwf_cmd
    assert "--Originator=ProTools" in plan.bwf_cmd


def test_build_conform_plan_rubberband_no_auto_f() -> None:
    probe = _make_probe(sample_rate=48000, bwf_metadata={})
    plan = build_conform_plan(
        Path("in.wav"),
        Path("out.wav"),
        "24",
        mode="rubberband",
        probe_result=probe,
    )
    assert plan.dsp_cmd[0] == "rubberband-r3"
    assert plan.dsp_cmd[1] == "-t"
    assert "-F" not in plan.dsp_cmd
    assert plan.scaled_time_reference is None
    assert plan.bwf_cmd is None


def test_build_conform_plan_invalid_mode() -> None:
    with pytest.raises(ValueError, match="Unsupported mode"):
        build_conform_plan(
            Path("in.wav"),
            Path("out.wav"),
            "24",
            mode="invalid",
            probe_result=_make_probe(),
        )
