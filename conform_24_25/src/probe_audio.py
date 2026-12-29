from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

_BWF_TAG_KEYS = frozenset(
    {
        "time_reference",
        "originator",
        "originator_reference",
        "origination_date",
        "origination_time",
        "coding_history",
        "description",
        "umid",
        "loudness_value",
        "loudness_range",
        "max_true_peak_level",
        "max_momentary_loudness",
        "max_short_term_loudness",
    }
)


@dataclass(frozen=True)
class AudioProbeResult:
    """Parsed metadata from ffprobe for an audio stream."""

    sample_rate: int
    channels: int
    channel_layout: str | None
    duration_seconds: float | None
    codec_name: str | None
    format_name: str | None
    is_rf64: bool
    bwf_metadata: dict[str, str]


def build_ffprobe_cmd(input_path: Path, ffprobe_bin: str = "ffprobe") -> list[str]:
    """Build the ffprobe command to inspect the first audio stream as JSON."""
    return [
        ffprobe_bin,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        "-select_streams",
        "a:0",
        str(input_path),
    ]


def _extract_optional_float(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _extract_bwf_metadata(tags: object) -> dict[str, str]:
    if not isinstance(tags, dict):
        return {}
    result: dict[str, str] = {}
    for key, value in tags.items():
        if not isinstance(key, str):
            continue
        norm_key = key.lower()
        if norm_key in _BWF_TAG_KEYS and value is not None:
            result[norm_key] = str(value)
    return result


def _detect_rf64(
    format_name: str | None,
    codec_name: str | None,
    format_tags: object,
    stream_tags: object,
) -> bool:
    if format_name and "rf64" in format_name.lower():
        return True
    if codec_name and "rf64" in codec_name.lower():
        return True
    for tags in (format_tags, stream_tags):
        if isinstance(tags, dict):
            for key, value in tags.items():
                if "rf64" in str(key).lower() or "rf64" in str(value).lower():
                    return True
    return False


def parse_ffprobe_json(raw_json: str | dict[str, object]) -> AudioProbeResult:
    """Parse ffprobe JSON output (string or dict) into an AudioProbeResult."""
    if isinstance(raw_json, str):
        try:
            data = json.loads(raw_json)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid ffprobe JSON: {exc}") from exc
    elif isinstance(raw_json, dict):
        data = raw_json
    else:
        raise TypeError("Expected JSON string or dict for ffprobe output.")

    if not isinstance(data, dict):
        raise TypeError("ffprobe JSON root must be an object.")

    streams = data.get("streams")
    if not isinstance(streams, list) or not streams:
        raise ValueError("No audio stream found in ffprobe output.")

    audio_stream = next(
        (
            stream
            for stream in streams
            if isinstance(stream, dict)
            and stream.get("codec_type", "audio") == "audio"
        ),
        None,
    )
    if audio_stream is None:
        raise ValueError("No audio stream found in ffprobe output.")

    raw_sample_rate = audio_stream.get("sample_rate")
    raw_channels = audio_stream.get("channels")
    try:
        sample_rate = int(raw_sample_rate)
    except (TypeError, ValueError) as exc:
        raise ValueError("Missing or invalid audio stream sample_rate.") from exc
    try:
        channels = int(raw_channels)
    except (TypeError, ValueError) as exc:
        raise ValueError("Missing or invalid audio stream channels.") from exc

    fmt = data.get("format") if isinstance(data.get("format"), dict) else {}
    format_name = str(fmt["format_name"]) if fmt.get("format_name") is not None else None
    codec_name = (
        str(audio_stream["codec_name"])
        if audio_stream.get("codec_name") is not None
        else None
    )
    channel_layout = (
        str(audio_stream["channel_layout"])
        if audio_stream.get("channel_layout") is not None
        else None
    )

    duration_seconds = _extract_optional_float(audio_stream.get("duration"))
    if duration_seconds is None:
        duration_seconds = _extract_optional_float(fmt.get("duration"))

    format_tags = fmt.get("tags")
    stream_tags = audio_stream.get("tags")
    bwf_metadata = _extract_bwf_metadata(format_tags)
    is_rf64 = _detect_rf64(format_name, codec_name, format_tags, stream_tags)

    return AudioProbeResult(
        sample_rate=sample_rate,
        channels=channels,
        channel_layout=channel_layout,
        duration_seconds=duration_seconds,
        codec_name=codec_name,
        format_name=format_name,
        is_rf64=is_rf64,
        bwf_metadata=bwf_metadata,
    )


def probe_audio(input_path: Path, ffprobe_bin: str = "ffprobe") -> AudioProbeResult:
    """Run ffprobe on input_path and return the parsed AudioProbeResult."""
    result = subprocess.run(
        build_ffprobe_cmd(input_path, ffprobe_bin),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        check=False,
    )
    if result.returncode != 0:
        stderr = result.stderr.strip()
        raise RuntimeError(
            f"ffprobe failed (exit {result.returncode}) for {input_path}: {stderr}"
        )
    return parse_ffprobe_json(result.stdout)
