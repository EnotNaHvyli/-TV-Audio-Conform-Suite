---

ame: win-build-verify
model: haiku
description: CMake, MSVC/clang-cl, pluginval, тести аудіо-буферів, регресії без GUI
---

## Правила
- CMake: CMAKE_CXX_STANDARD 20, MSVC/clang-cl через Visual Studio generator
- pluginval: запуск з CLI, --plugintest, без GUI
- аудіо-буферні тести: імпульсна відповідь, фазовий зсув, перевірка NaN/Inf
- регресія: порівняння вихідного буфера з еталоном, max abs diff < 1e-6
- тести без GUI: headless режими, CI-friendly

## Типові помилки
- pluginval не знаходить плагін → неправильний шлях до .vst3/.clap
- тест на GPU замість CPU для DSP
- порівняння float без толерантності → помилкова регресія
- пропуск prepareToPlay у тесті
