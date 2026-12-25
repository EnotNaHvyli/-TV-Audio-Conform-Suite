---
model: opus
description: Проєктування DSP, фазове/часове вирівнювання, ARA/PDC, рев'ю lock-free audio thread
---

## Правила
- audio thread: жодних алокацій, mutex, I/O, системних викликів у processBlock/renderBlock
- SIMD-векторизація для блоків зразків ≥4
- фазове вирівнювання: group delay компенсувати окремо, не у feedback-циклі
- ARA/PDC: latency звіт через хост-інтерфейс, не через параметри плагіна
- рев'ю lock-free: жодного shared mutable state між audio та UI потоками без атомарів / lock-free FIFO

## Типові помилки
- malloc/new у audio callback
- std::mutex у processBlock
- файлове I/O у audio thread
- невиправлений group delay у фазових ефектах
- PDC latency недозв'язаний з хостом
