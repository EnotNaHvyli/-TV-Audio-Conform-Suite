---
name: qc-gate
description: Run ruff check, pytest, git diff --stat, and stop at NEEDS APPROVAL.
---
- Run: ruff check, pytest, git status -s, git diff --stat.
- Do not merge or push.
- End with NEEDS APPROVAL: before any branch merge.
