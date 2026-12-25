# Building Standalone Dark GUI (`conform_24_25`)

## Prerequisites
- Python 3.11+ with `pyinstaller` installed
- `ffmpeg.exe` and `ffprobe.exe` available locally (place in `conform_24_25/bin/` or pass their full path)

## PyInstaller `--onefile` Command (Windows)
Run from the repository root (or inside `worktrees/ui-conform`):

```powershell
pyinstaller --onefile --noconsole --name "Conform24_25" `
  --add-binary "conform_24_25\bin\ffmpeg.exe;." `
  --add-binary "conform_24_25\bin\ffprobe.exe;." `
  conform_24_25\src\ui_conform.py
```

If `ffmpeg.exe` / `ffprobe.exe` are on `PATH` instead of `conform_24_25\bin\`, omit the `--add-binary` flags or point them to the resolved paths:

```powershell
pyinstaller --onefile --noconsole --name "Conform24_25" `
  --add-binary "$(where.exe ffmpeg | Select-Object -First 1);." `
  --add-binary "$(where.exe ffprobe | Select-Object -First 1);." `
  conform_24_25\src\ui_conform.py
```

Output executable: `dist\Conform24_25.exe`.
