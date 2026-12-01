<div align="center">
  <img src="icon.png" width="88" alt="icon">
  <h1>Embedded2VSCode Assistant</h1>
  <p>Turn Keil / ESP-IDF / PlatformIO projects into configs VSCode + clangd understands<br>
  <b>Edit and read code in VSCode — build and flash stays in Keil / idf.py / PIO</b></p>

  ![platform](https://img.shields.io/badge/platform-Windows-0078D6)
  ![python](https://img.shields.io/badge/python-3.9%2B-blue)
  ![license](https://img.shields.io/badge/license-MIT-green)

  [中文](README.md)
</div>

---

## What it does

Keil's editor has weak navigation and completion. VSCode is much nicer to edit in, but it cannot read `.uvprojx`, and it does not understand ESP-IDF project layouts.

This tool bridges the gap: it scans your project, generates the one manifest clangd actually reads — **`compile_commands.json`** (include paths and macros per source file) — then writes `.clangd` and `.vscode/settings.json`. Result:

- ✅ `F12` jumps to the real definition; completion is computed from your actual build flags
- ✅ Your Keil / idf.py / PIO build and flash workflow is untouched
- ✅ When the project changes in Keil, configs refresh **automatically**

It only writes editor configuration — it never installs toolchains or modifies your build environment.

## Supported projects

| Project | Detected by | Engine | Notes |
| --- | --- | --- | --- |
| Keil MDK · AC6 | `.uvprojx` / `.uvproj` | clangd | Full support; same front end as armclang |
| Keil MDK · AC5 | same | clangd | Supported; borrows armclang headers when AC6 is also installed |
| Keil C51 (8051) | `.uvprojx` | cpptools Tag Parser | clangd can't do 8051, so fuzzy parsing; `sfr`/`sbit`/`xdata`/`code`/`interrupt`/`_at_` neutralized by macros |
| ESP-IDF | `CMakeLists.txt` referencing `IDF_PATH` | clangd | Build once with `idf.py build` first; its `build/compile_commands.json` is copied to the project root |
| PlatformIO | `platformio.ini` | cpptools | clang-tidy and clangd disabled (clang-tidy false-positives `stddef.h` on xtensa) |
| Generic CMake | already-built projects | clangd | Only picks up existing `compile_commands.json`, never guesses |

Folders named `docs / examples / 开发资料 / 例程 …`, `build / objects / listings / dist` and hidden directories are skipped. Multiple projects in one folder are processed in one run. A folder containing both ARM and C51 is handled as ARM only — convert the C51 one separately (the two engines conflict).

## Quick start

**Option 1 — download the exe.** Grab `Embedded2VSCode-x.y.z-win64.zip` from [Releases](../../releases/latest), unzip, double-click. No Python needed. You can also drag a project folder onto the exe icon to prefill the path.

**Option 2 — run from source.**

```bash
git clone https://github.com/shifangZhao/keil-to-vscode.git
cd keil-to-vscode
pip install -r requirements.txt
python main.py
```

Python 3.9+. To package:

```bash
pip install pyinstaller
python build.py          # output in release/
```

## Usage

1. Pick the folder that holds your project(s) — one board's root is enough
2. The Keil install folder is read from the registry; if empty, pick the level containing the `ARM` folder
3. Click Start and wait for `[done]`
4. Open that folder in VSCode — the first index takes a minute, then navigation just works

VSCode extensions: **clangd** for Keil (ARM) and ESP-IDF; **C/C++ (cpptools)** for C51 and PlatformIO — do not install clangd for those two.

## How it stays in sync

- Every converted project root plus a **sha256 of each `.uvprojx`** is stored in `%APPDATA%\嵌入式转VSCode助手\config.json`
- On launch the hashes are compared; changed projects re-run, deleted ones are dropped from the list
- While resident it uses **`ReadDirectoryChangesW`**: one thread per watched directory blocks in the kernel call (zero CPU), fires the moment a `.uvprojx` lands, debounces 3 s, plus a 10-minute fallback sweep
- Closing the window only hides it to the tray — monitoring continues
- The Guard button toggles auto-start at logon (HKCU Run key, no admin rights), launching straight into the tray

## How it differs

| | This tool | EIDE (VSCode extension) | uvprojx→compile_commands scripts |
| --- | --- | --- | --- |
| Auto-follows project changes | ✅ event-driven | re-import required | ❌ re-run manually |
| Restarts the language server | ✅ | — | ❌ |
| C51 (8051) | ✅ Tag Parser + macro neutralization | partial | ❌ |
| Per-target flags (bootloader + app) | ✅ | — | usually not |
| Tray / auto-start | ✅ | ❌ | ❌ |
| Takes over build & flash | no — keep using Keil / idf.py / PIO | yes | no |

> Compiled from public docs, for orientation only. The scope here is deliberately narrow: get the editor configs right, leave the build chain alone.

## Build & test

```bash
python test.py           # 14 self-test groups, exit code 0 = all pass
python build.py          # PyInstaller → release/, migrates the auto-start registry path
```

Tests run entirely in temp directories and never touch your real config. Environment-dependent groups (real projects, Keil headers) are skipped automatically; two variables let you attach your own machine:

```bash
set KEIL_ROOT=E:\Apps\keil5_with_mdk\keil5
set KEIL_REAL_PROJECTS=E:\Project\board_a;E:\Project\board_b
```

## Config & logs

```
%APPDATA%\嵌入式转VSCode助手\
├─ config.json     # Keil dir, language, auto-refresh list
├─ last_run.log    # full log of the last run (overwritten)
└─ crash.log       # only on crash
```

## Known limitations

- **Windows only** (`winreg`, `ReadDirectoryChangesW`, `taskkill`, `os.startfile`)
- Writes editor config only — no toolchain install, no build, no flash
- C51 uses fuzzy parsing: navigation and basic completion work, precision is below ARM + clangd
- Change detection is based on `.uvprojx` content hashes; editing a `.c` file does not trigger a refresh (it doesn't need to)
- Renamed/moved project folders, and an ESP-IDF project that just produced `compile_commands.json`, need one manual run
- One board folder per VSCode window

## Disclaimer

Not affiliated with Arm, Keil, Microsoft, Espressif or PlatformIO. This tool only reads the compiler header paths from your local installation — **it distributes no third-party SDK or headers**.

## License

[MIT](LICENSE)
