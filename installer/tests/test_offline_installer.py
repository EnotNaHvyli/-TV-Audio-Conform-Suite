from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
INSTALLER_DIR = REPO_ROOT / "installer"


def test_installer_files_exist() -> None:
    for name in ("install.ps1", "uninstall.ps1", "Install.cmd", "Uninstall.cmd", "build_offline_kit.ps1"):
        assert (INSTALLER_DIR / name).is_file(), f"Missing {name}"


def test_install_ps1_safety_invariants() -> None:
    content = (INSTALLER_DIR / "install.ps1").read_text(encoding="utf-8")
    assert "$InstallDir" in content
    assert "Programs\\TV Audio Conform Suite" in content
    assert "-NoShortcuts" in content or "NoShortcuts" in content
    assert "Get-FileHash -Algorithm SHA256 -LiteralPath" in content
    assert "SHA256SUMS.txt" in content
    # Must not modify PATH or Windows registry
    assert "SetEnvironmentVariable" not in content
    assert "New-ItemProperty" not in content
    assert "HKLM:" not in content
    assert "HKCU:" not in content


def test_uninstall_ps1_safety_invariants() -> None:
    content = (INSTALLER_DIR / "uninstall.ps1").read_text(encoding="utf-8")
    assert "Stop-Process" in content
    assert "StartsWith($NormalizedInstallDir" in content
    assert "Remove-Item -LiteralPath $InstallDir -Recurse -Force" in content


def test_cmd_wrappers_use_bypass() -> None:
    for cmd_name, ps1_name in (("Install.cmd", "install.ps1"), ("Uninstall.cmd", "uninstall.ps1")):
        content = (INSTALLER_DIR / cmd_name).read_text(encoding="utf-8")
        assert "-NoProfile -ExecutionPolicy Bypass" in content
        assert ps1_name in content


def test_gitignore_excludes_artifacts() -> None:
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in (
        "TV-Audio-Conform-Suite-Offline-win64.zip",
        "TV-Audio-Conform-Suite-Setup.exe",
        "dist/ffmpeg.exe",
        "dist/ffprobe.exe",
    ):
        assert pattern in gitignore, f"Missing {pattern} in .gitignore"
