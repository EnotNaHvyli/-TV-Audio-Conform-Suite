# TV Audio Conform Suite
Workspace: `E:\DEV\TV Audio Conform Suite` (standalone; NO `kilo_up` runtime deps).
Shared lib: `E:\DEV\_Library` (read-only; NEVER traverse junctions/ReparsePoint).

## Protocol
PLAN -> OK -> VERIFY -> APPROVE (max 3 retries -> `BLOCKED:` in `logs/`).
Skip: `archive/`, `checkpoints/`, `logs/`, `build/`.

## Non-Negotiable Gates
- Zero-resume / fail-closed (no `.part` append/stitch; restart from originals).
- Video 25 fps is read-only master reference; never trim handles silently.
- `conform_24_25`: `Varispeed` (`50050`/`50000` -> `48000` `soxr` p=28); `Pitch-lock` `rubberband-r3 -t` (NO auto `-F`).
- `downmix_51_20`: explicit `pan` `Lo/Ro` (`LFE` off by default); `Preserve`/`Safe Export` (NO dynamic limiter).
- Finalize: `.part` -> close -> `fsync` -> re-read -> `SHA-256` -> `ffprobe`/finite check -> atomic rename.