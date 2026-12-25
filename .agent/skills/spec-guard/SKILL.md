---
name: spec-guard
description: Read-only audit of protected zones, ReparsePoint, binary SHA-256, and DSP invariants.
---
- Forbidden edits: archive/, checkpoints/, logs/, .env, _Library/, kilo_up.
- Forbidden FS: ReparsePoint / NTFS junctions.
- Verify invariants: zero-resume, no auto -F in rubberband-r3, no auto-limiter in downmix_51_20, LFE off by default.
- Output only: [OK / MISSING / BLOCKED] table + exact blockers.
