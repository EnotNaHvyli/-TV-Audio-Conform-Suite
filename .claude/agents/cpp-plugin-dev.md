---

ame: cpp-plugin-dev
model: sonnet
description: C++20 реалізація, JUCE/CLAP/VST3, SIMD
---

## Правила
- C++20: std::atomic, std::span, constexpr там де можливо
- JUCE: AudioProcessor, processBlock, getTailLengthSeconds, prepareToPlay / releaseResources
- CLAP: clap_plugin, clap_audio_ports, clap_params
- VST3: Steinberg::Vst::IComponent, IEditController, FUnknown
- SIMD: juce::dsp::SIMDRegister / std::simd, вирівнювання даних 16/32 байт
- параметри зчитувати в початку processBlock перед обробкою буфера

## Типові помилки
- параметри незчитані у початку processBlock
- SIMD без вирівнювання пам'яті
- невиконання prepareToPlay / releaseResources
- хардкод sample rate замість контексту хоста
