# Phase 1 Checkpoint

- Дата: 2026-12-25
- Статус: інфраструктура 10/10 готова (conform_24_25/src і downmix_51_20/src)
- Тести:
  - conform_24_25/tests/test_gates.py: 10 passed
  - downmix_51_20/tests/test_gates.py: 10 passed
- Ruff:
  - ruff check: PASS
  - ruff format: PASS
- Phase 0: PARTIAL / DYNAMIC_SELECT
  - Бінарники верифіковані.
  - Реальні зони input/export ще не зафіксовані.
- Наступний крок: фіксація реальних зон або перехід до Фази 2 — доменні модулі, суворо 1 файл = 1 задача.
