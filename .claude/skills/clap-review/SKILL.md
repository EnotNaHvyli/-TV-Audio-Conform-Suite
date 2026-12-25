---
name: clap-review
description: "Рев'ю CLAP process(), подій параметрів, thread-safety і затримок"
---
## Чекліст CLAP
- [ ] clap_plugin.process виконується лише на audio thread без алокацій, mutex, I/O і винятків
- [ ] Події параметрів із in_events застосовуються sample-accurate за sample_offset усередині блоку
- [ ] Згладжування параметрів не скидається при зміні розміру буфера або повторному activate()
- [ ] clap_plugin_latency.get повертає точний lookahead/group delay у семплах (без розбіжності з PDC)
- [ ] Main-thread методи (init, destroy, params.flush поза обробкою) не ділять неатомарний стан із process()