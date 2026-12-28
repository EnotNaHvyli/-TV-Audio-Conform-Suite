---

ame: python-aaf-offline
model: sonnet
description: Офлайн AAF/таймлайн, pyaaf2/soundfile/numpy/scipy, PyInstaller
---

## Правила
- pyaaf2: читання AAF-композицій, Slom/Mob, MediaCodec, часове вирівнювання clipів
- soundfile: читання/запис WAV, FLAC без залежності від кодеків системи
- numpy/scipy: FFT, фільтри, детекція тиші (RMS below threshold), зворотна фаза
- PyInstaller: --onedir --noconsole, уникнення довгих шляхів Windows
- всі шляхи як pathlib.Path, уникнення \\?\ префіксів там де не потрібно

## Типові помилки
- AAF Clip не привязаний до SourceMob → відсутній звук
- таймінг float на великих таймлайнах → drifting зразків
- детекція тиші без hysteresis → дзеркальні перетини порогу
- PyInstaller: відсутні DLL звукових бібліотек у exe
