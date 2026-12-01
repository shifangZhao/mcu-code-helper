# MCU 代码助手 (单 exe 单进程)
# 双击 = 界面 + 托盘 + 工程监控一体; 关闭窗口缩进托盘, 监控不停止;
# 托盘菜单可回主界面/打开日志/立即巡检/彻底退出。开机自启见"守护"按钮。
# 核心逻辑在 core.py, 本文件负责界面与托盘。
import os
import queue
import sys
import threading
import time
import tkinter.filedialog
from pathlib import Path

import customtkinter as ctk

import core
from core import (CONFIG_DIR, STRINGS, __version__, L, load_config,
                  save_config, find_projects, detect_watch_changes, run_logged,
                  record_watch, read_text_auto, app_single_instance_guard,
                  daemon_autostart_enabled, set_daemon_autostart, registry_keil_root,
                  purge_stale_autostart)

def build_tray(show_cb, logs_cb, scan_cb, exit_cb):
    """托盘图标: 回调注入, 便于测试; pystray.run() 由 tray_loop 调用。"""
    import pystray
    from PIL import Image

    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    try:
        image = Image.open(base / "icon.png")
    except Exception:
        image = Image.new("RGB", (64, 64), (37, 99, 235))  # 找不到图标时兜底画方块

    menu = pystray.Menu(
        pystray.MenuItem(L("tray_open_gui"), show_cb, default=True),
        pystray.MenuItem(L("tray_open_logs"), logs_cb),
        pystray.MenuItem(L("tray_scan_now"), scan_cb),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(L("tray_exit"), exit_cb),
    )
    return pystray.Icon(L("app_title"), image, L("app_title"), menu)


HELP_TEXT_ZH = """【这个工具是干什么的】

用 Keil / ESP-IDF 写单片机代码,编辑器跳转和补全都弱。VSCode 编辑体验好,但它不认识
Keil 的 .uvprojx 和 ESP-IDF 的工程结构。这个工具把 Keil、ESP-IDF、PlatformIO 工程
转换成 VSCode 能认的格式。转换之后:写代码、看代码在 VSCode,
编译、下载还是在 Keil / idf.py / PIO,不影响原来的用法。

【准备工作,装一次就行】

1. 电脑上装好 VSCode;Keil/ESP-IDF 工程装 clangd 扩展。
2. 第一次用的时候,VSCode 右下角可能提示下载 clangd 服务程序,点允许,等它下完。

【原理】

VSCode 靠 clangd 插件做代码提示。clangd 不看 .uvprojx,它只认一份清单文件 compile_commands.json,
里面写清楚:每个源文件用哪些头文件路径、哪些宏定义。本工具做的事:

  1. 扫描所选文件夹里的工程(自动跳过"开发资料/例程/文档"等目录):
     Keil(.uvprojx/.uvproj)、ESP-IDF(CMakeLists.txt 引用 IDF_PATH)、PlatformIO(platformio.ini),
     不要求固定的目录结构。
  2. Keil 工程:读出 CPU 型号、宏定义、头文件路径、源文件清单、AC5/AC6 编译器类型,
     生成 compile_commands.json(AC6 优先用 armclang 头文件;只有 AC5 的电脑退回 armcc)。
     C51 工程:生成 c_cpp_properties.json 并启用 cpptools 的 Tag Parser(模糊解析),
     因为 clangd 不支持 8051。
  3. ESP-IDF 工程:idf.py 编译时会在 build\\ 下生成 compile_commands.json,
     本工具把它复制到工程根目录,clangd 直接可用。
  4. 各工程统一生成 .clangd 和 .vscode\\settings.json,关掉 cpptools 提示避免和 clangd 冲突,
     并开启按文件猜测编码(autoGuessEncoding):GBK/UTF-8 混杂的工程两边都正常显示。
     settings.json 只刷新本工具管理的四项,其他自定义设置(CMake 路径等)保留。

【支持范围】

- AC6 / armclang 工程:完整支持(clangd 和 armclang 同源,解析最准)。
- AC5 / armcc 工程:也支持;如果电脑里同时装了 AC6,会优先借 armclang 的头文件。
- C51(8051)工程:支持。clangd 不支持 8051, 所以 C51 自动改用 cpptools 的 Tag Parser
  (模糊解析):sbit/sfr 等非标准关键字不会报错, 跳转和基础补全可用。
- ESP-IDF(ESP32)工程:支持。前提是先用 idf.py build 编译过一次(要靠编译生成
  compile_commands.json),之后重跑本工具即可。没编译过会提示。
- PlatformIO(ESP32/Arduino)工程:支持。扫描到 platformio.ini 的目录时,
  会给该工程写入 .vscode\\settings.json:关闭 clang-tidy(它不认识 xtensa
  交叉编译器的内置头文件, 会误报 'stddef.h' not found)和 clangd,
  补全交给 cpptools(PIO 编译时会自动生成头文件配置)。
- 一个文件夹里有多个工程:一次全部处理。
- 同一文件夹里既有 ARM 又有 C51:只处理 ARM; C51 请单独选它的目录转换。

【使用步骤】

1. 点"选择",选中存放工程的文件夹(一块板子的根目录即可)。
2. "Keil 安装目录"会自动从注册表读取;如果显示为空,点右侧"选择",选中包含 ARM 文件夹的
   Keil 安装目录(例如 ...\\keil5),路径会记住。没有 Keil 工程时此项用不上。
3. 点"开始",等日志出现 [完]。
4. 用 VSCode 打开这个文件夹(文件-打开文件夹)。第一次打开右下角会转圈建索引,等一两分钟。
   之后点变量就能跳转,写代码就有补全。

【托盘与开机自启(可选)】

关掉主窗口只是缩到任务栏托盘, 监控继续; 托盘图标右键或左键:
- 打开主界面
- 打开日志
- 立即巡检
- 退出助手(真正退出, 监控停止)

状态栏的"守护"按钮控制开机自启(当前用户的 Run 注册表键, 不需要管理员权限):
开启后登录 Windows 就自动以托盘形态运行, 不弹窗; 再点一次关闭自启。

【拿到别人的电脑上用】

本工具是绿色单文件,不需要装 Python,双击就能跑。但对方的电脑要满足:

1. 装好 VSCode,并按用途装扩展:
   - Keil(ARM)工程 → 装 clangd 扩展。
   - C51 工程 → 装 C/C++(cpptools)扩展,不用装 clangd。
   - ESP-IDF / PlatformIO 工程 → 分别装 ESP-IDF / PlatformIO IDE 扩展;IDF 补全用 clangd。
2. Keil 工程要装 Keil(注册表认不到就手动选安装目录);IDF 工程要装好 ESP-IDF 环境。
3. PlatformIO/ESP-IDF 首次编译会自动下载工具链,国内网络慢的话挂代理,下载一次以后离线可用。
4. 本工具只写编辑器配置,不动编译环境;扩展与各工具链的安装跟本机无关,各装各的。
5. 把工具和说明发给同事即可;配置文件存各自电脑的 APPDATA,互不串线。

【什么时候需要重新转换】

大多数情况不用管:每个转换过的工程根都会被记住,本工具每次启动都会比对
uvprojx 的哈希,发现变动(Keil 里加文件/改路径/改宏)就自动重刷,不用手动跑。
也可以随时点状态栏的"刷新全部"手动重刷所有已记录工程。

仍需要手动的情况:
- 板子文件夹改名或挪了位置:在新位置跑一次即可,之后恢复自动刷新。
- ESP-IDF 工程刚编译出 build\\compile_commands.json(第一次 build 后跑一次)。

【遇到问题】

- 日志提示"没找到工程":确认目录里确实有 .uvprojx/.uvproj/CMakeLists(ESP-IDF)/platformio.ini,
  且不位于"开发资料/例程/文档"这类会被自动跳过的目录里。
- 日志提示"没找到 Keil 编译器头文件":点"选择"指定 Keil 安装目录(包含 ARM 文件夹那一层)。
- ESP-IDF 工程提示"还没编译过":先 idf.py build 一次,再重跑本工具。
- 补全不工作:重新转一次;还不行,在 VSCode 按 Ctrl+Shift+P,输入 Restart language server 回车。
- 一个 VSCode 窗口只打开一块板子的文件夹。转换时也别选几块板子共用的上层文件夹,
  各板配置会互相干扰。
- 编译和下载:照常在 Keil / idf.py / PIO 里操作,和这个工具无关。
"""

HELP_TEXT_EN = """【What does this tool do】

MCU code is usually written in Keil or ESP-IDF, whose editors have weak navigation and
completion. VSCode feels much better, but it does not understand .uvprojx or ESP-IDF
projects. This tool converts Keil, ESP-IDF and PlatformIO projects into formats VSCode
understands. Afterwards: write and browse code in VSCode; build and flash stays in
Keil / idf.py / PIO — your workflow is unchanged.

【One-time preparation】

1. Install VSCode; install the clangd extension for Keil/ESP-IDF projects.
2. On first use VSCode may offer to download the clangd server — click allow and wait.

【How it works】

VSCode relies on the clangd extension for code intelligence. clangd ignores .uvprojx;
it only reads a manifest called compile_commands.json that lists, for every source
file, the include paths and macros used to build it. This tool:

  1. Scans the selected folder for projects (skipping docs/examples folders):
     Keil (.uvprojx/.uvproj), ESP-IDF (CMakeLists.txt referencing IDF_PATH) and
     PlatformIO (platformio.ini). No fixed folder layout required.
  2. For Keil projects it reads CPU type, macros, include paths, the source list and
     the AC5/AC6 compiler, then generates compile_commands.json (AC6 preferred via
     armclang headers; armcc only on machines without AC6). C51 projects get a
     c_cpp_properties.json and cpptools' Tag Parser instead, because clangd does not
     support 8051; sfr/sbit keywords are neutralized via macros.
  3. For ESP-IDF projects, idf.py builds generate build\\compile_commands.json;
     the tool copies it to the project root so clangd picks it up immediately.
  4. It also writes .clangd and .vscode\\settings.json for every project: cpptools
     is disabled to avoid conflicts with clangd, and per-file encoding guessing
     (autoGuessEncoding) is enabled so GBK/UTF-8 mixed projects display correctly.
     Only four managed keys are refreshed; your custom settings are kept.

【Supported projects】

- AC6 / armclang: fully supported (clangd and armclang share the same front end).
- AC5 / armcc: supported too; with AC6 also installed, armclang headers are preferred.
- C51 (8051): supported. clangd cannot handle 8051, so C51 switches to cpptools' Tag
  Parser (fuzzy parsing): non-standard keywords like sbit/sfr are neutralized.
- ESP-IDF (ESP32): supported. Build once with 'idf.py build' first (compile_commands.json
  comes from the build), then run this tool. You will be reminded if it was never built.
- PlatformIO (ESP32/Arduino): supported. For folders containing platformio.ini the tool
  writes .vscode\\settings.json disabling clang-tidy (it false-positives 'stddef.h' not
  found on xtensa) and clangd; completion is provided by cpptools via PIO.
- Multiple projects in one folder: all processed in one run.
- ARM + C51 mixed in one folder: only ARM processed; convert C51 separately.

【Usage】

1. Click Pick and select the folder holding the projects (one board's root is enough).
2. "Keil install folder" is read from the registry automatically; if empty, pick the
   folder containing ARM (e.g. ...\\keil5). Not needed if you have no Keil projects.
3. Click Start and wait for [done] in the log.
4. Open that folder in VSCode. The first open builds the index for a minute or two;
   then navigation and completion just work.

【Tray & auto-start (optional)】

Closing the main window only hides it to the notification area; monitoring
keeps running. From the tray icon:
- Reopen the main window
- Open logs
- Scan now
- Exit (stops monitoring for real)

The "Guard" button in the status bar toggles auto-start at logon (current
user's Run registry key, no admin rights): Windows then launches the app
straight into the tray on login. Click again to disable.

【Sharing with colleagues】

The tool is a single portable exe — no Python needed. The other machine needs:

1. VSCode plus extensions per project type:
   - Keil (ARM) → clangd extension.
   - C51 → C/C++ (cpptools) extension, clangd not needed.
   - ESP-IDF / PlatformIO → their respective extensions; IDF completion uses clangd.
2. Keil projects need Keil installed (pick the folder manually if the registry lookup
   fails); IDF projects need the ESP-IDF environment ready.
3. First builds of PlatformIO/ESP-IDF download toolchains — use a proxy if needed.
4. This tool only writes editor config; it never touches your build environment.
5. Config lives in each machine's APPDATA, so nothing is shared between PCs.

【When to re-run】

Usually never by hand: every converted project root is remembered, and on each launch
the tool compares uvprojx hashes - if anything changed (files added in Keil, include
paths, macros), it re-runs automatically. You can also hit "Refresh all" in the
status bar at any time.

Only two manual cases remain:
- The board folder was renamed or moved: run once in the new location; auto-refresh
  resumes afterwards.
- An ESP-IDF project just produced build\\compile_commands.json (run once after the
  first build).

【Troubleshooting】

- "No project found": make sure the folder really contains .uvprojx/.uvproj/
  ESP-IDF/platformio.ini and is not inside a skipped folder (docs/examples).
- "Keil compiler headers not found": pick the Keil install folder (the level that
  contains ARM).
- ESP-IDF "not built yet": run idf.py build once, then re-run this tool.
- Completion not working: re-run the tool; if it still fails, press Ctrl+Shift+P and
  run "Restart language server".
- Open only one board's folder per VSCode window, and never pick a shared parent of
  several boards — configs would interfere.
- Build and flash stay in Keil / idf.py / PIO, unrelated to this tool.
"""

HELP_TEXTS = {"zh": HELP_TEXT_ZH, "en": HELP_TEXT_EN}


# ---------- 界面 ----------
ACCENT, ACCENT_HOVER = "#2563EB", "#1D4ED8"
SUBTEXT = "#9CA3AF"
LOG_OK, LOG_WARN, LOG_ERR, LOG_END = "#7EE787", "#E3B341", "#FF7B72", "#79C0FF"


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        core._LANG = load_config().get("lang") or "zh"
        if core._LANG not in STRINGS:
            core._LANG = "zh"
        ctk.set_appearance_mode("dark")
        self.title(L("app_title"))
        # 尺寸随屏幕走, 最小尺寸保证底栏按钮不被裁剪
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w = min(1000, max(880, int(sw * 0.46)))
        h = min(720, max(620, int(sh * 0.58)))
        self.minsize(880, 620)
        self._set_icon()
        # 屏幕正中打开
        self.update_idletasks()
        x = (self.winfo_screenwidth() - w) // 2
        y = (self.winfo_screenheight() - h) // 3
        self.geometry(f"{w}x{h}+{x}+{y}")

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # 标题
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, columnspan=4, sticky="ew", padx=24, pady=(20, 4))
        head_l = ctk.CTkFrame(head, fg_color="transparent")
        head_l.pack(side="left")
        self.title_label = ctk.CTkLabel(head_l, text=L("app_title"),
                                        font=("Microsoft YaHei UI", 20, "bold"))
        self.title_label.pack(anchor="w")
        self.subtitle_label = ctk.CTkLabel(head_l,
                                           text=L("app_subtitle") + f"  v{__version__}",
                                           font=("Microsoft YaHei UI", 12),
                                           text_color=SUBTEXT)
        self.subtitle_label.pack(anchor="w")
        self.btn_lang = ctk.CTkButton(head, text=L("btn_lang"), width=52, height=32,
                                      corner_radius=8, fg_color="transparent",
                                      border_width=1, border_color="#4B5563",
                                      hover_color="#374151",
                                      font=("Microsoft YaHei UI", 12),
                                      command=self.toggle_lang)
        self.btn_daemon = ctk.CTkButton(head, width=92, height=32,
                                        corner_radius=8, fg_color="transparent",
                                        border_width=1, border_color="#4B5563",
                                        hover_color="#374151",
                                        font=("Microsoft YaHei UI", 12),
                                        command=self.toggle_daemon)
        self.btn_daemon.configure(text=L("btn_daemon_on")
                                  if daemon_autostart_enabled()
                                  else L("btn_daemon_off"))
        self.btn_daemon.pack(side="right", padx=(0, 16), pady=(6, 0))
        self.btn_lang.pack(side="right", padx=(0, 6), pady=(6, 0))
        self.btn_help = ctk.CTkButton(head, text=L("btn_help"), width=88, height=32,
                                      corner_radius=8, fg_color="transparent",
                                      border_width=1, border_color="#4B5563",
                                      hover_color="#374151",
                                      font=("Microsoft YaHei UI", 12),
                                      command=self.show_help)
        self.btn_help.pack(side="right", pady=(6, 0))

        # 目录选择卡片
        card = ctk.CTkFrame(self, corner_radius=12)
        card.grid(row=1, column=0, columnspan=4, sticky="ew", padx=24, pady=(12, 12))
        card.grid_columnconfigure(1, weight=1)

        def field_label(row, text):
            lb = ctk.CTkLabel(card, text=text, font=("Microsoft YaHei UI", 12),
                              text_color=SUBTEXT)
            lb.grid(row=row, column=0, sticky="w", padx=(16, 10), pady=6)
            return lb

        self.lbl_root = field_label(0, L("lbl_root"))
        # 把文件夹拖到 exe 图标上时, 资源管理器会把它作为命令行参数传进来, 直接填入
        prefill = next((a for a in sys.argv[1:]
                        if not a.startswith("-") and Path(a).is_dir()), "")
        self.path_var = ctk.StringVar(value=prefill)
        self.entry_root = ctk.CTkEntry(card, textvariable=self.path_var, height=38,
                                       font=("Consolas", 13), corner_radius=8,
                                       placeholder_text=L("ph_root"))
        self.entry_root.grid(row=0, column=1, sticky="ew", padx=(0, 8), pady=6)
        self.btn_pick = ctk.CTkButton(card, text=L("btn_pick"), width=72, height=38,
                                      corner_radius=8, fg_color="transparent",
                                      border_width=1, border_color="#4B5563",
                                      hover_color="#374151",
                                      font=("Microsoft YaHei UI", 13),
                                      command=self.pick_dir)
        self.btn_pick.grid(row=0, column=2, padx=(0, 16), pady=6)

        # Keil 安装目录(自动从注册表检测, 也可手动指定)
        self.lbl_keil = field_label(1, L("lbl_keil"))
        self.keil_var = ctk.StringVar(
            value=str(load_config().get("keil_dir") or registry_keil_root() or ""))
        self.entry_keil = ctk.CTkEntry(card, textvariable=self.keil_var, height=38,
                                       font=("Consolas", 13), corner_radius=8,
                                       placeholder_text=L("ph_keil"))
        self.entry_keil.grid(row=1, column=1, sticky="ew", padx=(0, 8), pady=6)
        self.btn_pick_keil = ctk.CTkButton(card, text=L("btn_pick"), width=72, height=38,
                                           corner_radius=8, fg_color="transparent",
                                           border_width=1, border_color="#4B5563",
                                           hover_color="#374151",
                                           font=("Microsoft YaHei UI", 13),
                                           command=self.pick_keil)
        self.btn_pick_keil.grid(row=1, column=2, padx=(0, 16), pady=6)

        self.go = ctk.CTkButton(card, text=L("btn_start"), height=38, corner_radius=8,
                                fg_color=ACCENT, hover_color=ACCENT_HOVER,
                                font=("Microsoft YaHei UI", 13, "bold"),
                                command=self.start)
        self.go.grid(row=2, column=0, columnspan=3, sticky="ew", padx=16, pady=(10, 14))

        # 日志
        self.log_box = ctk.CTkTextbox(self, corner_radius=12,
                                      font=("Consolas", 13),
                                      fg_color="#161B22",
                                      text_color="#D8DEE9")
        self.log_box.grid(row=2, column=0, columnspan=4, sticky="nsew", padx=24, pady=(0, 8))
        tk_box = self.log_box._textbox
        for name, color in (("ok", LOG_OK), ("warn", LOG_WARN),
                            ("err", LOG_ERR), ("end", LOG_END)):
            tk_box.tag_config(name, foreground=color)

        # 状态栏 + 打开日志入口
        self.status = ctk.CTkLabel(self, text=L("status_ready"), anchor="w",
                                   font=("Microsoft YaHei UI", 12),
                                   text_color=SUBTEXT)
        self.status.grid(row=3, column=0, sticky="ew", padx=(26, 8), pady=(0, 12))
        self.btn_log = ctk.CTkButton(self, text=L("btn_log"), width=92, height=28,
                                     corner_radius=8, fg_color="transparent",
                                     border_width=1, border_color="#4B5563",
                                     hover_color="#374151",
                                     font=("Microsoft YaHei UI", 12),
                                     command=self.open_logs)
        self.btn_clear = ctk.CTkButton(self, text=L("btn_clear_log"), width=92,
                                       height=28, corner_radius=8,
                                       fg_color="transparent", border_width=1,
                                       border_color="#4B5563", hover_color="#374151",
                                       font=("Microsoft YaHei UI", 12),
                                       command=self.clear_log)
        self.btn_clear.grid(row=3, column=1, padx=(0, 8), pady=(0, 12))
        self.btn_log.grid(row=3, column=2, padx=(0, 8), pady=(0, 12))
        self.btn_refresh = ctk.CTkButton(self, text=L("btn_refresh"), width=92, height=28,
                                         corner_radius=8, fg_color="transparent",
                                         border_width=1, border_color="#4B5563",
                                         hover_color="#374151",
                                         font=("Microsoft YaHei UI", 12),
                                         command=self.refresh_all)
        self.btn_refresh.grid(row=3, column=3, padx=(0, 26), pady=(0, 12))
        self.refresh_lock = threading.Lock()
        self.tray_stop = threading.Event()
        self.monitor_stop = threading.Event()
        self.show_request = threading.Event()
        # 启动即后台比对已记录工程的 uvprojx 哈希, 有变动就自动重刷
        threading.Thread(target=self.auto_refresh, daemon=True).start()
        # 事件驱动监控循环(进程内): uvprojx 一变就重刷, 关窗口也不停
        threading.Thread(target=self.monitor_loop, daemon=True).start()
        # 系统托盘: 关窗口后从这里回主界面/彻底退出
        threading.Thread(target=self.tray_loop, daemon=True).start()
        self.protocol("WM_DELETE_WINDOW", self.hide_to_tray)
        # 只有开机自启的启动(--tray)才缩进托盘; 双击 exe 永远弹出主界面
        if "--tray" in sys.argv:
            self.withdraw()

        self.busy = False
        self.msgs = queue.Queue()
        self.after(100, self.poll_log)

    def _set_icon(self):
        ico = Path(__file__).with_name("icon.ico")
        if not ico.exists():
            ico = Path("icon.ico")
        if ico.exists():
            try:
                self.iconbitmap(str(ico))
            except Exception:
                pass  # 没图标不影响功能

    # ---------- 语言切换 ----------
    def toggle_lang(self):
        if self.busy:
            return  # 转换进行中不切, 免得半程日志两种语言混着来
        core._LANG = "en" if core._LANG == "zh" else "zh"
        save_config(lang=core._LANG)
        self.refresh_texts()

    def open_logs(self):
        # 日志目录里 last_run.log 每次运行都会重写, crash.log 只在崩溃时出现
        try:
            os.startfile(str(CONFIG_DIR))  # Windows 专属 API, 本工具本来就是
        except OSError:
            pass

    def hide_to_tray(self):
        # 关窗口不是退出: 缩进托盘, 监控继续; 退出走托盘菜单
        self.withdraw()
        self.status.configure(text=L("status_tray_hidden"), text_color=SUBTEXT)

    def tray_loop(self):
        try:
            build_tray(
                show_cb=lambda: self.show_request.set(),
                logs_cb=self.open_logs,
                scan_cb=lambda: threading.Thread(target=lambda: self._refresh_recorded(),
                                                 daemon=True).start(),
                exit_cb=lambda: (self.tray_stop.set(), self.monitor_stop.set(),
                                 os._exit(0)),
            ).run()
        except Exception:
            pass  # 托盘起不来(如远程会话)不致命, 主界面照常用

    def clear_log(self):
        self.log_box.delete("1.0", "end")

    def refresh_texts(self):
        self.title(L("app_title"))
        self.title_label.configure(text=L("app_title"))
        self.subtitle_label.configure(text=L("app_subtitle") + f"  v{__version__}")
        self.btn_help.configure(text=L("btn_help"))
        self.btn_lang.configure(text=L("btn_lang"))
        self.btn_log.configure(text=L("btn_log"))
        self.btn_clear.configure(text=L("btn_clear_log"))
        self.btn_refresh.configure(text=L("btn_refresh"))
        self.btn_daemon.configure(text=L("btn_daemon_on")
                                  if daemon_autostart_enabled() else L("btn_daemon_off"))

    def _refresh_recorded(self):
        """比对并重刷已记录工程, 返回是否有变动。启动自检/监控循环/托盘巡检共用。"""
        watch = load_config().get("watch") or {}
        if not isinstance(watch, dict):
            return False
        changed, missing = detect_watch_changes(watch)
        for root in missing:
            watch.pop(root, None)
            self.log(L("log_watch_drop", root=root))
        if not changed:
            save_config(watch=watch)
            return False
        keil = load_config().get("keil_dir") or None
        self.log(L("log_auto_start", n=len(changed)))
        save_config(watch=watch)
        for root in changed:
            run_logged(log=self.log, root_dir=root, keil_dir=keil)
        self.log(L("log_auto_done"))
        return True

    def collect_watch_dirs(self):
        """监控目标: 已记录工程的 uvprojx 所在目录 + 配置目录本身(新工程即时接入)。"""
        dirs = {str(core.CONFIG_DIR)}
        watch = load_config().get("watch") or {}
        for root in watch:
            rp = Path(root)
            if rp.is_dir():
                for uv in find_projects(rp):
                    dirs.add(str(uv.parent))
        return dirs

    def auto_refresh(self):
        # 启动时后台比对: uvprojx 变了就自动重刷, 目录没了就移出记录
        with self.refresh_lock:
            self.busy = True
            try:
                self._refresh_recorded()
            finally:
                self.busy = False

    def monitor_loop(self):
        """事件驱动监控循环: uvprojx 一落盘毫秒级重刷; 10 分钟兜底全量比对。"""
        watcher = core.UvprojxWatcher()
        watcher.update_dirs(self.collect_watch_dirs())
        while not self.monitor_stop.is_set():
            woke = watcher.wake.wait(600)
            if woke:
                watcher.wake.clear()
                time.sleep(3)  # Keil 保存是一串连续写, 稍作合并再刷
            with self.refresh_lock:
                if not self.busy:
                    try:
                        self._refresh_recorded()
                    except Exception as e:
                        self.log(L("err_crash", e=e), "err")
            with self.refresh_lock:
                watcher.update_dirs(self.collect_watch_dirs())

    def refresh_all(self):
        if self.busy:
            return
        watch = load_config().get("watch") or {}
        if not isinstance(watch, dict) or not watch:
            self.append_log(L("log_watch_empty"), "warn")
            return
        self.status.configure(text=L("status_processing", path=L("btn_refresh")),
                              text_color=ACCENT)
        threading.Thread(target=self._refresh_all_work, daemon=True).start()

    def toggle_daemon(self):
        # 开机自启用 HKCU Run 键(不需要管理员权限); 登录后缩进托盘直接监控
        if daemon_autostart_enabled():
            set_daemon_autostart(False)
            self.btn_daemon.configure(text=L("btn_daemon_off"))
            self.status.configure(text=L("status_daemon_off"), text_color=SUBTEXT)
            return
        try:
            set_daemon_autostart(True)
        except FileNotFoundError:
            self.append_log(L("status_daemon_missing"), "err")
            return
        self.btn_daemon.configure(text=L("btn_daemon_on"))
        self.status.configure(text=L("status_daemon_on"), text_color=SUBTEXT)

    def _refresh_all_work(self):
        self.busy = True
        try:
            watch = load_config().get("watch") or {}
            changed, missing = detect_watch_changes(watch)
            keil = load_config().get("keil_dir") or None
            roots = sorted(set(changed) | (set(watch) - set(missing)))
            self.log(L("log_auto_start", n=len(roots)))
            for root in missing:
                watch.pop(root, None)
                self.log(L("log_watch_drop", root=root))
            save_config(watch=watch)
            for root in roots:
                run_logged(log=self.log, root_dir=root, keil_dir=keil)
            self.log(L("log_auto_done"))
        finally:
            self.busy = False
            self.log("__DONE__")
        self.lbl_root.configure(text=L("lbl_root"))
        self.entry_root.configure(placeholder_text=L("ph_root"))
        self.lbl_keil.configure(text=L("lbl_keil"))
        self.entry_keil.configure(placeholder_text=L("ph_keil"))
        self.btn_pick.configure(text=L("btn_pick"))
        self.btn_pick_keil.configure(text=L("btn_pick"))
        self.go.configure(text=L("btn_start"))
        # 空闲状态栏跟随语言; 忙碌时保持当前那句不动
        cur = self.status.cget("text")
        idle = {L("status_ready"), STRINGS["zh"]["status_ready"],
                L("status_done"), STRINGS["zh"]["status_done"]}
        if cur in idle:
            self.status.configure(text=L("status_ready"))

    # ---------- 动作 ----------
    def show_help(self):
        win = ctk.CTkToplevel(self)
        win.title(L("help_title"))
        w, h = 680, 560
        # 弹窗在主窗口正中
        self.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() - w) // 2
        y = self.winfo_y() + (self.winfo_height() - h) // 3
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.attributes("-topmost", True)
        win.after(200, lambda: win.attributes("-topmost", False))
        win.grab_set()  # 模态,看完说明再回来

        box = ctk.CTkTextbox(win, corner_radius=0, font=("Microsoft YaHei UI", 13),
                             fg_color="#161B22", text_color="#D8DEE9")
        box.pack(fill="both", expand=True, padx=12, pady=12)
        box.insert("1.0", HELP_TEXTS[core._LANG])
        box.configure(state="disabled")

    def pick_dir(self):
        d = tkinter.filedialog.askdirectory(initialdir=self.path_var.get() or "/")
        if d:
            self.path_var.set(d.replace("/", "\\"))
            self.status.configure(text=L("status_dir_picked"), text_color=SUBTEXT)

    def pick_keil(self):
        d = tkinter.filedialog.askdirectory(
            title=L("lbl_keil"))
        if d:
            self.keil_var.set(d.replace("/", "\\"))
            save_config(keil_dir=self.keil_var.get())
            self.status.configure(text=L("status_keil_saved"), text_color=SUBTEXT)

    def log(self, text, tag=None):
        self.msgs.put((text, tag))

    def poll_log(self):
        if self.show_request.is_set():
            self.show_request.clear()
            self.deiconify()
            self.lift()
            self.focus_force()
        try:
            while True:
                line, tag = self.msgs.get_nowait()
                if line == "__DONE__":
                    self.busy = False
                    self.go.configure(state="normal")
                    self.btn_lang.configure(state="normal")
                    self.status.configure(text=L("status_done"), text_color=SUBTEXT)
                    continue
                self.append_log(line, tag)
        except queue.Empty:
            pass
        self.after(100, self.poll_log)

    def append_log(self, line, tag=None):
        if tag is None:  # 按行首标记自动配色
            if   line.startswith("[OK]") or line.startswith("[完]") or line.startswith("[done]"):
                tag = "ok"
            elif line.startswith("[!]"):                             tag = "warn"
            elif line.startswith("[-]"):                             tag = "err"
            elif line.startswith("[*]"):                             tag = "end"
        self.log_box.insert("end", line + "\n", tag or ())
        self.log_box.see("end")

    def start(self):
        if self.busy:
            return
        path = self.path_var.get().strip().strip('"')  # 复制来的路径常带引号
        if not path:
            self.append_log(L("err_fill"), "err")
            return
        if not Path(path).is_dir():
            self.append_log(L("err_nodir"), "err")
            return
        keil = self.keil_var.get().strip().strip('"')
        if keil:
            save_config(keil_dir=keil)
        self.busy = True
        self.go.configure(state="disabled")
        self.btn_lang.configure(state="disabled")  # 转换期间锁定语言, 日志不混语言
        self.status.configure(text=L("status_processing", path=path), text_color=ACCENT)
        threading.Thread(target=self.work, args=(path, keil), daemon=True).start()

    def work(self, path, keil):
        run_logged(log=self.log, root_dir=path, keil_dir=keil or None)
        self.log("__DONE__", None)


if __name__ == "__main__":
    if not app_single_instance_guard():
        import tkinter.messagebox
        tkinter.messagebox.showinfo(L("app_title"), L("status_already_running"))
        sys.exit(0)
    purge_stale_autostart()  # 换名前留下的自启项, 指着已删除的 exe
    try:
        App().mainloop()
    except Exception:
        # GUI 层崩了别静默退出: 现场写到 crash.log, 再弹窗告诉用户
        import traceback
        import tkinter.messagebox
        err = traceback.format_exc()
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            (CONFIG_DIR / "crash.log").write_text(err, encoding="utf-8")
        except OSError:
            pass
        try:
            tkinter.messagebox.showerror("Error", err[-2000:])
        except Exception:
            pass
