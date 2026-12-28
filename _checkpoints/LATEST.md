# Checkpoint 2026-12-28_13-33-25 — TV Audio Conform Suite

## GIT
- Branch: main
- Last commit: c044044 Merge agent/ui-downmix: folder output & 2-column Analyze

```text
## main...origin/main [ahead 4]
 M .claude/agents/cpp-plugin-dev.md
 M .claude/agents/python-aaf-offline.md
 M .claude/agents/win-build-verify.md
 M claude-dashboard.html
 M conform_24_25/src/probe_ref.py
 M conform_24_25/src/ui_conform.py
 M conform_24_25/tests/test_conform_fps_detect.py
 M conform_ui.spec
 M dist/conform_ui.exe
 M dist/downmix_ui.exe
 M downmix_51_20/src/ui_downmix.py
 M downmix_ui.spec
?? TASK_STATE.md
?? TV-Audio-Conform-Suite-win64.zip
?? _checkpoints/
?? null
?? release_pkg/
?? temp_pyi_work/
```

## ACTIVE TASK
1. Знайти й виправити причину укорочення/розсинхрону `*25fps*.wav` у `E:\PROJECT_TV\2026\HELL\movi\Мій злочин\done` відносно `MonCrime` (`01:38:30:23` = `5910.92 с` при `25 fps`, вхідний AC-3 `6157.22 с`, `6157.22 * 0.96 = 5910.93 с`; перевірити реальний `asetrate` `50000` vs `50050`, `aresample=48000` і чи не обривається декодування).
2. Перевірити реальну роботу вікна прогресу (`0.0% -> 100.0%` через `-nostats -progress pipe:1`, включно з `Popen`/`job_runner.py`) і фінального вікна `DONE` з кнопкою `OK` та повним звітом в обох програмах (`conform_24_25/src/ui_conform.py`, `downmix_51_20/src/ui_downmix.py`).
3. Зберегти вибір теки (`askdirectory`) з автопідстановкою `<input_stem>_25fps.wav` і `<input_stem>_Stereo.wav`.
4. Прогнати `py -m ruff check downmix_51_20 conform_24_25`, `py -m pytest --import-mode=importlib downmix_51_20 conform_24_25`, перезібрати `dist\conform_ui.exe` і `dist\downmix_ui.exe` (`--workpath temp_pyi_work\...`) та оновити `TV-Audio-Conform-Suite-win64.zip`.
