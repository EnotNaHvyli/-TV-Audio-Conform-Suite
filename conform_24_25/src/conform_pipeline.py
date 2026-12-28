"""Pure planning and orchestration helper for 24->25 fps TV audio conform."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .bwf_meta import BwfMetadata, build_bwfmetaedit_args, scale_time_reference
from .conform_dsp import (
    TARGET_SAMPLE_RATE,
    build_rubberband_cmd,
    build_soxr_resample_cmd,
)
from .probe_audio import AudioProbeResult, probe_audio
from .probe_ref import detect_conform_plan

SUPPORTED_MODES: frozenset[str] = frozenset({"soxr", "rubberband"})


@dataclass(frozen=True)
class ConformPlan:
    """Dry-run execution plan for conforming an audio file from 24 to 25 fps."""

    input_path: Path
    output_path: Path
    source_fps: str
    mode: str
    probe: AudioProbeResult
    dsp_cmd: list[str]
    bwf_cmd: list[str] | None
    scaled_time_reference: int | None


def _parse_non_negative_int(raw: str | None) -> int | None:
    if raw is None:
        return None
    try:
        value = int(raw.strip())
    except ValueError:
        return None
    return value if value >= 0 else None


def _build_bwf_metadata(
    bwf_tags: dict[str, str],
    scaled_time_reference: int,
) -> BwfMetadata:
    return BwfMetadata(
        time_reference=scaled_time_reference,
        originator=bwf_tags.get("originator"),
        originator_reference=bwf_tags.get("originator_reference"),
        origination_date=bwf_tags.get("origination_date"),
        origination_time=bwf_tags.get("origination_time"),
        coding_history=bwf_tags.get("coding_history"),
        description=bwf_tags.get("description"),
        umid=bwf_tags.get("umid"),
    )


def build_conform_plan(
    input_path: Path,
    output_path: Path,
    source_fps: str,
    *,
    ref_duration: float | None = None,
    mode: str = "soxr",
    preserve_formants: bool = False,
    probe_result: AudioProbeResult | None = None,
    ffmpeg_bin: str = "ffmpeg",
    rubberband_bin: str = "rubberband-r3",
    ffprobe_bin: str = "ffprobe",
    bwfmetaedit_bin: str = "bwfmetaedit",
) -> ConformPlan:
    """Build a dry-run conform plan without executing DSP or metadata commands."""
    probe = (
        probe_result
        if probe_result is not None
        else probe_audio(input_path, ffprobe_bin=ffprobe_bin)
    )

    if ref_duration is not None and probe.duration_seconds is not None:
        plan = detect_conform_plan(source_fps, ref_duration, probe.duration_seconds)
        mode = plan["mode"]
        # source_fps might need updating if detect_conform_plan suggested it?
        # The plan returns ratio, but build_conform_plan uses source_fps for build_soxr_resample_cmd/build_rubberband_cmd.

    if mode not in SUPPORTED_MODES:
        supported = ", ".join(sorted(SUPPORTED_MODES))
        raise ValueError(f"Unsupported mode {mode!r}; expected one of: {supported}")

    if mode == "soxr":
        dsp_cmd = build_soxr_resample_cmd(
            input_path,
            output_path,
            source_fps,
            ffmpeg_bin=ffmpeg_bin,
        )
    else:
        dsp_cmd = build_rubberband_cmd(
            input_path,
            output_path,
            source_fps,
            rubberband_bin=rubberband_bin,
            preserve_formants=preserve_formants,
        )

    raw_tr = probe.bwf_metadata.get("time_reference")
    parsed_tr = _parse_non_negative_int(raw_tr)
    if parsed_tr is not None:
        scaled_time_reference = scale_time_reference(
            parsed_tr,
            probe.sample_rate,
            TARGET_SAMPLE_RATE,
        )
        metadata = _build_bwf_metadata(probe.bwf_metadata, scaled_time_reference)
        bwf_cmd: list[str] | None = build_bwfmetaedit_args(
            output_path,
            metadata,
            bwfmetaedit_bin=bwfmetaedit_bin,
        )
    else:
        scaled_time_reference = None
        bwf_cmd = None

    return ConformPlan(
        input_path=input_path,
        output_path=output_path,
        source_fps=source_fps,
        mode=mode,
        probe=probe,
        dsp_cmd=dsp_cmd,
        bwf_cmd=bwf_cmd,
        scaled_time_reference=scaled_time_reference,
    )
