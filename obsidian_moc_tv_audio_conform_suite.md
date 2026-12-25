---
title: TV Audio Conform Suite — Master Card (Obsidian)
date: 2026-12-25
status: ready-for-codegen
workspace: "E:\\DEV\\TV Audio Conform Suite"
tags:
  - audio/broadcast
  - dev/standalone
  - dev/windows
  - agents/guardrails
aliases:
  - TV Audio Conform Suite
  - conform_24_25
  - downmix_51_20
---

# TV Audio Conform Suite — Master Card

> **Призначення:** дві повністю незалежні, автономні (**standalone**) Windows-утиліти для телевізійної підготовки кінозвуку без відкриття DAW.
> **Робочий каталог:** `E:\DEV\TV Audio Conform Suite` (`E:\DEV\_Library\` — лише read-only довідник; жодних runtime-залежностей у фінальних збірках).

---

## 1. Склад продукту (2 незалежні релізи)

| Утиліта | Головна дія | Вхідні дані | Ключовий стек |
| :--- | :--- | :--- | :--- |
| **`conform_24_25`** | Конформ `23.976 / 24.000 → 25.000 fps` | Аудіо (2.0 або 5.1) + відео `25 fps` (master ref) | FFmpeg (`asetrate`, `aresample` + `libsoxr`), Rubber Band R3 (`-t` без авто-`-F`), BWF MetaEdit |
| **`downmix_51_20`** | Даунмікс `5.1 / 5.1(side) → Stereo 2.0 Lo/Ro` | 6-канальний файл або 6 моно-стемів + відео `25 fps` | FFmpeg (`pan` у `pcm_f32le`), `ITU-R BS.1770-5` / `EBU R128`, BWF MetaEdit |

### Уніфікований сценарій оператора (3 кроки)
1. **Імпорт та «Аналіз»:** завантаження аудіо + обов'язкового еталонного відео `25 fps`, перевірка `ffprobe` і місця на диску по 3 зонах (без зміни файлів).
2. **Автономний запуск без DAW:** DSP-обробка у фоні під контролем Windows `Job Object` і `Integrity Guard`.
3. **Фіналізація та звіт:** готовий `WAV/RF64` (`48 kHz`, `pcm_s24le`) + модальне вікно «Готово» (`LUFS`, `LRA`, `True Peak`, хронометраж, `BWF TimeReference`).

---

## 2. Математичні та технічні інваріанти

### Обов'язковий master reference (відео `25 fps`)
* Відео **ніколи не перекодовується** і не змінюється.
* Перевірки `ffprobe`: `r_frame_rate`, `avg_frame_rate`, `time_base`, кількість кадрів/`PTS`, тривалість, `VFR`, `timecode`.
* **Handles** не обрізаються автоматично (лише валідація й `WARN`).

### Формати та орієнтири обсягів (2 години, `48000 Hz`)
* **Проміжний буфер:** `RF64`, `pcm_f32le` (`5.1` ≈ `7.72 GiB`, `2.0` ≈ `2.57 GiB`).
* **Фінальний експорт:** `WAV/RF64 (-rf64 auto)`, `pcm_s24le` (`5.1` ≈ `5.79 GiB`, `2.0` ≈ `1.93 GiB`).

### `conform_24_25` (не плутати з 0.1% NTSC pull-up `23.976 ↔ 24`)
| Перехід | `speed` | `time_ratio` | `asetrate` (48 kHz) |
| :--- | :---: | :---: | :---: |
| `23.976 (24000/1001) → 25.000` | `1.04270833` | `0.95904096` | `50050 Hz` |
| `24.000 → 25.000` | `1.04166667` | `0.96000000` | `50000 Hz` |

* **Varispeed:** `asetrate=<50050|50000>,aresample=48000:resampler=soxr:precision=28` у `pcm_f32le`.
* **Pitch-lock:** `rubberband-r3 -t <time_ratio>` — **без** автоматичного прапорця `-F`, обробка повного файлу (не чанками). Потрібен smoke-тест на 6-канальному `RF64/pcm_f32le`.

### `downmix_51_20` (явні матриці `Lo/Ro`, без `-ac 2`)
* **`5.1`:** `FL = FL + 0.707*FC + 0.707*BL`, `FR = FR + 0.707*FC + 0.707*BR`
* **`5.1(side)`:** `FL = FL + 0.707*FC + 0.707*SL`, `FR = FR + 0.707*FC + 0.707*SR`
* **`LFE`:** вимкнено за замовчуванням (`0`).
* **Максимальна синфазна сума:** `1 + 0.707 + 0.707 = 2.414` (`+7.65 dB`).
* **Політики рівня (без динамічного авто-лімітера):**
  * `Preserve` — без автозменшення; при перевищенні headroom статус `WARN`.
  * `Safe Export` — єдиний прозорий статичний gain під цільовий headroom.

### Broadcast-стандарти та BWF `TimeReference`
* **EBU R128 (Європа):** `-23.0 LUFS` (`±0.5 LU` файл), `≤ -1 dBTP`, `LRA` (EBU Tech 3342).
* **ATSC A/85 (США):** `-24 LKFS` (`±2 dB`), `< -2 dBTP`, dialogue-gated.
* **True Peak:** щонайменше 4× oversampling за `ITU-R BS.1770-5`.
* **BWF `TimeReference`** (64-бітна кількість семплів від півночі, не штучний перерахунок під `25 fps`):
  $$TR_{\text{out}} = \text{round}\left(TR_{\text{in}} \times \frac{SR_{\text{out}}}{SR_{\text{in}}}\right)$$

---

## 3. Integrity Guard та Windows Process Control

### 7-крокова атомарна фіналізація
1. Запис у тимчасовий файл `.part`.
2. Закриття дескрипторів зовнішніх процесів.
3. `os.fsync()` — скидання буферів на диск.
4. Повторне читання `.part`-файлу.
5. `SHA-256` контрольна сума.
6. `ffprobe` + перевірка семплів (`math.isfinite` / `np.isfinite`, заборона `x == x`), тривалості та синхронізації з `25 fps`.
7. Атомарне перейменування `.part` → фінальне ім'я.

### Статуси результату
* `PASS` — фіналізація дозволена.
* `FAIL` — критичний збій, фіналізація заблокована, перезапуск **лише з оригіналів**.
* `UNKNOWN` — недостатньо даних, фіналізація заборонена до підтвердження.
* `WARN` — неблокуюче попередження (`handles`, `Preserve` headroom, fallback діагностики `WHEA`/`CPU Rate Control`).

### Процеси Windows
* Тільки абсолютні шляхи до `.exe`, контрольований `env` (`SystemRoot`, `WINDIR`, `TEMP`, `TMP`), неблокуючі пайпи.
* Windows **Job Object** із `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`.
* Пріоритет `NORMAL` або `BELOW_NORMAL`. `WHEA` і `CPU Rate Control` — опційна діагностика (graceful fallback без блокування запуску).

---

## 4. Non-Negotiable Gates (fail-closed)

- [ ] **Zero-resume / zero-rollback:** `job_state.json` і логи — лише аудит/діагностика. Жодного дозапису чи склейки після збою.
- [ ] **Жодного авто-лімітера** в `downmix_51_20` та **жодного авто-`-F`** у `rubberband-r3`.
- [ ] **`LFE` вимкнено за замовчуванням** у `Lo/Ro`.
- [ ] **`TimeReference`** рахується за семплами, без штучної прив'язки до `25 fps`.
- [ ] **Перевірка вільного місця по 3 зонах:** вхід / `work` (`RF64 pcm_f32le`) / експорт.
- [ ] **Handles** і `VFR` не ріжуться мовчки.
- [ ] **Чистий standalone:** жодних шляхів користувача, junctions чи агентських фреймворків у готових релізах.

---

## 5. Підготовка до розробки: залежності та модулі

### Бінарники та dev-інструменти
* **У кожен реліз (автономно):** `ffmpeg.exe` (з `libsoxr`), `ffprobe.exe`, `rubberband-r3.exe`, `bwfmetaedit.exe`.
* **Тільки dev-контур:** Python 3 (`tkinter`, `subprocess`, `pathlib`, `hashlib`, `json`), `pytest`, `ruff`.
* **НЕ тягнути в утиліти:** `LangGraph`, `AutoGen`, `CrewAI`, `LlamaIndex` (зайві для standalone і конфліктують із zero-resume).

### Ізольовані модулі (по 1 файлу за ітерацію)
* `probe_ref.py` / `probe_layout.py` — інспекція відео `25 fps` та аудіо-розкладок.
* `integrity.py` — `SHA-256`, скінченність значень, статуси `PASS / FAIL / UNKNOWN / WARN`.
* `job_runner.py` — `Job Object`, контрольований `env`, неблокуючі пайпи.
* `finalize.py` — 7-крокова фіналізація через `.part`.
* `conform_dsp.py` — лише в `conform_24_25`.
* `downmix_dsp.py` + `level_qc.py` — лише в `downmix_51_20`.
* `app_gui.py` — мінімальний `tkinter`-інтерфейс.

---

## 6. Guardrails для AI-агентів (`PLAN → OK → VERIFY → APPROVE`)

* **Не сканувати:** `archive/`, `checkpoints/`, `logs/`, `build/`.
* **Не розгортати:** `ReparsePoint` / NTFS junctions.
* **`E:\DEV\_Library\`:** read-only під час кодингу.
* **Кодування:** UTF-8, без ручних склеювань `\r\n` у PowerShell/Python.
* **Гігієна `ruff`:** уникати `TRY004` (`TypeError` для невалідних типів) і `PLR0124` (`math.isnan` / `isfinite` замість `x == x`).

---

## 7. Посилання на першоджерела

* [FFmpeg Audio Filters (`asetrate`, `aresample`, `soxr`, `pan`)](https://ffmpeg.org/ffmpeg-filters.html)
* [Rubber Band Library R3](https://breakfastquay.com/rubberband/)
* [EBU Tech 3285 (BWF / `TimeReference`)](https://tech.ebu.ch/docs/tech/tech3285.pdf)
* [EBU R128 (Loudness & True Peak)](https://tech.ebu.ch/docs/r/r128.pdf)
* [BWF MetaEdit](https://mediaarea.net/BWFMetaEdit)
* [Microsoft Win32 — Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)