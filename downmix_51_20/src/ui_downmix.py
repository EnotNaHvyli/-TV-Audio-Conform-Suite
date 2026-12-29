"""Standalone dark GUI for downmix_51_20 (5.1/7.1 -> 2.0 Lo/Ro)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from downmix_51_20.src.downmix_dsp import downmix_51_to_20  # noqa: F401

BG = "#1e1e1e"
SURFACE = "#252526"
FG = "#e0e0e0"
MUTED = "#9e9e9e"
ACCENT = "#0e639c"
BORDER = "#3a3a3c"
FONT = ("Segoe UI", 9)
MONO = ("Consolas", 9)

COMPRESSED_CODECS: frozenset[str] = frozenset({"ac3", "eac3", "truehd", "dts", "dca"})
_SUBPROCESS_FLAGS = (
    getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
)


def _app_base_dir() -> Path:
    """Return executable directory when frozen, or project root from source."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def find_binary(name: str, base_dir: Path | None = None) -> str | None:
    """Resolve ffmpeg/ffprobe without relying on _MEIxxxxxx or PATH when frozen."""
    exe_name = name if name.lower().endswith(".exe") else f"{name}.exe"
    if base_dir is not None:
        for candidate in (base_dir / exe_name, base_dir / "bin" / exe_name):
            if candidate.is_file():
                return str(candidate)
        return None

    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        for candidate in (exe_dir / exe_name, exe_dir / "bin" / exe_name):
            if candidate.is_file():
                return str(candidate)
        return None

    project_root = Path(__file__).resolve().parents[2]
    module_root = Path(__file__).resolve().parents[1]
    for candidate in (
        project_root / exe_name,
        project_root / "dist" / exe_name,
        module_root / "bin" / exe_name,
        project_root / "bin" / exe_name,
    ):
        if candidate.is_file():
            return str(candidate)
    return shutil.which(name) or shutil.which(exe_name)


def check_binaries(
    ffmpeg_bin: str = "ffmpeg",
    ffprobe_bin: str = "ffprobe",
    base_dir: Path | None = None,
) -> dict[str, str | None]:
    """Return resolved paths for required ffmpeg/ffprobe binaries."""
    return {
        "ffmpeg": find_binary(ffmpeg_bin, base_dir=base_dir),
        "ffprobe": find_binary(ffprobe_bin, base_dir=base_dir),
    }


def format_missing_binaries_message(missing: list[str], expected_dir: Path | None = None) -> str:
    """Return a clear, actionable message naming the expected folder."""
    folder = expected_dir if expected_dir is not None else _app_base_dir()
    names = ", ".join(f"{m}.exe" if not m.lower().endswith(".exe") else m for m in missing)
    return (
        f"Missing required binaries: {names}.\n"
        f"Place them next to the executable in:\n{folder}\n"
        f"(or in {folder / 'bin'})."
    )


def validate_inputs(
    input_audio: str,
    output_path: str,
    ref_video: str,
) -> list[str]:
    """Validate required GUI inputs before Analyze/Run."""
    errors: list[str] = []
    if not input_audio.strip():
        errors.append("Input audio path is required.")
    if not output_path.strip():
        errors.append("Output path is required.")
    if not ref_video.strip():
        errors.append("25 fps reference video path is required.")
    return errors


def detect_surround_layout(channel_layout: str | None, channels: int | None) -> str:
    """Auto-detect 5.1 / 7.1 via ffprobe channel_layout with fallback to channels."""
    layout = (channel_layout or "").strip().lower()
    if "7.1" in layout:
        return "7.1"
    if "5.1" in layout:
        return "5.1"
    if channels == 8:
        return "7.1"
    if channels == 6:
        return "5.1"
    if channels == 2:
        return "2.0"
    if channels == 1:
        return "1.0"
    return f"{channels} ch" if channels and channels > 0 else "unknown"


def build_pan_filter(layout: str, *, include_lfe: bool = False) -> str:
    """Return explicit Lo/Ro ffmpeg pan filter for 5.1 -> 2.0 or 7.1 -> 2.0."""
    lfe_gain = "0.5000*LFE+" if include_lfe else ""
    if layout == "7.1":
        return (
            f"pan=stereo|"
            f"c0=1.0*FL+0.7071*FC+{lfe_gain}0.7071*SL+0.7071*BL|"
            f"c1=1.0*FR+0.7071*FC+{lfe_gain}0.7071*SR+0.7071*BR"
        )
    # Default: explicit 5.1 -> 2.0 Lo/Ro matrix (LFE off by default)
    return (
        f"pan=stereo|"
        f"c0=1.0*FL+0.7071*FC+{lfe_gain}0.7071*SL|"
        f"c1=1.0*FR+0.7071*FC+{lfe_gain}0.7071*SR"
    )


def build_downmix_ffmpeg_cmd(
    input_path: Path,
    output_path: Path,
    *,
    codec_name: str,
    layout: str,
    include_lfe: bool = False,
    ffmpeg_bin: str = "ffmpeg",
    progress_pipe: str | None = None,
    no_stats: bool = False,
) -> list[str]:
    """Decode AC-3/E-AC-3/TrueHD/DTS to 48 kHz/32-bit float before downmix; export 48 kHz/24-bit BWF."""
    norm_codec = codec_name.strip().lower()
    pan_filter = build_pan_filter(layout, include_lfe=include_lfe)
    if norm_codec in COMPRESSED_CODECS:
        afilter = f"aformat=sample_fmts=flt:sample_rates=48000,{pan_filter}"
    else:
        afilter = pan_filter

    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(input_path),
        "-vn",
        "-af",
        afilter,
        "-c:a",
        "pcm_s24le",
        "-ar",
        "48000",
        "-write_bext",
        "1",
        str(output_path),
    ]

    # Progress pipe (must be last argument for ffmpeg's internal pipe mechanism)
    if progress_pipe and no_stats:
        cmd.insert(-1, "-nostats")
        cmd.append("-progress")
        cmd.append(progress_pipe)
        cmd.append("1")  # timestamp format is not used; we'll parse from the progress pipe

    return cmd


def run_downmix_ffmpeg(
    input_path: Path,
    output_path: Path,
    *,
    codec_name: str,
    layout: str,
    include_lfe: bool = False,
    ffmpeg_bin: str = "ffmpeg",
    progress_pipe: str | None = None,
) -> tuple[bool, str]:
    """Create parent dir, run ffmpeg downmix with progress pipe, and return full stderr on failure."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = build_downmix_ffmpeg_cmd(
        input_path,
        output_path,
        codec_name=codec_name,
        layout=layout,
        include_lfe=include_lfe,
        ffmpeg_bin=ffmpeg_bin,
        progress_pipe=progress_pipe,
        no_stats=True,
    )
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        check=False,
        creationflags=_SUBPROCESS_FLAGS,
    )
    if res.returncode != 0:
        return False, f"ffmpeg exited with code {res.returncode}\n{res.stderr}"
    if not output_path.exists() or output_path.stat().st_size == 0:
        return False, f"Output file missing or empty: {output_path}\n{res.stderr}"
    return True, f"Downmix completed ({layout} -> 2.0): {output_path}"


def build_default_output_path(input_audio: str, output_dir: str) -> str:
    """Return <output_dir>/<input_stem>_Stereo.wav."""
    stem = Path(input_audio).stem or "output"
    return str(Path(output_dir) / f"{stem}_Stereo.wav")


def _probe_stream_summary(
    path: Path,
    *,
    kind: str,
    ffprobe_bin: str,
) -> dict[str, str]:
    """Run separate ffprobe call for Input audio or Ref video."""
    if not path.exists():
        return {"status": "Missing"}
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_entries",
        (
            "format=format_name,duration,bit_rate:"
            "stream=codec_type,codec_name,profile,sample_rate,channels,"
            "channel_layout,bits_per_sample,bits_per_raw_sample,sample_fmt,"
            "bit_rate,r_frame_rate"
        ),
        "-of",
        "json",
        str(path),
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        check=False,
        creationflags=_SUBPROCESS_FLAGS,
    )
    if res.returncode != 0:
        return {"status": f"ffprobe error ({res.returncode})"}
    data = json.loads(res.stdout or "{}")
    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    container = str(fmt.get("format_name") or "unknown")
    dur = fmt.get("duration")
    dur_str = f"{float(dur):.2f}s" if dur is not None else "N/A"
    if kind == "video":
        vstream = next((s for s in streams if s.get("codec_type") == "video"), {})
        astreams = [s for s in streams if s.get("codec_type") == "audio"]
        fps = str(vstream.get("r_frame_rate") or "unknown")
        vbr = vstream.get("bit_rate") or fmt.get("bit_rate")
        br_str = f"{int(vbr) // 1000} kbps" if vbr else "N/A"
        a_info = (
            f"{len(astreams)} ({astreams[0].get('codec_name', '?')}, {astreams[0].get('channels', '?')}ch)"
            if astreams
            else "none"
        )
        return {
            "container": container,
            "codec": str(vstream.get("codec_name") or "unknown"),
            "channels": f"audio streams: {a_info}",
            "sr_br": f"{fps} / {br_str}",
            "bit_depth": "N/A",
            "duration": dur_str,
            "loudness": "N/A",
            "status": "OK",
        }
    astream = next((s for s in streams if s.get("codec_type") == "audio"), {})
    codec = str(astream.get("codec_name") or "unknown")
    ch_raw = astream.get("channels")
    try:
        ch_int = int(ch_raw) if ch_raw is not None else None
    except (ValueError, TypeError):
        ch_int = None
    layout = detect_surround_layout(astream.get("channel_layout"), ch_int)
    sr = astream.get("sample_rate")
    br = astream.get("bit_rate") or fmt.get("bit_rate")
    sr_br = f"{sr or 'N/A'} Hz / {int(br) // 1000} kbps" if br else f"{sr or 'N/A'} Hz"
    raw_bits = astream.get("bits_per_raw_sample") or astream.get("bits_per_sample")
    bit_depth = "N/A" if codec.lower() in COMPRESSED_CODECS else (f"{raw_bits}-bit" if raw_bits else "N/A")
    return {
        "container": container,
        "codec": codec,
        "channels": layout,
        "sr_br": sr_br,
        "bit_depth": bit_depth,
        "duration": dur_str,
        "loudness": "pending",
        "status": "OK",
    }


def _probe_video_fps(ref_video: Path, ffprobe_bin: str) -> str:
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=r_frame_rate",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(ref_video),
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        check=False,
        creationflags=_SUBPROCESS_FLAGS,
    )
    if res.returncode != 0:
        return f"error ({res.stderr.strip() or res.returncode})"
    return res.stdout.strip() or "unknown"


def _probe_audio_meta(audio_path: Path, ffprobe_bin: str) -> dict[str, str]:
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=sample_rate,channels,channel_layout,codec_name:format_tags",
        "-of",
        "json",
        str(audio_path),
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        check=False,
        creationflags=_SUBPROCESS_FLAGS,
    )
    if res.returncode != 0:
        return {}
    data = json.loads(res.stdout or "{}")
    stream = (data.get("streams") or [{}])[0]
    tags = (data.get("format") or {}).get("tags") or {}
    channels_raw = stream.get("channels")
    try:
        channels_int = int(channels_raw) if channels_raw is not None else None
    except (ValueError, TypeError):
        channels_int = None
    layout = detect_surround_layout(stream.get("channel_layout"), channels_int)
    meta = {
        "sample_rate": str(stream.get("sample_rate", "unknown")),
        "channels": str(channels_raw if channels_raw is not None else "unknown"),
        "channel_layout": str(stream.get("channel_layout", "")),
        "detected_layout": layout,
        "codec": str(stream.get("codec_name", "unknown")),
    }
    for k, v in tags.items():
        meta[str(k)] = str(v)
    return meta


def _measure_lufs(audio_path: Path, ffmpeg_bin: str) -> str:
    cmd = [
        ffmpeg_bin,
        "-nostats",
        "-i",
        str(audio_path),
        "-filter_complex",
        "ebur128=framelog=verbose",
        "-f",
        "null",
        "-",
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        check=False,
        creationflags=_SUBPROCESS_FLAGS,
    )
    for line in reversed(res.stderr.splitlines()):
        stripped = line.strip()
        if stripped.startswith("I:") and "LUFS" in stripped:
            return stripped
    return "unavailable"


def format_analysis_report(
    ref_fps: str,
    lufs: str,
    metadata: dict[str, str],
) -> str:
    """Format analysis output for the GUI log box."""
    lines = [
        f"Reference Video FPS : {ref_fps}",
        f"Integrated Loudness : {lufs}",
    ]
    if metadata:
        meta_str = ", ".join(f"{k}={v}" for k, v in sorted(metadata.items()))
        lines.append(f"Metadata            : {meta_str}")
    else:
        lines.append("Metadata            : (none)")
    return "\n".join(lines)



def _probe_file_report(ffprobe_bin: str, file_path: str, label: str) -> list[str]:
    import json
    import subprocess
    from pathlib import Path

    if not file_path or not Path(file_path).exists():
        return [f"--- {label} ---", "Файл: N/A"]

    cmd = [
        ffprobe_bin,
        "-v", "error",
        "-show_entries",
        "format=duration,size:stream=codec_type,codec_name,channels,channel_layout,sample_rate,bits_per_sample,bits_per_raw_sample,r_frame_rate,avg_frame_rate",
        "-of", "json",
        file_path,
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        check=False,
        creationflags=_SUBPROCESS_FLAGS,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return [f"--- {label} ---", f"Файл: {Path(file_path).name}", "ffprobe: N/A"]

    data = json.loads(proc.stdout)
    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})

    dur_raw = fmt.get("duration")
    dur_str = "N/A"
    if dur_raw is not None:
        sec = float(dur_raw)
        total_ms = round(sec * 1000)
        ms = total_ms % 1000
        total_s = total_ms // 1000
        s = total_s % 60
        m = (total_s // 60) % 60
        h = total_s // 3600
        dur_str = f"{h:02d}:{m:02d}:{s:02d}.{ms:03d} ({sec:.3f}s)"

    fps_str = v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate") or "N/A (audio)"
    if fps_str in {"0/0", ""}:
        fps_str = "N/A (audio)"

    codec = a_stream.get("codec_name") or v_stream.get("codec_name") or "N/A"
    ch = a_stream.get("channels", "N/A")
    layout = a_stream.get("channel_layout") or ""
    sr = a_stream.get("sample_rate", "N/A")
    bd = a_stream.get("bits_per_raw_sample") or a_stream.get("bits_per_sample") or "N/A"
    size_mb = float(fmt["size"]) / (1024 * 1024) if fmt.get("size") else 0.0

    return [
        f"--- {label} ---",
        f"Файл:             {Path(file_path).name}",
        f"Codec / BitDepth: {codec} / {bd}",
        f"Канали / Layout:  {ch} ({layout})" if layout else f"Канали:           {ch}",
        f"Sample Rate:      {sr} Hz",
        f"FPS:              {fps_str}",
        f"Хронометраж:      {dur_str}",
        f"Розмір:           {size_mb:.1f} MB",
    ]


def _extract_dur_float(ffprobe_bin: str, file_path: str) -> float | None:
    import json
    import subprocess
    from pathlib import Path

    if not file_path or not Path(file_path).exists():
        return None
    cmd = [
        ffprobe_bin,
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "json",
        file_path,
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        check=False,
        creationflags=_SUBPROCESS_FLAGS,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    dur = (json.loads(proc.stdout).get("format") or {}).get("duration")
    return float(dur) if dur is not None else None


def _show_downmix_done_popup(
    parent,
    ffprobe_bin: str,
    input_path: str,
    ref_path: str,
    output_path: str,
) -> None:
    import tkinter as tk

    in_s = _extract_dur_float(ffprobe_bin, input_path)
    ref_s = _extract_dur_float(ffprobe_bin, ref_path)
    out_s = _extract_dur_float(ffprobe_bin, output_path)

    delta_lines: list[str] = []
    if out_s is not None and in_s is not None:
        d_in = (out_s - in_s) * 1000.0
        tag = "OK" if abs(d_in) <= 40.0 else "CHECK"
        delta_lines.append(f"Sync Delta vs Input: {d_in:+.1f} ms [{tag}]")
    if out_s is not None and ref_s is not None:
        d_ref = (out_s - ref_s) * 1000.0
        d_fr = (out_s - ref_s) * 25.0
        tag = "OK" if abs(d_ref) <= 40.0 else "CHECK"
        delta_lines.append(
            f"Sync Delta vs Ref:   {d_ref:+.1f} ms ({d_fr:+.2f} fr @25) [{tag}]"
        )
    if not delta_lines:
        delta_lines.append("Sync Delta (ms):     N/A")

    lines = [
        "DONE",
        "",
        *delta_lines,
        "",
        *_probe_file_report(ffprobe_bin, input_path, "Input audio"),
        "",
        *_probe_file_report(ffprobe_bin, ref_path, "25fps ref video"),
        "",
        *_probe_file_report(ffprobe_bin, output_path, "Output Stereo WAV"),
    ]

    win = tk.Toplevel(parent)
    win.title("DONE")
    win.geometry("620x540")
    win.transient(parent)
    win.grab_set()

    tk.Label(win, text="DONE", font=("Segoe UI", 16, "bold")).pack(pady=(12, 6))

    txt = tk.Text(win, wrap="word", font=("Consolas", 10), height=23)
    txt.insert("1.0", "\n".join(lines))
    txt.configure(state="disabled")
    txt.pack(fill="both", expand=True, padx=12, pady=6)

    btn = tk.Button(win, text="OK", width=14, command=win.destroy)
    btn.pack(pady=(4, 12))
    btn.focus_set()


class DownmixApp(tk.Tk):
    """Thin fixed-size dark GUI wrapper over downmix_51_20."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Downmix 5.1 / 7.1 -> 2.0 (Lo/Ro)")
        self.configure(bg=BG)
        self.geometry("760x580")
        self.resizable(False, False)

        self.input_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.ref_video_var = tk.StringVar()
        self.lfe_var = tk.BooleanVar(value=False)

        self._build_styles()
        self._build_ui()

    def _build_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "Dark.Treeview",
            background=SURFACE,
            foreground=FG,
            fieldbackground=SURFACE,
            rowheight=22,
            borderwidth=0,
            font=MONO,
        )
        style.configure(
            "Dark.Treeview.Heading",
            background=BORDER,
            foreground=FG,
            font=FONT,
            relief=tk.FLAT,
        )

    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 5}
        frame = tk.Frame(self, bg=BG)
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        self._add_path_row(frame, 0, "Input audio:", self.input_var, self._browse_input)
        self._add_path_row(frame, 1, "Output path:", self.output_var, self._browse_output)
        self._add_path_row(
            frame, 2, "25fps ref video*:", self.ref_video_var, self._browse_ref
        )

        opts = tk.Frame(frame, bg=BG)
        opts.grid(row=3, column=0, columnspan=3, sticky="w", **pad)
        tk.Checkbutton(
            opts,
            text="Include LFE (off by default)",
            variable=self.lfe_var,
            bg=BG,
            fg=FG,
            selectcolor=SURFACE,
            activebackground=BG,
            activeforeground=FG,
            font=FONT,
        ).pack(side=tk.LEFT)

        btns = tk.Frame(frame, bg=BG)
        btns.grid(row=4, column=0, columnspan=3, sticky="w", **pad)
        self.analyze_btn = tk.Button(
            btns,
            text="Analyze",
            command=self._on_analyze,
            bg=SURFACE,
            fg=FG,
            activebackground=BORDER,
            activeforeground=FG,
            relief=tk.FLAT,
            padx=14,
            pady=4,
            font=FONT,
        )
        self.analyze_btn.pack(side=tk.LEFT, padx=(0, 8))
        self.run_btn = tk.Button(
            btns,
            text="Run Downmix",
            command=self._on_run,
            bg=ACCENT,
            fg="#ffffff",
            activebackground="#1177bb",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            padx=14,
            pady=4,
            font=FONT,
        )
        self.run_btn.pack(side=tk.LEFT)

        tk.Label(frame, text="Analysis (Input audio | 25fps ref video):", bg=BG, fg=MUTED, font=FONT).grid(
            row=5, column=0, columnspan=3, sticky="w", padx=10, pady=(6, 0)
        )
        self.probe_table = ttk.Treeview(
            frame,
            columns=("field", "input", "ref"),
            show="headings",
            height=8,
            style="Dark.Treeview",
        )
        self.probe_table.heading("field", text="Field")
        self.probe_table.heading("input", text="Input audio")
        self.probe_table.heading("ref", text="25fps ref video")
        self.probe_table.column("field", width=155, minwidth=130, anchor="w", stretch=False)
        self.probe_table.column("input", width=275, minwidth=200, anchor="w", stretch=True)
        self.probe_table.column("ref", width=275, minwidth=200, anchor="w", stretch=True)
        self.probe_table.grid(row=6, column=0, columnspan=3, sticky="ew", padx=10, pady=4)
        self._update_table({}, {})

        tk.Label(frame, text="Log:", bg=BG, fg=MUTED, font=FONT).grid(
            row=7, column=0, sticky="w", padx=10, pady=(6, 0)
        )
        self.log_box = scrolledtext.ScrolledText(
            frame,
            height=8,
            bg=SURFACE,
            fg=FG,
            insertbackground=FG,
            relief=tk.FLAT,
            font=MONO,
            state=tk.DISABLED,
        )
        self.log_box.grid(row=8, column=0, columnspan=3, sticky="nsew", padx=10, pady=4)
        frame.columnconfigure(1, weight=1)

    def _update_table(self, inp: dict[str, str], ref: dict[str, str]) -> None:
        rows = [
            ("Container", inp.get("container", "N/A"), ref.get("container", "N/A")),
            ("Codec", inp.get("codec", "N/A"), ref.get("codec", "N/A")),
            ("Channels/Layout", inp.get("channels", "N/A"), ref.get("channels", "N/A")),
            ("Sample Rate/Bitrate", inp.get("sr_br", "N/A"), ref.get("sr_br", "N/A")),
            ("BitDepth", inp.get("bit_depth", "N/A"), ref.get("bit_depth", "N/A")),
            ("Duration", inp.get("duration", "N/A"), ref.get("duration", "N/A")),
            ("Loudness", inp.get("loudness", "N/A"), ref.get("loudness", "N/A")),
            ("Status", inp.get("status", "Not checked"), ref.get("status", "Not checked")),
        ]
        for item in self.probe_table.get_children():
            self.probe_table.delete(item)
        for row in rows:
            self.probe_table.insert("", tk.END, values=row)

    def _add_path_row(
        self,
        parent: tk.Frame,
        row: int,
        label: str,
        var: tk.StringVar,
        command: object,
    ) -> None:
        tk.Label(parent, text=label, bg=BG, fg=FG, font=FONT, width=16, anchor="w").grid(
            row=row, column=0, sticky="w", padx=6, pady=4
        )
        tk.Entry(
            parent,
            textvariable=var,
            bg=SURFACE,
            fg=FG,
            insertbackground=FG,
            relief=tk.FLAT,
            font=FONT,
        ).grid(row=row, column=1, sticky="ew", padx=4, pady=4)
        tk.Button(
            parent,
            text="Browse...",
            command=command,  # type: ignore[arg-type]
            bg=SURFACE,
            fg=FG,
            relief=tk.FLAT,
            padx=10,
            font=FONT,
        ).grid(row=row, column=2, padx=6, pady=4)

    def _browse_input(self) -> None:
        path = filedialog.askopenfilename(
            title="Select 5.1 / 7.1 input audio",
            filetypes=[
                ("Audio/Media files", "*.wav *.bwf *.flac *.aiff *.ac3 *.eac3 *.dts *.thd *.mp4 *.mkv *.mxf"),
                ("All", "*.*"),
            ],
        )
        if path:
            self.input_var.set(path)

    def _browse_output(self) -> None:
        out_dir = filedialog.askdirectory(
            title="Select output folder for 2.0 WAV",
        )
        if out_dir:
            self.output_var.set(build_default_output_path(self.input_var.get(), out_dir))

    def _browse_ref(self) -> None:
        path = filedialog.askopenfilename(
            title="Select 25 fps reference video",
            filetypes=[("Video files", "*.mp4 *.mov *.mxf *.mkv"), ("All", "*.*")],
        )
        if path:
            self.ref_video_var.set(path)

    def _log(self, msg: str) -> None:
        self.after(0, self._append_log, msg)

    def _append_log(self, msg: str) -> None:
        self.log_box.configure(state=tk.NORMAL)
        self.log_box.insert(tk.END, msg + "\n")
        self.log_box.see(tk.END)
        self.log_box.configure(state=tk.DISABLED)

    def _set_busy(self, busy: bool) -> None:
        state = tk.DISABLED if busy else tk.NORMAL
        self.after(0, lambda: self.analyze_btn.configure(state=state))
        self.after(0, lambda: self.run_btn.configure(state=state))

    def _check_ready(self) -> dict[str, str] | None:
        errors = validate_inputs(
            self.input_var.get(), self.output_var.get(), self.ref_video_var.get()
        )
        if errors:
            for err in errors:
                self._log(f"[ERROR] {err}")
            return None
        bins = check_binaries()
        missing = [k for k, v in bins.items() if v is None]
        if missing:
            msg = format_missing_binaries_message(missing)
            self._log(f"[ERROR] {msg.replace(chr(10), ' ')}")
            try:
                messagebox.showerror("Missing Binaries", msg, parent=self)
            except tk.TclError:
                pass
            return None
        return {"ffmpeg": str(bins["ffmpeg"]), "ffprobe": str(bins["ffprobe"])}

    def _on_analyze(self) -> None:
        bins = self._check_ready()
        if not bins:
            return
        self._set_busy(True)
        threading.Thread(target=self._analyze_worker, args=(bins,), daemon=True).start()

    def _analyze_worker(self, bins: dict[str, str]) -> None:
        try:
            in_path = Path(self.input_var.get())
            ref_path = Path(self.ref_video_var.get())
            self._log("[INFO] Running separate ffprobe analysis for Input audio and Ref video...")
            inp = _probe_stream_summary(in_path, kind="audio", ffprobe_bin=bins["ffprobe"])
            ref = _probe_stream_summary(ref_path, kind="video", ffprobe_bin=bins["ffprobe"])
            inp["loudness"] = _measure_lufs(in_path, bins["ffmpeg"])
            self.after(0, lambda: self._update_table(inp, ref))
            self._log("[INFO] Analysis complete.")
        except Exception as exc:  # noqa: BLE001
            self._log(f"[ERROR] Analyze failed: {exc}")
        finally:
            self._set_busy(False)

    def _on_run(self) -> None:
        bins = self._check_ready()
        if not bins:
            return
        self._set_busy(True)
        threading.Thread(target=self._run_worker, args=(bins,), daemon=True).start()

    def _run_worker(self, bins: dict[str, str]) -> None:
        try:
            in_path = Path(self.input_var.get())
            out_path = Path(self.output_var.get())
            include_lfe = self.lfe_var.get()
            meta = _probe_audio_meta(in_path, bins["ffprobe"])
            layout = meta.get("detected_layout", "5.1")
            codec = meta.get("codec", "unknown")
            lfe_state = "ON" if include_lfe else "OFF"
            self._log(
                f"[INFO] Running {layout} -> 2.0 downmix (codec={codec}, LFE={lfe_state}, "
                "48 kHz / 24-bit BWF)..."
            )
            ok, detail = run_downmix_ffmpeg(
                in_path,
                out_path,
                codec_name=codec,
                layout=layout,
                include_lfe=include_lfe,
                ffmpeg_bin=bins["ffmpeg"],
            )
            if not ok:
                self._log(f"[ERROR] {detail}")
                return
            self._log(f"[OK] {detail}")
            if out_path.exists() and out_path.stat().st_size > 0:
                self.after(0, self._notify_done_with_report)
        except Exception as exc:  # noqa: BLE001
            self._log(f"[ERROR] Downmix failed: {exc}")
        finally:
            self._set_busy(False)

    def _notify_done_with_report(self) -> None:
        bins = check_binaries()
        ffprobe_bin = bins.get("ffprobe")
        if not ffprobe_bin:
            msg = format_missing_binaries_message(["ffprobe"])
            self._log(f"[ERROR] {msg.replace(chr(10), ' ')}")
            try:
                messagebox.showerror("Missing Binaries", msg, parent=self)
            except tk.TclError:
                pass
            return
        _show_downmix_done_popup(
            self,
            ffprobe_bin,
            self.input_var.get().strip(),
            self.ref_video_var.get().strip(),
            self.output_var.get().strip(),
        )


def main() -> None:
    app = DownmixApp()
    app.mainloop()


if __name__ == "__main__":
    main()
