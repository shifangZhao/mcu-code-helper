<div align="center">
  <img src="icon.png" width="88" alt="icon">
  <h1>MCU 代码助手</h1>
  <p>给 Keil / ESP-IDF / PlatformIO 工程补上 VSCode + clangd 能读的配置<br>
  代码在 VSCode 里写，编译下载还在 Keil / idf.py / PIO</p>

  ![platform](https://img.shields.io/badge/platform-Windows-0078D6)
  ![python](https://img.shields.io/badge/python-3.9%2B-blue)
  ![license](https://img.shields.io/badge/license-MIT-green)

  [English](README.en.md)
</div>

---

扫描工程，把 clangd 要的 `compile_commands.json` 写出来（每个源文件用哪些 include 路径、哪些宏），再补上 `.clangd` 和 `.vscode/settings.json`。之后在 VSCode 里按 `F12` 能跳到真正的定义，补全按实际编译参数算。

Keil / idf.py / PIO 的编译、下载、调试流程不动。Keil 里加了文件或改了宏，配置会自己重刷。

它只写编辑器配置，不装工具链、不改编译环境。

## 支持的工程

| 工程 | 补全引擎 |
| --- | --- |
| Keil MDK · AC6 / AC5 | clangd |
| Keil C51 (8051) | cpptools Tag Parser，`sfr`/`sbit`/`xdata`/`code` 等关键字由宏抹平 |
| ESP-IDF | clangd，需先 `idf.py build` 一次 |
| PlatformIO | cpptools |
| 通用 CMake | clangd，只接已 build 过、有 `compile_commands.json` 的 |

VSCode 侧装扩展：ARM 和 ESP-IDF 装 `clangd`；C51 和 PlatformIO 装 `C/C++`，这两种别装 clangd。

## 用法

先去 [Releases](../../releases/latest) 下 `mcu-code-helper-x.y.z-win64.zip`，解压双击，不用装 Python。或者从源码跑：

```bash
git clone https://github.com/shifangZhao/mcu-code-helper.git
cd mcu-code-helper
pip install -r requirements.txt
python main.py
```

然后在程序里：

1. 点「选择」选中放工程的文件夹，一块板子的根目录就够（工程文件夹也可以直接拖到 exe 图标上）
2. 「Keil 安装目录」一般能从注册表读到；显示是空的就点「选择」，选中包含 `ARM` 文件夹的那一层
3. 点「开始」，等日志出现 `[完]`
4. 用 VSCode 打开这个文件夹，第一次建索引等一两分钟

## 已知限制

- 只支持 Windows
- C51 是模糊解析，跳转和基础补全能用，精度不如 ARM 的 clangd
- 只在 Keil 里改 `.c` 文件不会触发重刷；目录改名或挪位置、ESP-IDF 首次 build 出 `compile_commands.json` 之后，要手动跑一次
- 一个 VSCode 窗口只开一块板子的文件夹，几块板子共用的上层目录别选

## License

[MIT](LICENSE)。与 Arm、Keil、Microsoft、Espressif、PlatformIO 均无隶属关系。
