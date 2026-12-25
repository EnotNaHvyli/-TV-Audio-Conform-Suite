# Audio Plugin Development (Windows / JUCE / CMake)

## Build Environment
- OS: Windows (x64)
- Build system: CMake with out-of-source directory `build/`
- Default configuration: `Release` (use `Debug` only when attaching a debugger or running Melatonin Inspector)

## Build Commands
Configure once (or after changing `CMakeLists.txt`):
```bat
cmake -B build -G "Visual Studio 17 2022" -A x64
```

Build Standalone target for fast UI checks:
```bat
cmake --build build --config Release --target MyPlugin_Standalone --parallel
```

Build VST3 target:
```bat
cmake --build build --config Release --target MyPlugin_VST3 --parallel
```

## Validation (`pluginval`)
Always invoke `pluginval` via `cmd` on Windows so console output and exit codes behave reliably (`0` = pass):
```bat
cmd /c pluginval --strictness-level 5 "build\MyPlugin_artefacts\Release\VST3\MyPlugin.vst3"
```
Run `--strictness-level 10` before tagging a release or after changing parameter IDs, ranges, or state serialization.

## Editing & Safety Rules
- Replace `MyPlugin` in the commands above with the actual CMake target and artefact name from `CMakeLists.txt` on the first run.
- Modify one UI component or layout group per pass; do not rewrite unrelated coordinates or styles.
- Keep all DSP parameters bound through `AudioProcessorValueTreeState` attachments and never allocate memory, locks, or strings inside `processBlock` or `paint`.
- Verify UI layout and HiDPI scaling at `100%`, `125%`, and `150%` in the Standalone build after visual edits.
- After any change to parameters, editor lifecycle, or state saving, rebuild the VST3 target and run `pluginval` before finishing.
