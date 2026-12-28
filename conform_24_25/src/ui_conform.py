"""Standalone dark GUI for conform_24_25 (48 kHz / 24-bit, BWF)."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, scrolledtext, ttk

from conform_24_25.src.conform_pipeline import build_conform_plan
from conform_24_25.src.probe_ref import detect_conform_plan

BG = "#1e1e1e"
SURFACE = "#252526"
FG = "#e0e0e0"
MUTED = "#9e9e9e"
ACCENT = "#0e639c"
BORDER = "#3a3a3c"
WARN = "#d7ba7d"
FONT = ("Segoe UI", 9)
MONO = ("Consolas", 9)

COMPRESSED_CODECS: frozenset[str] = frozenset({"ac3", "eac3", "truehd", "dts", "dca"})
TABLE_ROWS: tuple[str, ...] = (
    "Container",
    "Codec",
    "Channels/Layout",
    "Sample Rate/Bitrate",
    "BitDepth",
    "FPS/Duration",
    "Size",
    "Status",
)


@dataclass(frozen=True)
class MediaInfo:
    """Normalized ffprobe summary for one UI column (Input / Ref video / Output)."""

    container: str = "N/A"
    codec: str = "N/A"
    profile: str = ""
    channels_layout: str = "N/A"
    sample_rate_bitrate: str = "N/A"
    bit_depth: str = "N/A"
    fps_duration: str = "N/A"
    size: str = "N/A"
    status: str = "Not checked"
    warning: str = ""
    raw_codec: str = ""
    channels: int = 0
    sample_rate: int = 0


def check_binaries(
    ffmpeg_bin: str = "ffmpeg",
    ffprobe_bin: str = "ffprobe",
) -> dict[str, str | None]:
    """Return resolved paths for required ffmpeg/ffprobe binaries."""
    return {
        "ffmpeg": shutil.which(ffmpeg_bin),
        "ffprobe": shutil.which(ffprobe_bin),
    }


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


def detect_channel_layout(channel_layout: str | None, channels: int | None) -> str:
    """Auto-detect 5.1 / 7.1 / 2.0 / 1.0 from channel_layout with channels fallback."""
    layout = (channel_layout or "").strip().lower()
    if "7.1" in layout:
        return "7.1"
    if "5.1" in layout:
        return "5.1"
    if layout in {"stereo", "2.0"}:
        return "2.0"
    if layout in {"mono", "1.0"}:
        return "1.0"

    if channels == 8:
        return "7.1"
    if channels == 6:
        return "5.1"
    if channels == 2:
        return "2.0"
    if channels == 1:
        return "1.0"
    if channels and channels > 0:
        return f"{channels} ch"
    return "N/A"


def is_atmos_or_joc(codec_name: str, profile: str) -> bool:
    """Return True if stream appears to be E-AC-3 JOC / Dolby Atmos."""
    combined = f"{codec_name} {profile}".lower()
    return "joc" in combined or "atmos" in combined


def _format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def _format_bit_depth(codec_name: str, sample_fmt: str | None, raw_bits: int | None) -> str:
    codec = codec_name.strip().lower()
    if codec in COMPRESSED_CODECS:
        return "N/A"
    if codec.startswith("pcm_"):
        if raw_bits and raw_bits > 0:
            return f"{raw_bits}-bit"
        fmt = (sample_fmt or "").lower()
        if "s32" in fmt or "flt" in fmt:
            return "32-bit"
        if "s16" in fmt:
            return "16-bit"
        if "s24" in fmt:
            return "24-bit"
    return f"{raw_bits}-bit" if raw_bits and raw_bits > 0 else "N/A"


def _parse_int(value: object, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except (ValueError, TypeError):
        return default


def probe_media_info(
    path: Path,
    *,
    kind: str,
    ffprobe_bin: str = "ffprobe",
) -> MediaInfo:
    """Run separate ffprobe analysis for an Input audio, Ref video, or Output path."""
    if not path.exists():
        return MediaInfo(status="Missing / Not created")
    size_bytes = path.stat().st_size
    if size_bytes == 0:
        return MediaInfo(size="0 B", status="Empty (0 bytes)")

    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_entries",
        (
            "format=format_name,duration,bit_rate:"
            "stream=codec_type,codec_name,profile,sample_rate,channels,"
            "channel_layout,sample_fmt,bits_per_sample,bits_per_raw_sample,"
            "bit_rate,r_frame_rate"
        ),
        "-of",
        "json",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return MediaInfo(
            size=_format_size(size_bytes),
            status=f"ffprobe error ({res.returncode})",
        )

    data = json.loads(res.stdout or "{}")
    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    target_type = "video" if kind == "video" else "audio"
    stream = next((s for s in streams if s.get("codec_type") == target_type), {})
    if not stream and streams:
        stream = streams[0]

    codec = str(stream.get("codec_name") or "unknown")
    profile = str(stream.get("profile") or "")
    codec_display = f"{codec} ({profile})" if profile else codec
    container = str(fmt.get("format_name") or "unknown")

    duration = fmt.get("duration")
    dur_str = f"{float(duration):.2f}s" if duration is not None else "N/A"
    if kind == "video":
        fps = str(stream.get("r_frame_rate") or "unknown")
        fps_dur = f"{fps} / {dur_str}"
        ch_layout = "N/A"
        br = _parse_int(stream.get("bit_rate") or fmt.get("bit_rate"))
        sr_br = f"{br // 1000} kbps" if br > 0 else "N/A"
        bit_depth = "N/A"
        channels = 0
        sr = 0
    else:
        fps_dur = f"N/A (audio) / {dur_str}"
        channels = _parse_int(stream.get("channels"))
        ch_layout = detect_channel_layout(stream.get("channel_layout"), channels)
        sr = _parse_int(stream.get("sample_rate"))
        br = _parse_int(stream.get("bit_rate") or fmt.get("bit_rate"))
        sr_part = f"{sr} Hz" if sr > 0 else "N/A"
        br_part = f"{br // 1000} kbps" if br > 0 else "N/A"
        sr_br = f"{sr_part} / {br_part}"
        raw_bits = _parse_int(
            stream.get("bits_per_raw_sample") or stream.get("bits_per_sample")
        )
        bit_depth = _format_bit_depth(codec, stream.get("sample_fmt"), raw_bits)

    warning = ""
    if is_atmos_or_joc(codec, profile):
        warning = "E-AC-3 JOC / Atmos detected: bed downmix only (object metadata lost)"

    return MediaInfo(
        container=container,
        codec=codec_display,
        profile=profile,
        channels_layout=ch_layout,
        sample_rate_bitrate=sr_br,
        bit_depth=bit_depth,
        fps_duration=fps_dur,
        size=_format_size(size_bytes),
        status="WARN (Atmos/JOC)" if warning else "OK",
        warning=warning,
        raw_codec=codec.lower(),
        channels=channels,
        sample_rate=sr,
    )


def build_conform_ffmpeg_cmd(
    input_path: Path,
    output_path: Path,
    codec_name: str,
    *,
    source_fps: str = "24",
    ffmpeg_bin: str = "ffmpeg",
    progress_pipe: str | None = None,
    no_stats: bool = False,
) -> list[str]:
    """Build ffmpeg command for 24->25 fps varispeed conform (soxr) to 48 kHz/24-bit BWF."""
    norm_codec = codec_name.strip().lower()
    src_rate = (
        50000
        if source_fps in {"24", "24.0", "24.000", "24/1"}
        else 50050
    )
    if norm_codec in COMPRESSED_CODECS:
        # Decode AC-3/E-AC-3/TrueHD/DTS to 48 kHz / 32-bit float before soxr conform.
        afilter = (
            f"aformat=sample_fmts=flt:sample_rates=48000,"
            f"asetrate={src_rate},"
            "aresample=48000:resampler=soxr:precision=28"
        )
    else:
        afilter = f"asetrate={src_rate},aresample=48000:resampler=soxr:precision=28"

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


def run_conform_ffmpeg(
    input_path: Path,
    output_path: Path,
    codec_name: str,
    *,
    source_fps: str = "24",
    ffmpeg_bin: str = "ffmpeg",
) -> tuple[bool, str]:
    """Create parent dir, run ffmpeg conform with progress pipe, verify non-zero output, return full stderr on error."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = build_conform_ffmpeg_cmd(
        input_path,
        output_path,
        codec_name,
        source_fps=source_fps,
        ffmpeg_bin=ffmpeg_bin,
        progress_pipe="pipe:1",
        no_stats=True,
    )
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return False, f"ffmpeg exited with code {res.returncode}\n{res.stderr}"
    if not output_path.exists() or output_path.stat().st_size == 0:
        return False, f"Output file missing or empty: {output_path}\n{res.stderr}"
    return True, f"Conform completed: {output_path} ({_format_size(output_path.stat().st_size)})"


def format_analysis_report(
    ref_fps: str,
    lufs: str,
    sample_rate: int,
    channels: int,
    bwf_metadata: dict[str, str],
) -> str:
    """Format analysis output for the GUI log box."""
    lines = [
        f"Reference Video FPS : {ref_fps}",
        f"Integrated Loudness : {lufs}",
        f"Audio Format        : {sample_rate} Hz / {channels} ch",
    ]
    if bwf_metadata:
        meta_str = ", ".join(f"{k}={v}" for k, v in sorted(bwf_metadata.items()))
        lines.append(f"BWF Metadata        : {meta_str}")
    else:
        lines.append("BWF Metadata        : (none)")
    return "\n".join(lines)


class ConformApp(tk.Tk):
    """Thin fixed-size dark GUI wrapper over conform_24_25."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Conform 24 -> 25 fps (48 kHz / 24-bit BWF)")
        self.configure(bg=BG)
        self.geometry("880x630")
        self.resizable(False, False)

        self.input_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.ref_video_var = tk.StringVar()
        self.mode_var = tk.StringVar(value="soxr")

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
        pad = {"padx": 10, "pady": 4}
        frame = tk.Frame(self, bg=BG)
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        self._add_path_row(frame, 0, "Input audio:", self.input_var, self._browse_input)
        self._add_path_row(frame, 1, "Output path:", self.output_var, self._browse_output)
        self._add_path_row(
            frame, 2, "25fps ref video*:", self.ref_video_var, self._browse_ref
        )

        opts = tk.Frame(frame, bg=BG)
        opts.grid(row=3, column=0, columnspan=3, sticky="w", **pad)
        tk.Label(opts, text="Mode:", bg=BG, fg=FG, font=FONT).pack(side=tk.LEFT)
        mode_box = ttk.Combobox(
            opts,
            textvariable=self.mode_var,
            values=("soxr", "rubberband"),
            state="readonly",
            width=14,
        )
        mode_box.pack(side=tk.LEFT, padx=(6, 0))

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
            text="Run Conform",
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

        tk.Label(frame, text="Media Probe (Input | Ref video | Output):", bg=BG, fg=MUTED, font=FONT).grid(
            row=5, column=0, columnspan=3, sticky="w", padx=10, pady=(4, 0)
        )
        self.probe_table = ttk.Treeview(
            frame,
            columns=("field", "input", "ref", "output"),
            show="headings",
            height=9,
            style="Dark.Treeview",
        )
        self.probe_table.heading("field", text="Field")
        self.probe_table.heading("input", text="Input")
        self.probe_table.heading("ref", text="Ref video")
        self.probe_table.heading("output", text="Output")
        self.probe_table.column("field", width=100, minwidth=80, anchor="w", stretch=False)
        self.probe_table.column("input", width=250, minwidth=200, anchor="w", stretch=True)
        self.probe_table.column("ref", width=250, minwidth=200, anchor="w", stretch=True)
        self.probe_table.column("output", width=250, minwidth=200, anchor="w", stretch=True)
        self.probe_table.grid(row=6, column=0, columnspan=3, sticky="ew", padx=10, pady=4)
        self._update_table(MediaInfo(), MediaInfo(), MediaInfo())

        tk.Label(frame, text="Log:", bg=BG, fg=MUTED, font=FONT).grid(
            row=7, column=0, sticky="w", padx=10, pady=(4, 0)
        )
        self.log_box = scrolledtext.ScrolledText(
            frame,
            height=10,
            bg=SURFACE,
            fg=FG,
            insertbackground=FG,
            relief=tk.FLAT,
            font=MONO,
            state=tk.DISABLED,
        )
        self.log_box.grid(row=8, column=0, columnspan=3, sticky="nsew", padx=10, pady=4)
        frame.columnconfigure(1, weight=1)

    def _update_table(self, inp: MediaInfo, ref: MediaInfo, out: MediaInfo) -> None:
        # Detect plan
        ref_duration = None
        if ref.fps_duration != "N/A":
            try:
                _, dur_str = ref.fps_duration.split(" / ")
                ref_duration = float(dur_str.replace("s", ""))
            except (ValueError, AttributeError):
                ref_duration = 0.0

        audio_duration = 0.0
        try:
             _, dur_str = inp.fps_duration.split(" / ")
             audio_duration = float(dur_str.replace("s", ""))
        except (ValueError, AttributeError):
            audio_duration = 0.0

        plan = detect_conform_plan(None, ref_duration, audio_duration)
        conform_target = f"{plan['mode']} (ratio {float(plan['ratio']):.6f}, src: {plan['source']})"

        rows = [
            ("Container", inp.container, ref.container, out.container),
            ("Codec", inp.codec, ref.codec, out.codec),
            ("Channels/Layout", inp.channels_layout, ref.channels_layout, out.channels_layout),
            (
                "Sample Rate/Bitrate",
                inp.sample_rate_bitrate,
                ref.sample_rate_bitrate,
                out.sample_rate_bitrate,
            ),
            ("BitDepth", inp.bit_depth, ref.bit_depth, out.bit_depth),
            ("FPS/Duration", inp.fps_duration, ref.fps_duration, out.fps_duration),
            ("Conform Target", conform_target, "25 fps master", conform_target),
            ("Size", inp.size, ref.size, out.size),
            ("Status", inp.status, ref.status, out.status),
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
            title="Select input audio",
            filetypes=[
                ("Audio/Media files", "*.wav *.bwf *.flac *.aiff *.ac3 *.eac3 *.dts *.thd *.mp4 *.mkv *.mxf"),
                ("All", "*.*"),
            ],
        )
        if path:
            self.input_var.set(path)

    def _browse_output(self) -> None:
        _selected_dir = filedialog.askdirectory(
            title="Select output folder for 25fps WAV",
        )
        path = (
            str(
                Path(_selected_dir)
                / f"{Path(self.input_var.get().strip()).stem or 'output'}_25fps.wav"
            )
            if _selected_dir
            else ""
        )
        if path:
            self.output_var.set(path)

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

    def _check_ready(self) -> bool:
        errors = validate_inputs(
            self.input_var.get(), self.output_var.get(), self.ref_video_var.get()
        )
        if errors:
            for err in errors:
                self._log(f"[ERROR] {err}")
            return False
        bins = check_binaries()
        missing = [k for k, v in bins.items() if v is None]
        if missing:
            self._log(f"[ERROR] Missing required binaries: {', '.join(missing)}")
            return False
        return True

    def _on_analyze(self) -> None:
        if not self._check_ready():
            return
        self._set_busy(True)
        threading.Thread(target=self._analyze_worker, daemon=True).start()

    def _analyze_worker(self) -> None:
        try:
            in_path = Path(self.input_var.get())
            ref_path = Path(self.ref_video_var.get())
            out_path = Path(self.output_var.get())
            self._log("[INFO] Running separate ffprobe analysis for Input, Ref video, and Output...")
            inp_info = probe_media_info(in_path, kind="audio")
            ref_info = probe_media_info(ref_path, kind="video")
            out_info = probe_media_info(out_path, kind="audio")
            self.after(0, lambda: self._update_table(inp_info, ref_info, out_info))
            if inp_info.warning:
                self._log(f"[WARN] {inp_info.warning}")
            if out_info.warning:
                self._log(f"[WARN] {out_info.warning}")
            self._log("[INFO] Analysis complete.")
        except Exception as exc:  # noqa: BLE001
            self._log(f"[ERROR] Analyze failed: {exc}")
        finally:
            self._set_busy(False)

    def _on_run(self) -> None:
        if not self._check_ready():
            return
        self._set_busy(True)
        threading.Thread(target=self._run_worker, daemon=True).start()

    def _run_worker(self) -> None:
        try:
            in_path = Path(self.input_var.get())
            ref_path = Path(self.ref_video_var.get())
            out_path = Path(self.output_var.get())
            mode = self.mode_var.get()

            inp_info = probe_media_info(in_path, kind="audio")
            ref_info = probe_media_info(ref_path, kind="video")
            if inp_info.warning:
                self._log(f"[WARN] {inp_info.warning}")

            # Parse ref_duration
            ref_duration = None
            if ref_info.fps_duration != "N/A":
                try:
                    _, dur_str = ref_info.fps_duration.split(" / ")
                    ref_duration = float(dur_str.replace("s", ""))
                except (ValueError, AttributeError):
                    ref_duration = 0.0

            audio_dur = 0.0
            if inp_info.fps_duration != "N/A":
                try:
                    _, _adur_str = inp_info.fps_duration.split(" / ")
                    audio_dur = float(_adur_str.replace("s", ""))
                except (ValueError, AttributeError):
                    audio_dur = 0.0
            detected_plan = detect_conform_plan(None, ref_duration, audio_dur)
            detected_src_fps = (
                "24"
                if abs(float(detected_plan["ratio"]) - (24.0 / 25.0)) < 0.0004
                else "23.976"
            )
            if mode == "soxr":
                self._log(
                    f"[INFO] Running soxr 24->25 fps conform (codec={inp_info.raw_codec}, "
                    f"layout={inp_info.channels_layout}) -> 48 kHz / 24-bit BWF..."
                )
                ok, detail = run_conform_ffmpeg(in_path, out_path, inp_info.raw_codec)
                if not ok:
                    self._log(f"[ERROR] {detail}")
                    return
                self._log(f"[OK] {detail}")
                out_info = probe_media_info(out_path, kind="audio")
                self.after(0, lambda: self._update_table(inp_info, ref_info, out_info))
            else:
                self._log("[INFO] Building rubberband conform plan...")
                plan = build_conform_plan(
                    in_path,
                    out_path,
                    source_fps=detected_src_fps,
                    ref_duration=ref_duration,
                    mode=mode,
                )
                self._log(f"[PLAN] DSP cmd: {' '.join(plan.dsp_cmd)}")
                if plan.bwf_cmd:
                    self._log(f"[PLAN] BWF cmd: {' '.join(plan.bwf_cmd)}")
        except Exception as exc:  # noqa: BLE001
            self._log(f"[ERROR] Conform failed: {exc}")
        finally:
            self._set_busy(False)


def main() -> None:
    app = ConformApp()
    app.mainloop()


if __name__ == "__main__":
    main()
