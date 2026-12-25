"""Unit tests for probe_audio ffprobe wrapper and BWF/RF64 parser."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../src")))

from probe_audio import (
    AudioProbeResult,
    build_ffprobe_cmd,
    parse_ffprobe_json,
    probe_audio,
)


def test_build_ffprobe_cmd() -> None:
    cmd = build_ffprobe_cmd(Path("clip.wav"))
    assert cmd == [
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        "-select_streams",
        "a:0",
        "clip.wav",
    ]


def test_parse_ffprobe_json_rf64_and_bwf() -> None:
    payload = {
        "streams": [
            {
                "codec_type": "audio",
                "codec_name": "pcm_s24le",
                "sample_rate": "48000",
                "channels": 6,
                "channel_layout": "5.1(side)",
                "duration": "123.456",
            }
        ],
        "format": {
            "format_name": "wav,rf64",
            "duration": "123.500",
            "tags": {
                "Time_Reference": "172800000",
                "ORIGINATOR": "ProTools",
                "coding_history": "A=PCM,F=48000,W=24,M=multi",
                "unrelated_tag": "ignored",
            },
        },
    }
    res = parse_ffprobe_json(json.dumps(payload))
    assert isinstance(res, AudioProbeResult)
    assert res.sample_rate == 48000
    assert res.channels == 6
    assert res.channel_layout == "5.1(side)"
    assert res.duration_seconds == pytest.approx(123.456)
    assert res.codec_name == "pcm_s24le"
    assert res.format_name == "wav,rf64"
    assert res.is_rf64 is True
    assert res.bwf_metadata == {
        "time_reference": "172800000",
        "originator": "ProTools",
        "coding_history": "A=PCM,F=48000,W=24,M=multi",
    }


def test_parse_ffprobe_json_dict_duration_fallback() -> None:
    payload = {
        "streams": [
            {
                "codec_type": "audio",
                "sample_rate": "48000",
                "channels": 2,
            }
        ],
        "format": {"format_name": "wav", "duration": "10.0"},
    }
    res = parse_ffprobe_json(payload)
    assert res.is_rf64 is False
    assert res.duration_seconds == pytest.approx(10.0)
    assert res.channel_layout is None
    assert res.bwf_metadata == {}


def test_parse_ffprobe_json_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="Invalid ffprobe JSON"):
        parse_ffprobe_json("{not-json")
    with pytest.raises(TypeError, match="Expected JSON string or dict"):
        parse_ffprobe_json(123)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="root must be an object"):
        parse_ffprobe_json("[]")
    with pytest.raises(ValueError, match="No audio stream found"):
        parse_ffprobe_json({"streams": []})


def test_probe_audio_success(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "streams": [{"codec_type": "audio", "sample_rate": "48000", "channels": 2}],
        "format": {"format_name": "wav", "duration": "5.25"},
    }

    def fake_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=0,
            stdout=json.dumps(payload),
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    res = probe_audio(Path("ok.wav"))
    assert res.sample_rate == 48000
    assert res.channels == 2
    assert res.duration_seconds == pytest.approx(5.25)


def test_probe_audio_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=1,
            stdout="",
            stderr="file not found",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="ffprobe failed"):
        probe_audio(Path("missing.wav"))
