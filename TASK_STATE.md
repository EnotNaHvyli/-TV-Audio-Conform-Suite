# TASK_STATE.md

## Мета
Реалізація оновлень UI для `downmix_ui.py` та `conform_ui.py`, а також динамічного визначення FPS та conform плану (fractions.Fraction).

## Критерії завершення
- Реалізовано вибір папки в `downmix_ui.py`.
- Реалізовано динамічне визначення conform плану (stream_fps -> duration_match -> exact_duration_ratio -> fallback_24).
- Оновлено `conform_ui.py` (динамічний Conform Target).
- Оновлено тести, пройдено `ruff` та `pytest`.
- Змерджено в `main` (--no-ff).
- Підготовлено релізний ZIP-архів.

## Поточний етап
PHASE 3 — Execution.

## Виконані етапи
- 10% — Аналіз нових вимог (FPS/Conform logic).
- 20% — Імплементація `parse_fps` та `detect_conform_plan` в `probe_ref.py`.
- 25% — Початок інтеграції в `conform_pipeline.py`.

## Змінені файли
- `conform_24_25/src/probe_ref.py`
- `conform_24_25/src/conform_pipeline.py`

## Відомі проблеми
- NONE.

## Останній checkpoint
- E:\DEV\TV Audio Conform Suite\_checkpoints\.checkpoint.md (2026-12-28 13:00:00)

## Наступна конкретна дія
1. Перевірка та злиття в основну гілку.
2. Оновлення релізного ZIP-архіву `TV-Audio-Conform-Suite-win64.zip`.
3. Отримання доступу до тестових файлів для перевірки (MonCrime/Мій злочин).
