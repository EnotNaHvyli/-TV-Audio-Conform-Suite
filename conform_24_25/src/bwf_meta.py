"""64-bit BWF TimeReference and metadata helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

MAX_UINT64 = (1 << 64) - 1
DEFAULT_SAMPLE_RATE = 48000

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^\d{2}:\d{2}:\d{2}$")


def _validate_time_reference(time_reference: int) -> int:
    if isinstance(time_reference, bool) or not isinstance(time_reference, int):
        raise TypeError("time_reference must be an int.")
    if not (0 <= time_reference <= MAX_UINT64):
        raise ValueError(f"time_reference must be in [0, {MAX_UINT64}].")
    return time_reference


def _validate_sample_rate(sample_rate: int, name: str = "sample_rate") -> int:
    if isinstance(sample_rate, bool) or not isinstance(sample_rate, int):
        raise TypeError(f"{name} must be an int.")
    if sample_rate <= 0:
        raise ValueError(f"{name} must be positive.")
    return sample_rate


@dataclass(frozen=True)
class BwfMetadata:
    """Broadcast Wave Format (BWF) core metadata payload."""

    time_reference: int
    originator: str | None = None
    originator_reference: str | None = None
    origination_date: str | None = None
    origination_time: str | None = None
    coding_history: str | None = None
    description: str | None = None
    umid: str | None = None

    def __post_init__(self) -> None:
        _validate_time_reference(self.time_reference)
        if self.origination_date is not None and not _DATE_RE.match(
            self.origination_date
        ):
            raise ValueError("origination_date must match YYYY-MM-DD.")
        if self.origination_time is not None and not _TIME_RE.match(
            self.origination_time
        ):
            raise ValueError("origination_time must match HH:MM:SS.")


def scale_time_reference(
    time_reference: int,
    src_sample_rate: int,
    dst_sample_rate: int = DEFAULT_SAMPLE_RATE,
) -> int:
    """Scale a 64-bit BWF TimeReference between sample rates."""
    _validate_time_reference(time_reference)
    _validate_sample_rate(src_sample_rate, name="src_sample_rate")
    _validate_sample_rate(dst_sample_rate, name="dst_sample_rate")
    scaled = round(time_reference * dst_sample_rate / src_sample_rate)
    return _validate_time_reference(scaled)


def time_reference_to_seconds(
    time_reference: int,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
) -> float:
    """Convert a 64-bit BWF TimeReference to seconds."""
    _validate_time_reference(time_reference)
    _validate_sample_rate(sample_rate)
    return time_reference / sample_rate


def seconds_to_time_reference(
    seconds: float,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
) -> int:
    """Convert non-negative seconds to a 64-bit BWF TimeReference."""
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        raise TypeError("seconds must be a float or int.")
    if seconds < 0:
        raise ValueError("seconds must be non-negative.")
    _validate_sample_rate(sample_rate)
    return _validate_time_reference(round(seconds * sample_rate))


def build_bwfmetaedit_args(
    input_path: Path,
    metadata: BwfMetadata,
    bwfmetaedit_bin: str = "bwfmetaedit",
) -> list[str]:
    """Build CLI arguments for applying BWF metadata with bwfmetaedit."""
    if not isinstance(input_path, Path):
        raise TypeError("input_path must be a Path.")
    if not isinstance(metadata, BwfMetadata):
        raise TypeError("metadata must be a BwfMetadata instance.")
    if not isinstance(bwfmetaedit_bin, str) or not bwfmetaedit_bin:
        raise ValueError("bwfmetaedit_bin must be a non-empty string.")

    args = [
        bwfmetaedit_bin,
        "--in-core",
        f"--Timereference={metadata.time_reference}",
    ]
    optional_flags = (
        ("--Originator", metadata.originator),
        ("--OriginatorReference", metadata.originator_reference),
        ("--OriginationDate", metadata.origination_date),
        ("--OriginationTime", metadata.origination_time),
        ("--CodingHistory", metadata.coding_history),
        ("--Description", metadata.description),
        ("--UMID", metadata.umid),
    )
    for flag, value in optional_flags:
        if value is not None:
            args.append(f"{flag}={value}")

    args.append(str(input_path))
    return args
