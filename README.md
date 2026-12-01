<div align="center">
  <img src="icon.png" width="88" alt="icon">
  <h1>嵌入式转VSCode助手</h1>
  <p>把 Keil / ESP-IDF / PlatformIO 工程转成 VSCode + clangd 能读的配置<br>
  代码在 VSCode 里写，编译下载还在 Keil / idf.py / PIO</p>

  ![platform](https://img.shields.io/badge/platform-Windows-0078D6)
  ![python](https://img.shields.io/badge/python-3.9%2B-blue)
  ![license](https://img.shields.io/badge/license-MIT-green)

  [English](README.en.md) · [快速开始](#快速开始) · [故障排查](#故障排查)
</div>

---

## 它做什么

Keil 的编辑器跳转不准，补全靠猜。VSCode 好用，但它读不懂 `.uvprojx`，也不知道 ESP-IDF 的工程长什么样。

这个工具扫一遍工程，把 clangd 唯一认的那份 `compile_commands.json` 写出来：每个源文件用哪些 include 路径、哪些宏，都在里面。再补上 `.clangd` 和 `.vscode/settings.json`。

之后在 VSCode 里按 `F12` 能跳到真正的定义，补全是照实际编译参数算的。Keil / idf.py / PIO 的编译、下载、调试照旧，一行没动。

它只写编辑器配置。工具链不装，编译环境不改。

## 处理哪些情况

| 情况 | 这里的处理 |
| --- | --- |
| Keil 里 `F12` 跳不到定义，补全靠猜 | 生成真实编译参数，clangd 按参数解析 |
| C51 工程想用 VSCode，clangd 不支持 8051 | 换 cpptools 的 Tag Parser，`sfr`/`sbit` 这类关键字先由宏抹平 |
| 工程加了文件、改了宏，配置就过期 | 盯 `.uvprojx` 落盘，变了就重刷 |
| bootloader + app 双 target，参数混在一起 | 按 target 分别取宏 / CPU / 文件清单，同一个文件去重 |
| GBK 和 UTF-8 混着放，中文全是乱码 | 开了逐文件编码猜测，两边都能显示 |
| 改完配置得手动 Restart language server | 发现旧 clangd 进程早于本次写入就 kill 掉，扩展会自己拉新的 |
| 想给同事用，对方没装 Python | 打成单个 exe，拷过去双击就跑 |

## 支持的工程

| 工程类型 | 识别方式 | 补全引擎 | 说明 |
| --- | --- | --- | --- |
| Keil MDK · AC6 | `.uvprojx` / `.uvproj` | clangd | 支持最完整，和 armclang 走同一套前端 |
| Keil MDK · AC5 | 同上 | clangd | 支持；本机同时装了 AC6 时借 armclang 的头文件 |
| Keil C51 (8051) | `.uvprojx` | cpptools Tag Parser | clangd 不支持 8051，只能模糊解析；`sfr`/`sbit`/`xdata`/`code`/`interrupt`/`_at_` 由宏抹平 |
| ESP-IDF | `CMakeLists.txt` 引用 `IDF_PATH` | clangd | 要先 `idf.py build` 一次，把 `build/compile_commands.json` 复制到工程根 |
| PlatformIO | `platformio.ini` | cpptools | 关掉 clang-tidy（xtensa 下必误报 `stddef.h`）和 clangd，交给 PIO 自己的配置 |
| 通用 CMake | 已 build 过的工程 | clangd | 只接已经生成 `compile_commands.json` 的，不猜参数 |

扫描时会跳过 `开发资料 / 文档 / 例程 / 示例 / examples / docs`、`build / objects / listings / dist` 和隐藏目录，厂家例程不会被一起转进来。一个文件夹里有多个工程，一次全处理。同一目录下 ARM 和 C51 混放时只处理 ARM，两种补全引擎会打架，C51 请单独选它那一层。

## 快速开始

### 直接下 exe

给同事用走这条。到 [Releases](../../releases/latest) 下 `mcu-to-vscode-x.y.z-win64.zip`，解压双击 `嵌入式转VSCode助手.exe`，不用装 Python。工程文件夹也可以直接拖到 exe 图标上，路径会自己填好。

### 从源码跑

```bash
git clone https://github.com/shifangZhao/mcu-to-vscode.git
cd mcu-to-vscode
pip install -r requirements.txt
python main.py
```

Python 3.9+。要打成 exe：

```bash
pip install pyinstaller
python build.py          # 产物在 release/
```

## 用起来

1. 点「选择」，选中放工程的文件夹，一块板子的根目录就够
2. 「Keil 安装目录」会从注册表读。显示是空的就点右边「选择」，选中包含 `ARM` 文件夹的那一层（比如 `...\keil5`）。只有 C51 工程时，这项用不上
3. 点「开始」，等日志出现 `[完]`
4. 用 VSCode 打开这个文件夹。第一次建索引要一两分钟，之后跳转和补全就正常了

VSCode 这边，Keil(ARM) 和 ESP-IDF 装 `clangd`；C51 和 PlatformIO 装 `C/C++`(cpptools)，这两种别装 clangd。

## 怎么跟着工程变

- 每个转换过的工程根，加上其中每个 `.uvprojx` 的 sha256，记在 `%APPDATA%\嵌入式转VSCode助手\config.json`
- 启动时把哈希全比一遍，变了的重刷，目录没了的移出记录
- 常驻之后走 `ReadDirectoryChangesW`：被盯的目录各占一个线程，阻塞在内核调用上，不占 CPU。`.uvprojx` 一落盘就触发，连续写入合并 3 秒，另有 10 分钟一次的兜底比对
- 关窗口只是缩进托盘，监控还在跑。托盘菜单能回主界面、看日志、立即巡检、彻底退出
- 状态栏的「守护」按钮管开机自启（HKCU Run 键，不需要管理员），登录后直接进托盘

## 跟 EIDE、现成脚本比

| | 本工具 | EIDE（VSCode 扩展） | uvprojx→compile_commands 脚本 |
| --- | --- | --- | --- |
| 工程变动 | 自动跟随 | 要重新导入工程 | 手动重跑 |
| 语言服务器 | 写完自动重启 | 不管 | 不管 |
| C51 (8051) | 支持，Tag Parser 加宏抹平 | 部分支持 | 不支持 |
| 多 target | 分开取参数 | 不管 | 多数不处理 |
| 托盘 / 开机自启 | 有 | 无 | 无 |
| 编译下载 | 不接管，仍在 Keil / idf.py / PIO | 接管 | 不接管 |

> 这张表按各项目公开文档整理，选型时以各自的文档为准。本工具管得很窄：只把编辑器配置喂对，编译链路一行不碰。

## 构建与测试

```bash
python test.py           # 14 组自测, 退出码 0 = 全过
python build.py          # PyInstaller 打包到 release/, 并自动迁移开机自启的注册表路径
```

自测全程用临时目录，不读写真实用户配置。要看本机环境的用例（真实工程、Keil 头文件）找不到会自动跳过，另外几个环境变量可以接上你自己的机器：

```bash
set KEIL_ROOT=E:\Apps\keil5_with_mdk\keil5
set KEIL_REAL_PROJECTS=E:\Project\board_a;E:\Project\board_b
set SKIP_GUI_TESTS=1     # 无桌面会话(CI/远程)时跳过托盘与窗口用例
```

CI 在 `windows-latest` 上跑语法检查和自测，跳过 GUI 和真实工程相关的用例。

## 配置与日志

```
%APPDATA%\嵌入式转VSCode助手\
├─ config.json     # Keil 目录、语言、自动刷新名单
├─ last_run.log    # 每次运行的完整日志(诊断用, 会重写)
└─ crash.log       # 只在崩溃时出现
```

配置存在各自电脑的 APPDATA 里，多台机器互不干扰。换电脑把 exe 拷过去就行。

## 已知限制

- 只支持 Windows：`winreg`、`ReadDirectoryChangesW`、`taskkill`、`os.startfile` 都是 Windows 才有的，也没打算跨平台
- 只写编辑器配置，不装工具链、不编译、不烧录
- C51 是模糊解析，跳转和基础补全能用，精度不如 ARM 那边的 clangd
- 变动检测看的是 `.uvprojx` 的内容哈希。只在 Keil 里改 `.c` 文件不会触发，那种情况本来也不用重刷
- 目录改名、挪位置，或者 ESP-IDF 第一次 build 出 `compile_commands.json` 之后，得手动跑一次
- 一个 VSCode 窗口只开一块板子的文件夹。几块板子共用的上层目录别选，配置会互相干扰

## 故障排查

| 现象 | 处理 |
| --- | --- |
| 日志提示「没找到工程」 | 确认目录里确实有 `.uvprojx` / `platformio.ini` / 引用 `IDF_PATH` 的 `CMakeLists.txt`，并且不在被跳过的资料、例程目录里 |
| 提示「没找到 Keil 编译器头文件」 | 点「选择」指定 Keil 安装目录，选包含 `ARM` 那一层 |
| ESP-IDF 提示「还没编译过」 | 先 `idf.py build` 一次，再重跑 |
| 补全不工作 | 重新转一次；仍不行按 `Ctrl+Shift+P` 执行 `Restart language server` |
| 中文乱码 | 确认 `.vscode/settings.json` 里 `files.autoGuessEncoding` 是 `true`，本工具会写 |

## 免责声明

本项目与 Arm、Keil、Microsoft、Espressif、PlatformIO 均无隶属关系，"Keil"、"VSCode" 等名称归各自所有者。工具只读取你本机安装的编译器头文件路径，不分发任何第三方 SDK 或头文件。

## License

[MIT](LICENSE)
