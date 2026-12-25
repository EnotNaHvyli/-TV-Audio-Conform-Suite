---
trigger: glob
globs: "*.py, *.ps1"
description: "Fail-closed audio & Windows process guardrails"
---
- Explicit paths & exit codes; non-blocking pipes; `Job Object` (`KILL_ON_JOB_CLOSE`).
- Check NaN/Inf via `math.isfinite` / `np.isfinite` (never `x == x`).
- `WHEA` / CPU-rate limits on restricted/RDS sessions -> `WARN`/`UNKNOWN`, never `FAIL`.