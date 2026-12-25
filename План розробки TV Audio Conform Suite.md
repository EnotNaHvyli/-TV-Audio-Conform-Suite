---
title: TV Audio Conform Suite — План розробки
tags: [project/tv-audio-conform-suite, plan, obsidian, windows, broadcast-audio]
status: phase-0-prep
related: ["[[TV_Audio_Conform_Suite_Obsidian_MOC]]"]
---

# План розробки: TV Audio Conform Suite

## Фаза 0. Підготовка та завантаження всіх елементів (обов'язковий старт)
* **Бінарники та аудіо-інструменти (окремі копії для тестів і майбутніх збірок)**
  * `ffmpeg.exe` і `ffprobe.exe` (збірка з `libsoxr`, підтримка `asetrate`, `pan`, `-rf64 auto`)
  * `rubberband-r3.exe` (або `rubberband.exe`) для `Pitch-lock` (`-t`, без авто-`-F`)
  * `bwfmetaedit.exe` для перевірки/запису `bext` і 64-бітного `TimeReference`
* **Середовище та dev-інструменти**
  * Python 3 (`tkinter`, `subprocess`, `pathlib`, `hashlib`, `json`) + `pytest` і `ruff`
  * Перевірені локальні лаунчери/змінні (`127.0.0.1:11434` / `20128` / `8082` — поза релізним кодом і без витоку секретів у логи)
* **Правила, конфіги та скіли агентів**
  * Глобальні: `%USERPROFILE%\.claude\CLAUDE.md`, `settings.json` із `permissions.deny` та хуками (`exit 2`, `stop_hook_active`), `%USERPROFILE%\.config\opencode\skills\spec\SKILL.md`, `%USERPROFILE%\.gemini\config\rules\spec.md`
  * Проєктні в `E:\DEV\TV Audio Conform Suite`: `AGENTS.md` (до ~200 рядків), однорядковий `CLAUDE.md` з `@AGENTS.md`, локальні правила безпеки, скіли (`spec`, `verify-and-build`), `.gitignore`
* **Каркас каталогів і гігієна**
  * Незалежні дерева `conform_24_25/` і `downmix_51_20/` + службові зони `work/`, `checkpoints/`, `logs/`, `build/`, `archive/` (без пробілів у шляхах, без розгортання `ReparsePoint`/junctions і без залежності від `kilo_up`)
* **Вхідні smoke-перевірки до кодингу**
  * Фіксація версій і SHA-256 усіх `.exe`
  * Smoke-тест `rubberband-r3` на багатоканальному `RF64/pcm_f32le`
  * Перевірка вільного місця по 3 зонах (вхід / `work` / експорт)
* **Критерій виходу (Exit Criteria)**: звіт версій/хешів `.exe`, успішний smoke-тест, чисті правила агентів і зафіксовані `Non-Negotiable Gates` (zero-resume, без авто-`-F`, без авто-лімітера, `LFE` вимкнено в `Lo/Ro` за замовчуванням)[cite: 3, 7, 12]

## Фаза 1. Базові модулі інфраструктури (по 1 файлу за ітерацію, копії в кожній утиліті)
* `probe_ref.py` — інспекція master-відео 25 fps (`r_frame_rate`, `avg_frame_rate`, `time_base`, `PTS`, `VFR`, timecode; handles — лише попередження)
* `disk_guard.py` — перевірка вільного місця окремо під вхід, `work` і експорт
* `job_runner.py` — запуск за абсолютними шляхами, контрольований `env`, неблокуючі пайпи, Windows `Job Object` (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`), м'який fallback для діагностики прав/RDS
* `integrity.py` — `SHA-256`, явна перевірка скінченності значень (без `x == x`), статуси `PASS / FAIL / UNKNOWN / WARN`
* `finalize.py` — 7-крокова фіналізація (`.part` -> закриття -> `fsync` -> повторне читання -> `SHA-256` -> `ffprobe`/метадані -> атомарне перейменування) з жорстким zero-resume
* **Критерій виходу (Exit Criteria)**: проходження `ruff` і `pytest` на ізольованих модулях обох утиліт[cite: 3, 7]

## Фаза 2. Ядро `conform_24_25` (23.976 / 24.000 -> 25 fps)
* `probe_audio.py`, `conform_dsp.py` (`Varispeed` `50050`/`50000` -> `48000` `soxr` `precision=28`; `Pitch-lock` `rubberband-r3 -t` по всьому файлу без авто-`-F`), `bwf_meta.py`, `app_gui.py`
* **Критерій виходу (Exit Criteria)**: точна тривалість під 25 fps, відсутність `-F` у викликах `rubberband-r3`, коректний `TimeReference`

## Фаза 3. Ядро `downmix_51_20` (5.1 -> Stereo 2.0 Lo/Ro)
* `probe_layout.py`, `downmix_dsp.py` (явний `pan` у `pcm_f32le`, `LFE` вимкнено за замовчуванням, контроль фази `L/R`), `level_qc.py` (`LUFS`, `LRA`, `Sample Peak`, `True Peak`, `Preserve` і `Safe Export` без авто-лімітера), `app_gui.py`
* **Критерій виходу (Exit Criteria)**: підтверджена відсутність `LFE` у `Lo/Ro` за замовчуванням і коректна поведінка обох політик рівня

## Фаза 4. Детермінована верифікація та автономне пакування
* Негативні/інваріантні тести (`pytest` + `ruff`), прогони на великих файлах (>4 GiB), контроль відсутності процесів-зомбі
* Два окремі standalone-пакети з власними бінарниками, нульовими посиланнями на dev-шляхи/junctions і `APPROVE` після `git diff --stat`[cite: 3, 7]