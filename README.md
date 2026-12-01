<div align="center">
  <img src="icon.png" width="88" alt="icon">
  <h1>嵌入式转VSCode助手</h1>
  <p>把 Keil / ESP-IDF / PlatformIO 工程转成 VSCode + clangd 认得的配置<br>
  <b>写代码、看代码用 VSCode；编译、下载还是用 Keil / idf.py / PIO</b></p>

  ![platform](https://img.shields.io/badge/platform-Windows-0078D6)
  ![python](https://img.shields.io/badge/python-3.9%2B-blue)
  ![license](https://img.shields.io/badge/license-MIT-green)

  [English](README.en.md) · [快速开始](#快速开始) · [故障排查](#故障排查)
</div>

---

## 这个工具干什么

Keil 的编辑器跳转和补全一直不太好用，VSCode 的编辑体验明显更好，但 VSCode 不认识 `.uvprojx`，也不认识 ESP-IDF 的工程结构。

这个工具在两者之间搭一座桥：扫描你的工程，生成 clangd 唯一认的那份清单 **`compile_commands.json`**（里面写清每个源文件用哪些头文件路径、哪些宏），再补齐 `.clangd` 和 `.vscode/settings.json`。做完之后：

- ✅ 在 VSCode 里点变量、按 `F12` 直接跳定义，补全是真编译参数算出来的
- ✅ Keil / idf.py / PIO 的编译、下载、调试流程**一点不动**
- ✅ 工程在 Keil 里改了文件或宏，配置**自动跟着刷新**，不用手动重跑

它只写编辑器配置，不装工具链、不改编译环境。

## 解决的具体痛点

| 痛点 | 这个工具的做法 |
| --- | --- |
| Keil 里 `F12` 跳不到定义、补全靠猜 | 生成真实编译参数，clangd 精确解析 |
| C51 工程想用 VSCode，但 clangd 不支持 8051 | 自动切到 cpptools Tag Parser，`sfr`/`sbit` 不报错 |
| 工程加了文件、改了宏，配置就过期 | 监听 `.uvprojx` 落盘，毫秒级自动重刷 |
| bootloader + app 双 target，参数混一起 | 按 target 分别取宏/CPU/文件清单，同文件去重 |
| GBK / UTF-8 混杂，中文全是乱码 | 开启逐文件编码猜测，两边都能正常显示 |
| 改完配置要手动 Restart language server | 检测到旧 clangd 进程，自动 kill 掉让扩展拉新的 |
| 想给同事用，但对方没装 Python | 打包成绿色单 exe，双击就跑 |

## 支持的工程

| 工程类型 | 识别方式 | 补全引擎 | 说明 |
| --- | --- | --- | --- |
| Keil MDK · AC6 | `.uvprojx` / `.uvproj` | clangd | 完整支持，与 armclang 同源，解析最准 |
| Keil MDK · AC5 | 同上 | clangd | 支持；本机同时装了 AC6 时优先借 armclang 头文件 |
| Keil C51 (8051) | `.uvprojx` | cpptools Tag Parser | clangd 不支持 8051，改用模糊解析；`sfr`/`sbit`/`xdata`/`code`/`interrupt`/`_at_` 由宏抹平 |
| ESP-IDF | `CMakeLists.txt` 引用 `IDF_PATH` | clangd | 需先 `idf.py build` 一次，把 `build/compile_commands.json` 复制到工程根 |
| PlatformIO | `platformio.ini` | cpptools | 关掉 clang-tidy（xtensa 下必误报 `stddef.h`）和 clangd，交给 PIO 自己的配置 |
| 通用 CMake | 已 build 过的工程 | clangd | 只接已生成 `compile_commands.json` 的，不猜参数 |

扫描时会自动跳过 `开发资料 / 文档 / 例程 / 示例 / examples / docs`、`build / objects / listings / dist` 和隐藏目录，不会把厂家例程一起转进来。一个文件夹里有多个工程会一次全处理；同一目录下 ARM 与 C51 混合时只处理 ARM（两种补全引擎会打架），C51 请单独选它的目录。

## 快速开始

### 方式一：直接下 exe（给同事用）

到 [Releases](../../releases/latest) 下载 `Embedded2VSCode-x.y.z-win64.zip`，解压后双击 `嵌入式转VSCode助手.exe`。不需要装 Python。

也可以把工程文件夹**直接拖到 exe 图标上**，路径会自动填好。

### 方式二：从源码运行

```bash
git clone https://github.com/shifangZhao/keil-to-vscode.git
cd keil-to-vscode
pip install -r requirements.txt
python main.py
```

需要 Python 3.9+。打包成 exe：

```bash
pip install pyinstaller
python build.py          # 产物在 release/
```

## 使用步骤

1. 点「选择」，选中存放工程的文件夹（一块板子的根目录即可）
2. 「Keil 安装目录」会自动从注册表读；显示为空就点右侧「选择」，选中包含 `ARM` 文件夹那一层（例如 `...\keil5`）。没有 Keil 工程时这项用不上
3. 点「开始」，等日志出现 `[完]`
4. 用 VSCode 打开这个文件夹。第一次会建索引，等一两分钟，之后跳转和补全就正常了

VSCode 侧需要装的扩展：Keil(ARM) 和 ESP-IDF 装 **clangd**；C51 和 PlatformIO 装 **C/C++(cpptools)**，别装 clangd。

## 它是怎么保持同步的

- 每个转换过的工程根 + 每个 `.uvprojx` 的 **sha256** 记在 `%APPDATA%\嵌入式转VSCode助手\config.json`
- 启动时全量比对哈希，变了就自动重刷；目录被删了自动移出记录
- 常驻后走 **`ReadDirectoryChangesW` 事件驱动**：每个被盯目录一个线程阻塞在内核调用上（零 CPU 占用），`.uvprojx` 一落盘就触发，3 秒合并连续写入，另有 10 分钟兜底比对
- 关窗口只是缩进托盘，监控不停；托盘菜单可回主界面 / 看日志 / 立即巡检 / 彻底退出
- 状态栏「守护」按钮控制开机自启（HKCU Run 键，不需要管理员权限），登录后以托盘形态静默启动

## 和 EIDE、现成脚本的区别

| | 本工具 | EIDE（VSCode 扩展） | uvprojx→compile_commands 脚本 |
| --- | --- | --- | --- |
| 工程变动自动跟随 | ✅ 事件驱动 | 需重新导入工程 | ❌ 手动重跑 |
| 写完自动重启语言服务器 | ✅ | — | ❌ |
| C51 (8051) | ✅ Tag Parser + 宏抹平 | 部分支持 | ❌ |
| 多 target 分别取参数 | ✅ | — | 多数不处理 |
| 常驻托盘 / 开机自启 | ✅ | ❌ | ❌ |
| 是否接管编译下载 | 不接管，原地用 Keil / idf.py / PIO | 接管 | 不接管 |

> 上表按各项目公开文档整理，仅供选型参考，请以实际文档为准。本工具的定位很窄：**只把编辑器配置喂对**，编译链路一行不碰。

## 构建与测试

```bash
python test.py           # 14 组自测, 退出码 0 = 全过
python build.py          # PyInstaller 打包到 release/, 并自动迁移开机自启的注册表路径
```

自测全程用临时目录，不读写真实用户配置。依赖本机环境的用例（真实工程、Keil 头文件）找不到会自动跳过，另外环境变量可以接上你自己的机器：

```bash
set KEIL_ROOT=E:\Apps\keil5_with_mdk\keil5
set KEIL_REAL_PROJECTS=E:\Project\board_a;E:\Project\board_b
set SKIP_GUI_TESTS=1     # 无桌面会话(CI/远程)时跳过托盘与窗口用例
```

CI 在 `windows-latest` 上跑语法检查 + 自测，跳过 GUI 与真实工程相关用例。

## 配置与日志

```
%APPDATA%\嵌入式转VSCode助手\
├─ config.json     # Keil 目录、语言、自动刷新名单
├─ last_run.log    # 每次运行的完整日志(诊断用, 会重写)
└─ crash.log       # 只在崩溃时出现
```

配置存各自电脑的 APPDATA，多台机器互不干扰；换电脑把 exe 拷过去即可。

## 已知限制

- **仅 Windows**：用到 `winreg`、`ReadDirectoryChangesW`、`taskkill`、`os.startfile`，没有跨平台打算
- 只写编辑器配置，不装工具链、不编译、不烧录
- C51 走模糊解析：跳转和基础补全可用，精度不如 ARM 的 clangd
- 变动检测基于 `.uvprojx` 内容哈希——只在 Keil 里改 `.c` 内容不会触发（本来也不需要重刷）
- 目录改名或挪位置、ESP-IDF 首次 build 出 `compile_commands.json` 之后，需要手动跑一次
- 一个 VSCode 窗口只开一块板子的文件夹；别选几块板子共用的上层目录，配置会互相干扰

## 故障排查

| 现象 | 处理 |
| --- | --- |
| 日志提示「没找到工程」 | 确认目录里确实有 `.uvprojx` / `platformio.ini` / 引用 `IDF_PATH` 的 `CMakeLists.txt`，且不位于被跳过的资料/例程目录里 |
| 提示「没找到 Keil 编译器头文件」 | 点「选择」指定 Keil 安装目录（包含 `ARM` 那一层） |
| ESP-IDF 提示「还没编译过」 | 先 `idf.py build` 一次，再重跑 |
| 补全不工作 | 重新转一次；仍不行按 `Ctrl+Shift+P` 执行 `Restart language server` |
| 中文乱码 | 确认 `.vscode/settings.json` 里 `files.autoGuessEncoding` 为 `true`（本工具会写） |

## 免责声明

本项目与 Arm、Keil、Microsoft、Espressif、PlatformIO 均无隶属关系，"Keil"、"VSCode" 等名称归各自所有者。本工具只读取你本机安装的编译器头文件路径，**不分发任何第三方 SDK 或头文件**。

## License

[MIT](LICENSE)
