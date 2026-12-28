"""Read-only inspection of a video master reference using the bundled ffprobe."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import stat
import subprocess
import sys
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import Any

_REPARSE_POINT_ATTRIBUTE = 0x400
_EXPECTED_FRAME_RATE = Fraction(25, 1)


class ProbeError(RuntimeError):
    """Raised when a reference cannot be safely or reliably inspected."""


def _absolute_path(value: str | Path, *, label: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ProbeError(f"{label} must be an absolute path: {path}")
    if ".." in path.parts:
        raise ProbeError(f"{label} must not contain '..': {path}")
    return path


def parse_fps(value: str) -> Fraction:
    """Parse FPS string into Fraction."""
    try:
        if "/" in value:
            num, den = value.split("/", 1)
            return Fraction(int(num), int(den))
        return Fraction(value)
    except (ValueError, ZeroDivisionError):
        return Fraction(25, 1)


def detect_conform_plan(stream_fps: str | None, ref_duration: float | None, audio_duration: float) -> dict[str, Any]:
    """Detect conform plan using 4-level logic."""
    # 1) Stream FPS detection
    if stream_fps:
        try:
            fps = parse_fps(stream_fps)
            if abs(fps - Fraction(24000, 1001)) < Fraction(5, 1000):
                return {"mode": "soxr", "ratio": Fraction(24000, 1001 * 25), "source": "stream_fps (23.976)"}
            if abs(fps - Fraction(24, 1)) < Fraction(5, 1000):
                return {"mode": "soxr", "ratio": Fraction(24, 25), "source": "stream_fps (24.0)"}
        except (ValueError, ZeroDivisionError):
            fps = None

    # 2) Duration match
    if ref_duration and audio_duration > 0:
        observed = Fraction(ref_duration) / Fraction(audio_duration)
        if abs(observed - Fraction(24000, 25025)) < Fraction(3, 10000):
            return {"mode": "soxr", "ratio": Fraction(24000, 25025), "source": "duration_match (23.976)"}
        if abs(observed - Fraction(24, 25)) < Fraction(3, 10000):
            return {"mode": "soxr", "ratio": Fraction(24, 25), "source": "duration_match (24.0)"}

    # 3) Exact duration ratio (within 0.003s tolerance for near-perfect matches)
    if ref_duration and audio_duration > 0:
        observed = Fraction(ref_duration) / Fraction(audio_duration)
        if abs(observed - Fraction(24, 25)) <= Fraction(3, 10000):
            return {"mode": "soxr", "ratio": observed, "source": "exact_duration_match"}

    # 4) Rubberband for larger corrections (0.003s to 0.2s)
    if ref_duration and audio_duration > 0:
        observed = Fraction(ref_duration) / Fraction(audio_duration)
        if Fraction(3, 10000) < abs(observed - Fraction(24, 25)) <= Fraction(2, 100):
            return {"mode": "rubberband", "ratio": observed, "source": "exact_duration_ratio", "delta": float(ref_duration - audio_duration * 25/24)}

    # 5) Fallback
    return {"mode": "soxr", "ratio": Fraction(24, 25), "source": "fallback_24"}

def _check_no_reparse_components(path: Path, *, label: str) -> None:
    current = Path(path.anchor)
    if not current.anchor:
        raise ProbeError(f"{label} has no filesystem root: {path}")

    for component in path.parts[1:]:
        current /= component
        try:
            info = current.lstat()
        except OSError as exc:
            raise ProbeError(
                f"Cannot inspect {label} path component {current}: {exc}"
            ) from exc

        attributes = getattr(info, "st_file_attributes", 0)
        if stat.S_ISLNK(info.st_mode) or attributes & _REPARSE_POINT_ATTRIBUTE:
            raise ProbeError(
                f"Refusing {label} path through ReparsePoint/junction: {current}"
            )


def _require_regular_file(path: Path, *, label: str) -> None:
    _check_no_reparse_components(path, label=label)
    try:
        info = path.lstat()
    except OSError as exc:
        raise ProbeError(f"Cannot access {label} file {path}: {exc}") from exc
    if not stat.S_ISREG(info.st_mode):
        raise ProbeError(f"{label} is not a regular file: {path}")


def _run_ffprobe(
    executable: Path,
    arguments: list[str],
    *,
    timeout_seconds: float,
) -> str:
    try:
        result = subprocess.run(
            [str(executable), *arguments],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise ProbeError(
            f"ffprobe timed out after {timeout_seconds:g} seconds"
        ) from exc
    except OSError as exc:
        raise ProbeError(f"Could not run ffprobe at {executable}: {exc}") from exc

    if result.returncode:
        detail = result.stderr.strip() or f"exit code {result.returncode}"
        raise ProbeError(f"ffprobe failed: {detail}")
    return result.stdout


def _parse_fraction(value: Any) -> Fraction | None:
    if not isinstance(value, str) or not value or value == "0/0":
        return None
    try:
        return Fraction(value)
    except (ValueError, ZeroDivisionError):
        return None


def _parse_decimal(value: Any) -> Decimal | None:
    if not isinstance(value, str) or not value or value == "N/A":
        return None
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _as_float(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _timecode(*tag_groups: Any) -> str | None:
    for tags in tag_groups:
        if not isinstance(tags, dict):
            continue
        for key, value in tags.items():
            if key.casefold() == "timecode" and isinstance(value, str) and value:
                return value
    return None


def _frame_timing(
    csv_output: str,
    *,
    time_base: Fraction | None,
) -> dict[str, Any]:
    frame_count = 0
    missing_pts = 0
    non_monotonic_pts = 0
    first_pts: Decimal | None = None
    last_pts: Decimal | None = None
    previous_pts: Decimal | None = None
    min_interval: Decimal | None = None
    max_interval: Decimal | None = None
    interval_count = 0

    for row in csv.reader(io.StringIO(csv_output)):
        if not row:
            continue
        frame_count += 1
        pts = _parse_decimal(row[0].strip())
        if pts is None:
            missing_pts += 1
            continue

        if first_pts is None:
            first_pts = pts
        if previous_pts is not None:
            interval = pts - previous_pts
            if interval <= 0:
                non_monotonic_pts += 1
            else:
                interval_count += 1
                min_interval = (
                    interval if min_interval is None else min(min_interval, interval)
                )
                max_interval = (
                    interval if max_interval is None else max(max_interval, interval)
                )
        previous_pts = pts
        last_pts = pts

    warnings: list[str] = []
    if missing_pts:
        warnings.append(f"{missing_pts} frame(s) had no usable best-effort PTS.")
    if non_monotonic_pts:
        warnings.append(f"{non_monotonic_pts} frame PTS interval(s) were non-positive.")

    vfr: bool | None = None
    if frame_count < 2 or missing_pts or non_monotonic_pts or interval_count == 0:
        warnings.append(
            "VFR status could not be established from a complete monotonic PTS sequence."
        )
    elif min_interval is not None and max_interval is not None:
        tolerance = Decimal("0.000001")
        if time_base is not None:
            tick = Decimal(time_base.numerator) / Decimal(time_base.denominator)
            tolerance = max(tolerance, tick / 2)
        vfr = max_interval - min_interval > tolerance
        if vfr:
            warnings.append(
                "Frame PTS intervals vary; the reference appears to be variable-frame-rate."
            )

    return {
        "frame_count": frame_count,
        "pts_count": frame_count - missing_pts,
        "pts_start_seconds": _as_float(first_pts),
        "pts_end_seconds": _as_float(last_pts),
        "frame_interval_min_seconds": _as_float(min_interval),
        "frame_interval_max_seconds": _as_float(max_interval),
        "is_vfr": vfr,
        "warnings": warnings,
    }


def probe_reference(
    video_path: str | Path,
    *,
    ffprobe_path: str | Path | None = None,
    timeout_seconds: float = 120.0,
) -> dict[str, Any]:
    """Inspect one video reference without modifying it.

    A non-25 fps rate, VFR timing, or duration mismatch is reported as a warning;
    this function never trims or rewrites reference media.
    """
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be a positive finite number")

    media = _absolute_path(video_path, label="video")
    _require_regular_file(media, label="video")

    if ffprobe_path is None:
        executable = Path(__file__).parent.parent / "bin" / "ffprobe.exe"
    else:
        executable = Path(ffprobe_path).expanduser()
    executable = _absolute_path(executable, label="ffprobe")
    _require_regular_file(executable, label="ffprobe")

    metadata_text = _run_ffprobe(
        executable,
        [
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            (
                "stream=index,codec_name,width,height,r_frame_rate,avg_frame_rate,"
                "time_base,start_time,duration,nb_frames:stream_tags=timecode:"
                "format=duration,start_time:format_tags=timecode"
            ),
            "-of",
            "json",
            str(media),
        ],
        timeout_seconds=timeout_seconds,
    )
    try:
        metadata = json.loads(metadata_text)
    except json.JSONDecodeError as exc:
        raise ProbeError(f"ffprobe returned invalid metadata JSON: {exc}") from exc

    streams = metadata.get("streams")
    if not isinstance(streams, list) or not streams:
        raise ProbeError("No video stream was found in the reference.")
    stream = streams[0]
    container = metadata.get("format")
    if not isinstance(container, dict):
        container = {}
    tags = stream.get("tags")
    if not isinstance(tags, dict):
        tags = {}
    container_tags = container.get("tags")

    r_frame_rate = stream.get("r_frame_rate")
    avg_frame_rate = stream.get("avg_frame_rate")
    parsed_r_rate = _parse_fraction(r_frame_rate)
    parsed_avg_rate = _parse_fraction(avg_frame_rate)
    time_base = _parse_fraction(stream.get("time_base"))

    frame_output = _run_ffprobe(
        executable,
        [
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_frames",
            "-show_entries",
            "frame=best_effort_timestamp_time",
            "-of",
            "csv=p=0",
            str(media),
        ],
        timeout_seconds=timeout_seconds,
    )
    timing = _frame_timing(frame_output, time_base=time_base)
    warnings = list(timing.pop("warnings"))

    if parsed_r_rate != _EXPECTED_FRAME_RATE:
        warnings.append(f"Reported r_frame_rate is {r_frame_rate!r}, not 25/1.")
    if parsed_avg_rate != _EXPECTED_FRAME_RATE:
        warnings.append(f"Reported avg_frame_rate is {avg_frame_rate!r}, not 25/1.")

    stream_duration = _parse_decimal(stream.get("duration"))
    container_duration = _parse_decimal(container.get("duration"))
    duration_difference: Decimal | None = None
    if stream_duration is not None and container_duration is not None:
        duration_difference = stream_duration - container_duration
        one_frame = Decimal(_EXPECTED_FRAME_RATE.denominator) / Decimal(
            _EXPECTED_FRAME_RATE.numerator
        )
        if abs(duration_difference) >= one_frame:
            warnings.append(
                "Video-stream and container durations differ; review handles manually. "
                "No trimming was performed."
            )

    stream_index = stream.get("index")
    try:
        stream_index = int(stream_index)
    except (TypeError, ValueError):
        stream_index = None

    return {
        "path": str(media),
        "read_only": True,
        "handle_policy": "warn_only_no_trimming",
        "video_stream_index": stream_index,
        "codec_name": stream.get("codec_name"),
        "width": stream.get("width"),
        "height": stream.get("height"),
        "r_frame_rate": r_frame_rate,
        "avg_frame_rate": avg_frame_rate,
        "time_base": stream.get("time_base"),
        "stream_start_time_seconds": _as_float(
            _parse_decimal(stream.get("start_time"))
        ),
        "stream_duration_seconds": _as_float(stream_duration),
        "container_start_time_seconds": _as_float(
            _parse_decimal(container.get("start_time"))
        ),
        "container_duration_seconds": _as_float(container_duration),
        "stream_container_duration_difference_seconds": _as_float(duration_difference),
        "timecode": _timecode(tags, container_tags),
        **timing,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "video", type=Path, help="absolute path to the read-only video master"
    )
    parser.add_argument("--ffprobe", type=Path, help="absolute path to ffprobe.exe")
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="timeout per ffprobe invocation in seconds (default: 120)",
    )
    args = parser.parse_args(argv)

    try:
        result = probe_reference(
            args.video,
            ffprobe_path=args.ffprobe,
            timeout_seconds=args.timeout,
        )
    except ProbeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
