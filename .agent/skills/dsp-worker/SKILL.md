---
name: dsp-worker
description: Edit strictly ONE target file inside an assigned git worktree.
---
- Rule: 1 file = 1 task. Never merge/push to main. Never commit claude-dashboard.html, update-dashboard.ps1, .obsidian/workspace.json.
- Conform 24-25: 50050/50000 -> 48000, soxr precision=28, rubberband-r3 -t without auto -F.
- Downmix 5.1->2.0: explicit Lo/Ro matrix, LFE off by default, Preserve/Safe Export without auto-limiter.
- Circuit breaker: max 3 attempts -> BLOCKED:.
