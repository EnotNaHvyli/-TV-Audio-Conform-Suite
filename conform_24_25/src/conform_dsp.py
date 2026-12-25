"""Pure DSP command-builder helpers for 24->25 fps TV audio conform."""

from pathlib import Path

TARGET_SAMPLE_RATE: int = 48000
RATIO_23976_TO_25_SR: int = 50050
RATIO_24_TO_25_SR: int = 50000
SOXR_PRECISION: int = 28

SOURCE_FPS_SAMPLE_RATES: dict[str, int] = {
    "23.976": RATIO_23976_TO_25_SR,
    "24": RATIO_24_TO_25_SR,
    "24.000": RATIO_24_TO_25_SR,
}


def get_conform_sample_rate(source_fps: str) -> int:
    """Return the intermediate sample rate for a 24->25 fps speedup."""
    key = source_fps.strip()
    if key not in SOURCE_FPS_SAMPLE_RATES:
        supported = ", ".join(sorted(SOURCE_FPS_SAMPLE_RATES))
        raise ValueError(f"Unsupported source_fps {source_fps!r}; expected one of: {supported}")
    return SOURCE_FPS_SAMPLE_RATES[key]


def get_time_ratio(source_fps: str) -> float:
    """Return the duration multiplier (48000 / conform_sr) for time-stretching."""
    return TARGET_SAMPLE_RATE / get_conform_sample_rate(source_fps)


def build_soxr_resample_cmd(
    input_path: Path,
    output_path: Path,
    source_fps: str,
    ffmpeg_bin: str = "ffmpeg",
) -> list[str]:
    """Build an FFmpeg SoXR varispeed conform command without auto-limiting."""
    conform_sr = get_conform_sample_rate(source_fps)
    audio_filter = (
        f"asetrate={conform_sr},"
        f"aresample={TARGET_SAMPLE_RATE}:resampler=soxr:precision={SOXR_PRECISION}"
    )
    return [
        ffmpeg_bin,
        "-i",
        str(input_path),
        "-af",
        audio_filter,
        str(output_path),
    ]


def build_rubberband_cmd(
    input_path: Path,
    output_path: Path,
    source_fps: str,
    rubberband_bin: str = "rubberband-r3",
    preserve_formants: bool = False,
) -> list[str]:
    """Build a Rubber Band pitch-preserving conform command without auto -F."""
    ratio = get_time_ratio(source_fps)
    cmd = [rubberband_bin, "-t", f"{ratio:.8f}"]
    if preserve_formants:
        cmd.append("-F")
    cmd.extend([str(input_path), str(output_path)])
    return cmd
