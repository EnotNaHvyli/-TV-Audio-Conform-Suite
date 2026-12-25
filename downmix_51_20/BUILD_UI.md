# Building Standalone Dark GUI (`downmix_51_20`)

## Prerequisites
- Python 3.11+ with `pyinstaller` installed
- `ffmpeg.exe` and `ffprobe.exe` available locally (place in `downmix_51_20/bin/` or pass their full path)

## PyInstaller `--onefile` Command (Windows)
Run from the repository root (or inside `worktrees/ui-downmix`):

```powershell
pyinstaller --onefile --noconsole --name "Downmix51_20" `
  --add-binary "downmix_51_20\bin\ffmpeg.exe;." `
  --add-binary "downmix_51_20\bin\ffprobe.exe;." `
  downmix_51_20\src\ui_downmix.py
```

If `ffmpeg.exe` / `ffprobe.exe` are on `PATH` instead of `downmix_51_20\bin\`, omit the `--add-binary` flags or point them to the resolved paths:

```powershell
pyinstaller --onefile --noconsole --name "Downmix51_20" `
  --add-binary "$(where.exe ffmpeg | Select-Object -First 1);." `
  --add-binary "$(where.exe ffprobe | Select-Object -First 1);." `
  downmix_51_20\src\ui_downmix.py
```

Output executable: `dist\Downmix51_20.exe`.
