"""Unit tests for 64-bit BWF TimeReference and metadata helpers."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../src")))

from bwf_meta import (
    DEFAULT_SAMPLE_RATE,
    MAX_UINT64,
    BwfMetadata,
    build_bwfmetaedit_args,
    scale_time_reference,
    seconds_to_time_reference,
    time_reference_to_seconds,
)


def test_bwf_metadata_valid_and_validation() -> None:
    meta = BwfMetadata(
        time_reference=172800000,
        originator="ProTools",
        originator_reference="REF001",
        origination_date="2026-12-25",
        origination_time="23:00:00",
        coding_history="A=PCM,F=48000,W=24,M=multi",
        description="Conform master",
        umid="060A2B3401010105",
    )
    assert meta.time_reference == 172800000

    with pytest.raises(ValueError, match="time_reference must be in"):
        BwfMetadata(time_reference=-1)
    with pytest.raises(ValueError, match="time_reference must be in"):
        BwfMetadata(time_reference=MAX_UINT64 + 1)
    with pytest.raises(TypeError, match="time_reference must be an int"):
        BwfMetadata(time_reference=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        BwfMetadata(time_reference=0, origination_date="25-12-2026")
    with pytest.raises(ValueError, match="HH:MM:SS"):
        BwfMetadata(time_reference=0, origination_time="23:00")


def test_scale_time_reference() -> None:
    assert scale_time_reference(172800000, 50050, 48000) == round(
        172800000 * 48000 / 50050
    )
    assert scale_time_reference(172800000, 50000, 48000) == 165888000
    with pytest.raises(ValueError, match="must be positive"):
        scale_time_reference(100, 0, 48000)


def test_seconds_time_reference_roundtrip() -> None:
    tr = seconds_to_time_reference(3600.0, DEFAULT_SAMPLE_RATE)
    assert tr == 172800000
    assert time_reference_to_seconds(tr, DEFAULT_SAMPLE_RATE) == pytest.approx(3600.0)
    with pytest.raises(ValueError, match="non-negative"):
        seconds_to_time_reference(-1.0)
    with pytest.raises(TypeError, match="must be a float or int"):
        seconds_to_time_reference(False)  # type: ignore[arg-type]


def test_build_bwfmetaedit_args() -> None:
    meta = BwfMetadata(
        time_reference=172800000,
        originator="TV Conform",
        origination_date="2026-12-25",
    )
    args = build_bwfmetaedit_args(Path("master.wav"), meta)
    assert args == [
        "bwfmetaedit",
        "--in-core",
        "--Timereference=172800000",
        "--Originator=TV Conform",
        "--OriginationDate=2026-12-25",
        "master.wav",
    ]
    with pytest.raises(TypeError, match="input_path must be a Path"):
        build_bwfmetaedit_args("master.wav", meta)  # type: ignore[arg-type]
