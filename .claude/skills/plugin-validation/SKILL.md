---
name: plugin-validation
description: "pluginval, тести аудіо-буферів, перевірка регресій без GUI"
---

## Чекліст
- [ ] pluginval CLI, --plugintest, без GUI
- [ ] аудіо-буферні тести: імпульсна відповідь, фазовий зсув, перевірка NaN/Inf
- [ ] регресія: max abs diff з еталоном < 1e-6
- [ ] тести без GUI: headless, CI-friendly
- [ ] плагін знайдений за правильним шляхом до .vst3/.clap

## Типові помилки
- pluginval не знаходить плагін → неправильний шлях
- тест на GPU замість CPU для DSP
- порівняння float без толерантності → помилкова регресія
- пропуск prepareToPlay у тесті
