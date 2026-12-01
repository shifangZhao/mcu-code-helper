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

It walks your project and writes the `compile_commands.json` clangd needs: include paths and macros for every source file. Then it adds `.clangd` and `.vscode/settings.json`. After that, `F12` lands on the real definition and completion uses your actual build flags.

Your Keil / idf.py / PIO build, flash and debug flow is untouched, and the configs refresh themselves when files or macros change in Keil.

It writes editor config only. No toolchain install, no changes to the build environment.

## Supported projects

| Project | Engine |
| --- | --- |
| Keil MDK · AC6 / AC5 | clangd |
| Keil C51 (8051) | cpptools Tag Parser; `sfr`/`sbit`/`xdata`/`code` neutralized by macros |
| ESP-IDF | clangd; run `idf.py build` once first |
| PlatformIO | cpptools |
| Generic CMake | clangd; only projects already built with a `compile_commands.json` |

Extensions on the VSCode side: `clangd` for ARM and ESP-IDF, `C/C++` for C51 and PlatformIO. Don't install clangd for those two.

## Usage

Grab `mcu-to-vscode-x.y.z-win64.zip` from [Releases](../../releases/latest), unzip, double-click. No Python needed. Or run from source:

```bash
git clone https://github.com/shifangZhao/mcu-to-vscode.git
cd mcu-to-vscode
pip install -r requirements.txt
python main.py
```

Then in the app:

1. Click Select and pick the folder holding your project; the root of one board is enough (you can also drag a project folder onto the exe icon)
2. The Keil install folder is usually read from the registry. If the field is empty, click Select and pick the level containing the `ARM` folder
3. Click Start and wait for `[done]` in the log
4. Open that folder in VSCode; the first index takes a minute or two

## Known limitations

- Windows only
- C51 uses fuzzy parsing; navigation and basic completion work, precision is below ARM with clangd
- Editing a `.c` file in Keil doesn't trigger a refresh; a renamed or moved project folder, or an ESP-IDF project that just produced `compile_commands.json`, needs one manual run
- One board folder per VSCode window; don't pick a parent folder shared by several boards

## License

[MIT](LICENSE). Not affiliated with Arm, Keil, Microsoft, Espressif or PlatformIO.
