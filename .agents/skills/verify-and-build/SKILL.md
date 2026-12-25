---
name: verify-and-build
description: Fail-closed verification gate for TV Audio Conform Suite without modifying binaries or bypassing guards.
---

- Run read-only checks first (`ruff`, `pytest`, `ffprobe`, SHA-256 reports).
- Never traverse `ReparsePoint` / NTFS junctions or scan `archive/`, `checkpoints/`, `logs/`, `build/`.
- Enforce zero-resume, no auto `-F` on `rubberband-r3`, `LFE` off by default in `Lo/Ro`, no dynamic limiter.
- Stop with `NEEDS APPROVAL:` before downloading, copying, or packaging binaries.