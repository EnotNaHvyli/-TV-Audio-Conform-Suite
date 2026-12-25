---
description: Rules for standalone dark GUI apps and PyInstaller packaging
---
- Keep UI thin: call existing conform_24_25 and downmix_51_20 modules without duplicating DSP logic.
- Dark UI only; fixed compact window; non-blocking worker thread + log box.
- Require 25 fps reference video, input audio, and output path before Run.
- Analyze button must report FPS, LUFS, and metadata; check ffmpeg/ffprobe availability explicitly.
- Do not touch .obsidian/*, claude-dashboard.html, update-dashboard.ps1, or .agent/.
