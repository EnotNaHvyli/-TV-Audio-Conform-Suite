"""Unit tests for ui_conform helper functions (no GUI window opened)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from conform_24_25.src.ui_conform import (
    ConformApp,
    MediaInfo,
    build_conform_ffmpeg_cmd,
    check_binaries,
    detect_channel_layout,
    format_analysis_report,
    is_atmos_or_joc,
    run_conform_ffmpeg,
    validate_inputs,
    validate_output_path,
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
    with patch("conform_24_25.src.ui_conform.find_binary", return_value=None):
        result = check_binaries()
    assert result == {"ffmpeg": None, "ffprobe": None}


def test_detect_channel_layout_uses_layout_then_channels_fallback() -> None:
    assert detect_channel_layout("5.1(side)", 6) == "5.1"
    assert detect_channel_layout("7.1", 8) == "7.1"
    assert detect_channel_layout("stereo", 2) == "2.0"
    assert detect_channel_layout("mono", 1) == "1.0"
    assert detect_channel_layout("", 6) == "5.1"
    assert detect_channel_layout(None, 8) == "7.1"


def test_is_atmos_or_joc_detection() -> None:
    assert is_atmos_or_joc("eac3", "Dolby Digital Plus + Dolby Atmos") is True
    assert is_atmos_or_joc("eac3", "JOC") is True
    assert is_atmos_or_joc("pcm_s24le", "") is False


def test_build_conform_ffmpeg_cmd_decodes_compressed_to_float_first() -> None:
    cmd = build_conform_ffmpeg_cmd(Path("in.ac3"), Path("out.wav"), "eac3")
    joined = " ".join(cmd)
    assert "aformat=sample_fmts=flt:sample_rates=48000" in joined
    assert "resampler=soxr:precision=28" in joined
    assert "pcm_s24le" in joined
    assert "-map" in cmd and cmd[cmd.index("-map") + 1] == "0:a:0"
    assert "-f" in cmd and cmd[cmd.index("-f") + 1] == "wav"
    assert "-rf64" in cmd and cmd[cmd.index("-rf64") + 1] == "auto"
    assert "-write_bext 1" in joined
    assert "-ac" not in cmd


def test_build_conform_ffmpeg_cmd_progress_pipe_before_input_no_stray_1() -> None:
    out = Path("out.wav")
    cmd = build_conform_ffmpeg_cmd(
        Path("in.ac3"),
        out,
        "ac3",
        progress_pipe="pipe:1",
        no_stats=True,
    )
    i_idx = cmd.index("-i")
    assert cmd.index("-nostats") < i_idx
    prog_idx = cmd.index("-progress")
    assert prog_idx < i_idx
    assert cmd[prog_idx + 1] == "pipe:1"
    assert cmd[-1] == str(out.resolve())
    assert "asetrate=50000" in " ".join(cmd)
    assert cmd[cmd.index("-c:a") + 1] == "pcm_s24le"
    assert cmd[cmd.index("-ar") + 1] == "48000"
    assert cmd.count("1") == 1 and cmd[cmd.index("-write_bext") + 1] == "1"


def test_build_conform_ffmpeg_cmd_special_paths_cyrillic_brackets_spaces() -> None:
    inp = Path(
        "MonCrime_1080p_20Mbit_24fps_UA51_FR51_sub_Uk_track2_[ukr]_DELAY 0ms кирилиця.ac3"
    )
    out = Path("out_[ukr]_кирилиця 25fps.wav")
    cmd = build_conform_ffmpeg_cmd(inp, out, "ac3", source_fps="23.976")
    assert "50050" in " ".join(cmd)
    assert cmd[cmd.index("-i") + 1].endswith(inp.name)
    assert cmd[-1].endswith(out.name)


def test_build_conform_ffmpeg_cmd_rejects_unknown_source_fps() -> None:
    with pytest.raises(ValueError, match="Unsupported source_fps"):
        build_conform_ffmpeg_cmd(Path("in.ac3"), Path("out.wav"), "ac3", source_fps="29.97")


def test_validate_output_path_enforces_wav_and_no_overwrite() -> None:
    inp = Path("input.wav").resolve()
    ref = Path("ref.wav").resolve()
    assert any(".wav" in e for e in validate_output_path(Path("out.mp3"), inp, ref))
    assert any("identical" in e for e in validate_output_path(inp, inp, ref))
    assert any("identical" in e for e in validate_output_path(ref, inp, ref))
    assert validate_output_path(Path("out_25fps.wav"), inp, ref) == []


def test_run_conform_ffmpeg_deletes_empty_output_on_failure(tmp_path: Path) -> None:
    inp = tmp_path / "in.ac3"
    inp.write_bytes(b"fake")
    out = tmp_path / "out.wav"
    out.write_bytes(b"")

    mock_res = MagicMock(returncode=1, stderr="Unable to choose an output format for '1'")
    with patch("subprocess.run", return_value=mock_res) as mock_run:
        ok, msg = run_conform_ffmpeg(inp, out, "ac3", source_fps="24")

    assert ok is False
    assert not out.exists()
    assert "CMD:" in msg
    assert "Unable to choose an output format" in msg
    _, kwargs = mock_run.call_args
    assert kwargs["shell"] is False
    assert kwargs["encoding"] == "utf-8"
    assert kwargs["errors"] == "replace"


def test_run_conform_ffmpeg_deletes_invalid_wav_header_on_zero_exit(tmp_path: Path) -> None:
    inp = tmp_path / "in.ac3"
    inp.write_bytes(b"fake")
    out = tmp_path / "out.wav"
    out.write_bytes(b"not-a-valid-wav-header")

    mock_res = MagicMock(returncode=0, stderr="unexpected output")
    with patch("subprocess.run", return_value=mock_res):
        ok, msg = run_conform_ffmpeg(inp, out, "ac3", source_fps="24")

    assert ok is False
    assert not out.exists()
    assert "Invalid WAV header" in msg
    assert "CMD:" in msg


def test_run_conform_ffmpeg_deletes_zero_byte_output_on_zero_exit(tmp_path: Path) -> None:
    inp = tmp_path / "in.ac3"
    inp.write_bytes(b"fake")
    out = tmp_path / "out.wav"
    out.write_bytes(b"")

    mock_res = MagicMock(returncode=0, stderr="some ffmpeg warning")
    with patch("subprocess.run", return_value=mock_res):
        ok, msg = run_conform_ffmpeg(inp, out, "ac3", source_fps="24")

    assert ok is False
    assert not out.exists()
    assert "CMD:" in msg
    assert "some ffmpeg warning" in msg


def test_format_analysis_report_includes_fps_lufs_and_metadata() -> None:
    report = format_analysis_report(
        ref_fps="25/1",
        lufs="I: -23.0 LUFS",
        sample_rate=48000,
        channels=2,
        bwf_metadata={"originator": "TV_SUITE"},
    )
    assert "25/1" in report
    assert "-23.0 LUFS" in report
    assert "48000 Hz / 2 ch" in report
    assert "originator=TV_SUITE" in report


def test_conform_analyze_does_not_open_done_popup_and_run_does(tmp_path: Path) -> None:
    assert callable(getattr(ConformApp, "_notify_done_with_report", None))

    media_dir = tmp_path / "медіа тест [ukr]"
    media_dir.mkdir()
    in_file = media_dir / "фільм 5.1 [ukr].wav"
    ref_file = media_dir / "реф 25fps.mp4"
    out_file = media_dir / "вивід conform [ukr].wav"
    in_path = str(in_file)
    ref_path = str(ref_file)
    out_path = str(out_file)

    class _FakeVar:
        def __init__(self, value: str) -> None:
            self._value = value

        def get(self) -> str:
            return self._value

    logs: list[str] = []
    scheduled: list[object] = []

    fake = object.__new__(ConformApp)
    fake.input_var = _FakeVar(in_path)
    fake.ref_video_var = _FakeVar(ref_path)
    fake.output_var = _FakeVar(out_path)
    fake.mode_var = _FakeVar("soxr")
    fake._log = logs.append
    fake._set_busy = lambda _busy: None
    fake._update_table = lambda _inp, _ref, _out: None
    fake.after = lambda _delay, cb: scheduled.append(cb)

    inp_info = MediaInfo(
        status="OK",
        raw_codec="pcm_s24le",
        channels_layout="6 ch (5.1(side))",
        fps_duration="N/A / 100.000s",
    )
    ref_info = MediaInfo(
        status="OK",
        raw_codec="h264",
        fps_duration="25.000 / 96.000s",
    )
    out_info = MediaInfo(
        status="OK",
        raw_codec="pcm_s24le",
        channels_layout="6 ch (5.1(side))",
        fps_duration="N/A / 96.000s",
    )

    test_bins = {"ffmpeg": "ffmpeg", "ffprobe": "ffprobe"}
    with (
        patch(
            "conform_24_25.src.ui_conform.probe_media_info",
            side_effect=[inp_info, ref_info, out_info],
        ),
        patch("conform_24_25.src.ui_conform._show_conform_done_popup") as popup_mock,
    ):
        ConformApp._analyze_worker(fake, test_bins)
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
            "conform_24_25.src.ui_conform.probe_media_info",
            side_effect=[inp_info, ref_info, out_info],
        ),
        patch(
            "conform_24_25.src.ui_conform.detect_conform_plan",
            return_value={"mode": "soxr", "source": "measured", "ratio": 24.0 / 25.0},
        ),
        patch("conform_24_25.src.ui_conform.run_conform_ffmpeg", return_value=(True, "ok")),
        patch(
            "conform_24_25.src.ui_conform.check_binaries",
            return_value=test_bins,
        ),
        patch("conform_24_25.src.ui_conform._show_conform_done_popup") as popup_mock,
    ):
        ConformApp._run_worker(fake, test_bins)
        assert any(line.startswith("[OK]") for line in logs), logs
        assert len(scheduled) == 2
        scheduled[0]()
        scheduled[1]()
        popup_mock.assert_called_once()
        args = popup_mock.call_args.args
        assert args[0] is fake
        assert args[2:] == (in_path, ref_path, out_path)


def test_find_binary_frozen_prefers_exe_dir_then_bin_no_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from conform_24_25.src.ui_conform import (
        find_binary,
        format_missing_binaries_message,
    )

    exe_dir = tmp_path / "Портативна папка [ukr]"
    bin_dir = exe_dir / "bin"
    bin_dir.mkdir(parents=True)
    fake_exe = exe_dir / "conform_ui.exe"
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
