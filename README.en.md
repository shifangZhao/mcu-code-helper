<div align="center">
  <img src="icon.png" width="88" alt="icon">
  <h1>Embedded2VSCode Assistant</h1>
  <p>Turn Keil / ESP-IDF / PlatformIO projects into configs VSCode + clangd can read<br>
  Write and read code in VSCode. Build and flash stays in Keil / idf.py / PIO.</p>

  ![platform](https://img.shields.io/badge/platform-Windows-0078D6)
  ![python](https://img.shields.io/badge/python-3.9%2B-blue)
  ![license](https://img.shields.io/badge/license-MIT-green)

  [中文](README.md)
</div>

---

## What it does

Navigation and completion in Keil's editor are unreliable. VSCode is a better place to write code, but it can't read `.uvprojx` and has no idea what an ESP-IDF project looks like.

This tool walks your project and writes the one file clangd reads: `compile_commands.json`, with the include paths and macros for every source file. Then it adds `.clangd` and `.vscode/settings.json`.

After that, `F12` lands on the real definition, and completion uses your actual build flags. Your Keil / idf.py / PIO build, flash and debug flow is untouched.

It writes editor config only. No toolchain install, no changes to the build environment.

## What it handles

| Situation | What happens |
| --- | --- |
| `F12` doesn't jump to the definition, completion is guesswork | Real build flags are generated, clangd parses by those |
| A C51 project, but clangd can't do 8051 | Switches to cpptools Tag Parser; `sfr`/`sbit` and friends are neutralized by macros |
| A file or macro changes and the config goes stale | Watches `.uvprojx`; refresh fires when it lands |
| Bootloader plus app, flags blended together | Per-target macros / CPU / file list, deduplicated by file |
| GBK and UTF-8 mixed, Chinese text turns to noise | Per-file encoding guessing is on, both render |
| Config written, but the language server needs a manual restart | Old clangd processes started before the write are killed; the extension spawns a new one |
| A colleague wants to use it but has no Python | Packed as one exe; copy it over, double-click |

## Supported projects

| Project | Detected by | Engine | Notes |
| --- | --- | --- | --- |
| Keil MDK · AC6 | `.uvprojx` / `.uvproj` | clangd | Best coverage; same front end as armclang |
| Keil MDK · AC5 | same | clangd | Supported; borrows armclang headers when AC6 is installed too |
| Keil C51 (8051) | `.uvprojx` | cpptools Tag Parser | clangd can't do 8051, so fuzzy parsing; `sfr`/`sbit`/`xdata`/`code`/`interrupt`/`_at_` neutralized by macros |
| ESP-IDF | `CMakeLists.txt` referencing `IDF_PATH` | clangd | Run `idf.py build` once first; its `build/compile_commands.json` gets copied to the project root |
| PlatformIO | `platformio.ini` | cpptools | clang-tidy and clangd are switched off (clang-tidy always false-positives `stddef.h` on xtensa); PIO's own config takes over |
| Generic CMake | projects that were already built | clangd | Only picks up an existing `compile_commands.json`, never guesses flags |

Folders named `docs / examples / 开发资料 / 例程 …`, `build / objects / listings / dist` and hidden directories are skipped, so vendor example code doesn't come along. Several projects in one folder are handled in a single run. A folder holding both ARM and C51 is handled as ARM only, because the two engines conflict; convert the C51 side on its own.

## Quick start

### Download the exe

Do this if you're handing it to a colleague. Grab `mcu-to-vscode-x.y.z-win64.zip` from [Releases](../../releases/latest), unzip, double-click. No Python needed. You can also drag a project folder onto the exe icon to prefill the path.

### Run from source

```bash
git clone https://github.com/shifangZhao/mcu-to-vscode.git
cd mcu-to-vscode
pip install -r requirements.txt
python main.py
```

Python 3.9+. To package it:

```bash
pip install pyinstaller
python build.py          # output in release/
```

## Usage

1. Click Select and pick the folder holding your project; the root of one board is enough
2. The Keil install folder is read from the registry. If it comes up empty, click Select on the right and pick the level containing the `ARM` folder, e.g. `...\keil5`. With C51 projects only, this field isn't used
3. Click Start and wait for `[done]` in the log
4. Open that folder in VSCode. The first index takes a minute or two, then navigation and completion work

On the VSCode side, install `clangd` for Keil (ARM) and ESP-IDF; install `C/C++` (cpptools) for C51 and PlatformIO, and skip clangd for those two.

## How it tracks changes

- Each converted project root plus the sha256 of every `.uvprojx` in it is stored in `%APPDATA%\嵌入式转VSCode助手\config.json`
- On launch every hash is compared; changed projects re-run, deleted directories drop out of the list
- While resident it uses `ReadDirectoryChangesW`: one thread per watched directory, blocked in the kernel call and using no CPU. A `.uvprojx` landing triggers it immediately, consecutive writes are merged over 3 seconds, and a full sweep runs every 10 minutes as a fallback
- Closing the window only hides it to the tray; monitoring keeps running. The tray menu reopens the window, shows the log, forces a scan, or exits for good
- The Guard button in the status bar toggles auto-start at logon (HKCU Run key, no admin rights needed), launching straight into the tray

## Compared with EIDE and existing scripts

| | This tool | EIDE (VSCode extension) | uvprojx→compile_commands scripts |
| --- | --- | --- | --- |
| Project changes | followed automatically | re-import required | re-run by hand |
| Language server | restarted after writing | not handled | not handled |
| C51 (8051) | supported, Tag Parser plus macro neutralization | partial | no |
| Multiple targets | per-target flags | not handled | usually not |
| Tray / auto-start | yes | no | no |
| Build and flash | left alone, still Keil / idf.py / PIO | taken over | left alone |

> Compiled from each project's public docs; check those docs before choosing. This tool stays narrow on purpose: get the editor config right, leave the build chain alone.

## Build and test

```bash
python test.py           # 14 self-test groups, exit code 0 = all pass
python build.py          # PyInstaller → release/, migrates the auto-start registry path
```

Tests run entirely in temp directories and never touch your real config. Groups that need this machine (real projects, Keil headers) are skipped when not found; a few environment variables attach your own:

```bash
set KEIL_ROOT=E:\Apps\keil5_with_mdk\keil5
set KEIL_REAL_PROJECTS=E:\Project\board_a;E:\Project\board_b
set SKIP_GUI_TESTS=1     # skip tray and window groups when there is no desktop session
```

CI runs the syntax check and the self-test on `windows-latest`, skipping the GUI and real-project groups.

## Config and logs

```
%APPDATA%\嵌入式转VSCode助手\
├─ config.json     # Keil dir, language, auto-refresh list
├─ last_run.log    # full log of the last run (overwritten)
└─ crash.log       # only on crash
```

Config lives in each machine's APPDATA, so machines don't interfere. Moving to a new PC means copying the exe over.

## Known limitations

- Windows only: `winreg`, `ReadDirectoryChangesW`, `taskkill` and `os.startfile` are all Windows-specific, and there's no plan to change that
- Editor config only; no toolchain install, no build, no flash
- C51 is fuzzy parsing; navigation and basic completion work, precision is below ARM with clangd
- Change detection looks at `.uvprojx` content hashes. Editing a `.c` file in Keil doesn't trigger a refresh, and doesn't need to
- A renamed or moved project folder, or an ESP-IDF project that just produced `compile_commands.json`, needs one manual run
- One board folder per VSCode window. Don't pick a parent folder shared by several boards, the configs will collide

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| Log says no project was found | Make sure the folder really holds a `.uvprojx` / `platformio.ini` / a `CMakeLists.txt` referencing `IDF_PATH`, and that it isn't inside a skipped docs or examples directory |
| Log says no Keil compiler headers were found | Click Select and point at the Keil install folder, the level containing `ARM` |
| ESP-IDF says it hasn't been built yet | Run `idf.py build` once, then run the tool again |
| Completion doesn't work | Convert once more; if it still fails, run `Restart language server` from `Ctrl+Shift+P` |
| Chinese text is garbled | Check that `files.autoGuessEncoding` is `true` in `.vscode/settings.json`; the tool writes it |

## Disclaimer

Not affiliated with Arm, Keil, Microsoft, Espressif or PlatformIO. "Keil" and "VSCode" belong to their respective owners. The tool only reads compiler header paths from your local installation and distributes no third-party SDK or headers.

## License

[MIT](LICENSE)
