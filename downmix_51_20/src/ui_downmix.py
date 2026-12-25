"""Standalone dark GUI for downmix_51_20 (5.1 -> 2.0)."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, scrolledtext

from downmix_51_20.src.downmix_dsp import downmix_51_to_20  # noqa: F401

BG = "#1e1e1e"
SURFACE = "#252526"
FG = "#e0e0e0"
MUTED = "#9e9e9e"
ACCENT = "#0e639c"
BORDER = "#3a3a3c"
FONT = ("Segoe UI", 9)
MONO = ("Consolas", 9)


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


def _probe_video_fps(ref_video: Path, ffprobe_bin: str = "ffprobe") -> str:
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
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return f"error ({res.stderr.strip() or res.returncode})"
    return res.stdout.strip() or "unknown"


def _probe_audio_meta(audio_path: Path, ffprobe_bin: str = "ffprobe") -> dict[str, str]:
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=sample_rate,channels,codec_name:format_tags",
        "-of",
        "json",
        str(audio_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return {}
    data = json.loads(res.stdout or "{}")
    stream = (data.get("streams") or [{}])[0]
    tags = (data.get("format") or {}).get("tags") or {}
    meta = {
        "sample_rate": str(stream.get("sample_rate", "unknown")),
        "channels": str(stream.get("channels", "unknown")),
        "codec": str(stream.get("codec_name", "unknown")),
    }
    for k, v in tags.items():
        meta[str(k)] = str(v)
    return meta


def _measure_lufs(audio_path: Path, ffmpeg_bin: str = "ffmpeg") -> str:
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
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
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


class DownmixApp(tk.Tk):
    """Thin fixed-size dark GUI wrapper over downmix_51_20."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Downmix 5.1 -> 2.0 (Lo/Ro)")
        self.configure(bg=BG)
        self.geometry("640x430")
        self.resizable(False, False)

        self.input_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.ref_video_var = tk.StringVar()
        self.lfe_var = tk.BooleanVar(value=False)

        self._build_ui()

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

        tk.Label(frame, text="Log:", bg=BG, fg=MUTED, font=FONT).grid(
            row=5, column=0, sticky="w", padx=10, pady=(6, 0)
        )
        self.log_box = scrolledtext.ScrolledText(
            frame,
            height=12,
            bg=SURFACE,
            fg=FG,
            insertbackground=FG,
            relief=tk.FLAT,
            font=MONO,
            state=tk.DISABLED,
        )
        self.log_box.grid(row=6, column=0, columnspan=3, sticky="nsew", padx=10, pady=4)
        frame.columnconfigure(1, weight=1)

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
            title="Select 5.1 input audio",
            filetypes=[("Audio files", "*.wav *.bwf *.flac *.aiff"), ("All", "*.*")],
        )
        if path:
            self.input_var.set(path)

    def _browse_output(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Select 2.0 output WAV path",
            defaultextension=".wav",
            filetypes=[("WAV files", "*.wav"), ("All", "*.*")],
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
            self._log("[INFO] Checking reference video FPS & audio metadata...")
            fps = _probe_video_fps(ref_path)
            meta = _probe_audio_meta(in_path)
            lufs = _measure_lufs(in_path)
            self._log(format_analysis_report(fps, lufs, meta))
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
            lfe_state = "ON" if self.lfe_var.get() else "OFF"
            self._log(
                f"[INFO] Downmix 5.1 -> 2.0 ready (Lo/Ro pan, LFE={lfe_state}, "
                "no auto-limiter)."
            )
            self._log(f"[PLAN] Input:  {self.input_var.get()}")
            self._log(f"[PLAN] Output: {self.output_var.get()}")
            self._log(f"[PLAN] Ref:    {self.ref_video_var.get()}")
        except Exception as exc:  # noqa: BLE001
            self._log(f"[ERROR] Downmix failed: {exc}")
        finally:
            self._set_busy(False)


def main() -> None:
    app = DownmixApp()
    app.mainloop()


if __name__ == "__main__":
    main()
