"""Unit tests for ui_downmix helper functions (no GUI window opened)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from downmix_51_20.src.ui_downmix import (
    DownmixApp,
    build_downmix_ffmpeg_cmd,
    build_pan_filter,
    check_binaries,
    detect_surround_layout,
    format_analysis_report,
    validate_inputs,
)


def test_validate_inputs_flags_missing_fields() -> None:
    errors = validate_inputs("", "", "")
    assert len(errors) == 3
    assert any("Input audio" in e for e in errors)
    assert any("Output path" in e for e in errors)
    assert any("25 fps reference video" in e for e in errors)


def test_validate_inputs_passes_when_all_present() -> None:
    assert validate_inputs("a.wav", "b.wav", "ref.mp4") == []


def test_check_binaries_reports_missing() -> None:
    with patch("downmix_51_20.src.ui_downmix.find_binary", return_value=None):
        result = check_binaries()
    assert result == {"ffmpeg": None, "ffprobe": None}


def test_detect_surround_layout_uses_layout_then_channels_fallback() -> None:
    assert detect_surround_layout("5.1(side)", 6) == "5.1"
    assert detect_surround_layout("7.1", 8) == "7.1"
    assert detect_surround_layout("", 6) == "5.1"
    assert detect_surround_layout(None, 8) == "7.1"


def test_build_pan_filter_separate_51_and_71_with_lfe_control() -> None:
    p51_off = build_pan_filter("5.1", include_lfe=False)
    p51_on = build_pan_filter("5.1", include_lfe=True)
    p71_off = build_pan_filter("7.1", include_lfe=False)
    assert "LFE" not in p51_off
    assert "LFE" in p51_on
    assert "BL" in p71_off and "BR" in p71_off


def test_build_downmix_ffmpeg_cmd_decodes_compressed_to_float_first() -> None:
    cmd = build_downmix_ffmpeg_cmd(
        Path("in.eac3"),
        Path("out.wav"),
        codec_name="eac3",
        layout="7.1",
        include_lfe=False,
    )
    joined = " ".join(cmd)
    assert "aformat=sample_fmts=flt:sample_rates=48000" in joined
    assert "pcm_s24le" in joined
    assert "-write_bext 1" in joined


def test_format_analysis_report_includes_fps_lufs_and_metadata() -> None:
    report = format_analysis_report(
        ref_fps="25/1",
        lufs="I: -23.0 LUFS",
        metadata={"sample_rate": "48000", "channels": "6"},
    )
    assert "25/1" in report
    assert "-23.0 LUFS" in report
    assert "channels=6" in report
    assert "sample_rate=48000" in report


def test_downmix_analyze_does_not_open_done_popup_and_run_does(tmp_path: Path) -> None:
    assert callable(getattr(DownmixApp, "_notify_done_with_report", None))

    media_dir = tmp_path / "медіа тест [ukr]"
    media_dir.mkdir()
    in_file = media_dir / "фільм 5.1 [ukr].wav"
    ref_file = media_dir / "реф 25fps.mp4"
    out_file = media_dir / "вивід 2.0 [ukr].wav"
    in_path = str(in_file)
    ref_path = str(ref_file)
    out_path = str(out_file)

    class _FakeVar:
        def __init__(self, value: str) -> None:
            self._value = value

        def get(self) -> str:
            return self._value

    class _FakeBoolVar:
        def get(self) -> bool:
            return False

    logs: list[str] = []
    scheduled: list[object] = []

    fake = object.__new__(DownmixApp)
    fake.input_var = _FakeVar(in_path)
    fake.ref_video_var = _FakeVar(ref_path)
    fake.output_var = _FakeVar(out_path)
    fake.lfe_var = _FakeBoolVar()
    fake._log = logs.append
    fake._set_busy = lambda _busy: None
    fake._update_table = lambda _inp, _ref: None
    fake.after = lambda _delay, cb: scheduled.append(cb)

    with (
        patch(
            "downmix_51_20.src.ui_downmix._probe_stream_summary",
            side_effect=[{"codec": "pcm_s24le"}, {"codec": "h264"}],
        ),
        patch("downmix_51_20.src.ui_downmix._measure_lufs", return_value="I: -23.0 LUFS"),
        patch("downmix_51_20.src.ui_downmix._show_downmix_done_popup") as popup_mock,
    ):
        DownmixApp._analyze_worker(fake, {"ffmpeg": "ffmpeg", "ffprobe": "ffprobe"})
        assert "[INFO] Analysis complete." in logs
        assert not any("ERROR" in line for line in logs), logs
        assert len(scheduled) == 1
        scheduled[0]()
        popup_mock.assert_not_called()

    logs.clear()
    scheduled.clear()
    out_file.write_bytes(b"RIFF" + b"\x00" * 64)

    with (
        patch(
            "downmix_51_20.src.ui_downmix._probe_audio_meta",
            return_value={"detected_layout": "5.1", "codec": "pcm_s24le"},
        ),
        patch("downmix_51_20.src.ui_downmix.run_downmix_ffmpeg", return_value=(True, "ok")),
        patch("downmix_51_20.src.ui_downmix._show_downmix_done_popup") as popup_mock,
    ):
        DownmixApp._run_worker(fake, {"ffmpeg": "ffmpeg", "ffprobe": "ffprobe"})
        assert any(line.startswith("[OK]") for line in logs), logs
        assert len(scheduled) == 1
        scheduled[0]()
        popup_mock.assert_called_once()
        args = popup_mock.call_args.args
        assert args[0] is fake
        assert args[2:] == (in_path, ref_path, out_path)


def test_find_binary_frozen_prefers_exe_dir_then_bin_no_path(
    tmp_path: Path, monkeypatch
) -> None:
    from downmix_51_20.src.ui_downmix import (
        find_binary,
        format_missing_binaries_message,
    )

    exe_dir = tmp_path / "Портативна папка [ukr]"
    bin_dir = exe_dir / "bin"
    bin_dir.mkdir(parents=True)
    fake_exe = exe_dir / "downmix_ui.exe"
    fake_exe.write_bytes(b"")
    ffmpeg_root = exe_dir / "ffmpeg.exe"
    ffmpeg_root.write_bytes(b"")
    ffprobe_bin = bin_dir / "ffprobe.exe"
    ffprobe_bin.write_bytes(b"")

    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys.executable", str(fake_exe))
    with patch("shutil.which", return_value=r"C:\Windows\System32\ffmpeg.exe") as mock_which:
        assert find_binary("ffmpeg") == str(ffmpeg_root)
        assert find_binary("ffprobe") == str(ffprobe_bin)
        mock_which.assert_not_called()

    ffmpeg_root.unlink()
    ffprobe_bin.unlink()
    with patch("shutil.which", return_value=r"C:\Windows\System32\ffmpeg.exe") as mock_which:
        assert find_binary("ffmpeg") is None
        assert find_binary("ffprobe") is None
        mock_which.assert_not_called()

    msg = format_missing_binaries_message(["ffmpeg", "ffprobe"])
    assert "ffmpeg.exe" in msg
    assert "ffprobe.exe" in msg
    assert str(exe_dir) in msg
