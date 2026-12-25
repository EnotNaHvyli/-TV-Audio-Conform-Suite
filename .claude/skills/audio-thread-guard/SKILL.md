---
name: audio-thread-guard
description: "Lock-free audio thread: без аллокацій, mutex, I/O, системних викликів у processBlock"
---

## Чекліст audio thread
- [ ] жодного malloc/new/delete у callback
- [ ] жодного std::mutex/lock_guard у callback
- [ ] жодного file I/O / printf у callback
- [ ] жодного системного виклику у callback
- [ ] shared mutable state тільки через атомари / lock-free FIFO

## Типові помилки
- mutex у processBlock → drop / glitch
- аллокація у callback → clicks
- файлове логування у audio thread → xrun
