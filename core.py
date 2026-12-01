# -*- coding: utf-8 -*-
# 编排层: 扫描工程、生成编辑器配置、维护自动刷新名单。
# 界面与托盘在 main.py; 本文件不 import 任何 GUI 库, 单独跑测试时不必拉起窗口
import datetime as _dt
import ctypes
import struct
import threading
import time
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

__version__ = "0.6.0"

# ---------- 配置目录与常量 ----------
# 目录名用 ASCII: 中文路径在 OneDrive 同步、压缩打包、部分备份工具里会乱码。
# 界面显示名走 STRINGS["app_title"], 与这里无关 —— 换产品名不必搬配置。
CONFIG_DIR_NAME = "McuCodeHelper"
CONFIG_DIR = Path(os.environ.get("APPDATA") or Path.home()) / CONFIG_DIR_NAME
CONFIG_PATH = CONFIG_DIR / "config.json"
# 历代产品名对应的配置目录, 按新到旧。里面存过 Keil 安装路径和自动刷新名单,
# 读到就沿用, 首次 save_config 会把内容写到新目录(等于自动搬家)。
_LEGACY_CONFIG_PATHS = [
    (Path(os.environ.get("APPDATA") or Path.home())
     / "嵌入式转VSCode助手" / "config.json"),
    (Path(os.environ.get("APPDATA") or Path.home())
     / "Keil转VSCode助手" / "config.json"),
]

# 扫描工程时要跳过的资料/例程目录, 避免把厂家例程也转换进来
EXCLUDE_DIRS = {
    "开发资料", "资料", "文档", "例程", "官方例程", "参考例程", "示例", "例子",
    "reference", "references", "doc", "docs", "document", "documents",
    "example", "examples",
}

# ---------- 双语文案 ----------
# {x} 为 .format 占位符; 日志前缀 [OK]/[完]/[done]/[!]/[-]/[*] 由 main.py 按前缀上色, 增删会掉色
STRINGS = {
    "zh": {
        "app_title": "MCU 代码助手",
        "app_subtitle": "写代码、看代码用 VSCode,编译、下载还是用 Keil / idf.py / PIO",
        "btn_help": "使用说明", "help_title": "使用说明",
        "btn_lang": "EN",  # 按钮上显示"要切换到"的那个语言
        "lbl_root": "工程根目录", "ph_root": "包含 Keil / ESP-IDF / PlatformIO 工程的文件夹",
        "lbl_keil": "Keil 安装目录", "ph_keil": "自动检测; 找不到时点右侧选择 Keil 根目录",
        "btn_pick": "选择", "btn_start": "开始",
        "status_ready": "就绪", "status_done": "完成",
        "status_dir_picked": "已选择目录", "status_keil_saved": "已保存 Keil 目录",
        "status_processing": "正在处理 {path} ...",
        "err_fill": "[-] 先填工程根目录", "err_nodir": "[-] 目录不存在,先确认路径",
        "err_crash": "[-] 出错了: {e}",
        "log_root": "[*] 工程目录: {root}",
        "log_scanning": "[*] 正在扫描工程(自动跳过 资料/例程 等目录)...",
        "log_keil_inc": "[*] Keil 编译器头文件({mode}): {inc}",
        "log_keil_inc_missing": "[!] 没找到 Keil 编译器头文件, 标准库补全会差一些; 请在界面里选择 Keil 安装目录",
        "log_pio_ok": "[OK] {name}: PlatformIO 工程已配置(关闭 clang-tidy 误报与 clangd 冲突)",
        "log_cmake_ok": "[OK] {name}: {kind}工程(已把 build\\compile_commands.json 复制到工程根)",
        "log_copy_fail": "[!] {name}: compile_commands.json 复制失败({e}), clangd 会自己在 build\\ 下找",
        "log_cmake_not_built": "[!] {name}: {kind}工程还没编译过, 先编译一次再重跑本工具",
        "log_idf_hint": "    (settings.json/.clangd 已写好, 编译生成 compile_commands.json 后补全即生效)",
        "log_done_pio_idf": "[完] 共处理 {pio} 个 PlatformIO / {idf} 个 ESP-IDF / {cmk} 个 CMake 工程;"
                            "VSCode 打开对应工程文件夹, 编译一次后补全即生效",
        "log_multi_target": "[*] {name}: 发现 {n} 个 target({names}), 按 target 分别取参数",
        "log_cpu_guess": "[!] {name}: 未识别的 CPU 类型({raw}), 按 {cpu} 猜测, 内核相关补全可能有偏差",
        "log_inc_missing": "[!] {n} 个头文件目录不存在(如 {first}), 已原样保留; 编译能过就可忽略",
        "log_ext_clangd_missing": "[!] 没检测到 clangd 扩展, 在 VSCode 扩展市场搜索 clangd 安装后重启",
        "log_ext_cpptools_missing": "[!] 没检测到 C/C++(cpptools) 扩展, C51/PlatformIO 的补全依赖它",
        "log_no_change": "[*] 生成内容与上次一致, 且 clangd 启动晚于配置更新, 无需重启",
"log_clangd_none": "[*] 当前没有运行中的 clangd, 配置会在下次启动时生效",
"log_clangd_stale": "[OK] {n} 个 clangd 实例早于本次配置更新启动, 已自动重启(等效手动重启语言服务器)",
"log_clangd_stale_fail": "[!] clangd 自动重启未完成({e}), 请手动: Ctrl+Shift+P -> clangd: Restart language server",
        "log_settings_same": "[跳过] settings.json 内容无变化, 未改动",
        "log_keil_fallback": "[*] 注册表没找到 Keil, 从常见安装路径探测到: {inc}",
        "btn_log": "打开日志",
        "btn_clear_log": "清空日志",
        "btn_refresh": "刷新全部",
        "log_auto_start": "[*] 检测到 {n} 个已记录工程有变动, 自动刷新...",
        "log_auto_done": "[完] 自动刷新完成",
        "log_watch_drop": "[*] 记录的工程目录已不存在, 移出记录: {root}",
        "log_watch_empty": "[!] 还没有记录过工程, 先转换一次",
        "tray_open_gui": "打开主界面",
        "tray_open_logs": "打开日志",
        "tray_scan_now": "立即巡检",
        "tray_exit": "退出守护",
        "btn_daemon_on": "守护:开",
        "btn_daemon_off": "守护:关",
        "status_daemon_on": "已开启开机自启: 登录后自动进入托盘监控(不弹窗)",
        "status_daemon_off": "已关闭开机自启: 登录后不再自动运行",
        "status_daemon_missing": "[!] 没找到守护程序入口, 请确认 exe 完整",
        "status_tray_hidden": "已缩到托盘, 监控运行中; 点托盘图标可回主界面",
        "status_already_running": "助手已在运行(见任务栏托盘)",
        "log_stale_artifacts": "[*] 这个目录已没有可识别的工程, 之前生成的 compile_commands.json/.vscode 配置还留在原处(不影响任何东西), 不想要可手动删",
        "log_none_found": "[-] 没找到 .uvprojx/.uvproj/CMakeLists(ESP-IDF)/platformio.ini 工程, 什么都没动",
        "log_parse_fail": "[跳过] {name}: 解析失败({e})",
        "log_c51_mixed_1": "[!] 同时发现 {n} 个 C51 工程, 它需要不同的补全引擎, 与 ARM 冲突;",
        "log_c51_mixed_2": "    本次只处理 ARM 工程, C51 请单独选目录转换",
        "log_c51_inc": "[*] Keil C51 头文件: {inc}",
        "log_c51_inc_missing": "[!] 没找到 Keil C51 头文件(INC), 寄存器定义会缺失; 请确认装了 Keil C51 或选择其安装目录",
        "log_c51_written": "[OK] 已写入 {name}: {inc} 个头文件路径, {dfn} 个宏",
        "log_c51_ok": "[OK] {name}: C51 工程 ({n} 个源文件)",
        "log_c51_done": "[完] VSCode 打开这个目录即可; C51 用模糊解析, 跳转和基础补全可用",
        "log_proj_ok": "[OK] {name}: {n} 个源文件 ({cpu}, {compiler})",
        "log_no_sources": "[跳过] {name}: 没找到可用的 .c/.cpp 源文件",
        "log_non_utf8_1": "[!] {name}: {n} 个源文件不是 UTF-8 编码(如 {first}),",
        "log_non_utf8_2": "    clangd 会提示 invalid UTF-8; 建议用 VSCode 另存为 UTF-8 后重新转换",
        "log_cc_written": "[OK] 共 {n} 个工程 / {m} 条 -> {out}",
        "log_clangd_created": "[OK] 已补上 .clangd",
        "log_clangd_skip": "[跳过] .clangd 已存在,未改动",
        "log_settings_parse_fail": "[!] 原 settings.json 解析失败({e}), 将重建",
        "log_settings_updated": "[OK] 已更新 .vscode\\settings.json(管理项已刷新, 其他自定义项保留)",
        "log_settings_created": "[OK] 已创建 .vscode\\settings.json",
        "log_no_convert": "[-] 没有可转换的工程",
        "log_done_final": "[完] VSCode 打开这个目录就能用了, 新建工程/改路径后重跑一次",
    },
    "en": {
        "app_title": "MCU Code Helper",
        "app_subtitle": "Write and browse code in VSCode; build & flash stays in Keil / idf.py / PIO",
        "btn_help": "Help", "help_title": "Help",
        "btn_lang": "中文",
        "lbl_root": "Project folder", "ph_root": "Folder containing Keil / ESP-IDF / PlatformIO projects",
        "lbl_keil": "Keil install folder", "ph_keil": "Auto-detected; if empty, pick the Keil root folder",
        "btn_pick": "Pick", "btn_start": "Start",
        "status_ready": "Ready", "status_done": "Done",
        "status_dir_picked": "Folder selected", "status_keil_saved": "Keil folder saved",
        "status_processing": "Processing {path} ...",
        "err_fill": "[-] Pick a project folder first", "err_nodir": "[-] Folder does not exist; double-check the path",
        "err_crash": "[-] Error: {e}",
        "log_root": "[*] Project folder: {root}",
        "log_scanning": "[*] Scanning for projects (skipping docs/examples folders)...",
        "log_keil_inc": "[*] Keil compiler headers ({mode}): {inc}",
        "log_keil_inc_missing": "[!] Keil compiler headers not found; standard-library completions will be weaker. Pick the Keil install folder",
        "log_pio_ok": "[OK] {name}: PlatformIO project configured (clang-tidy false positives and clangd conflict disabled)",
        "log_cmake_ok": "[OK] {name}: {kind} project (build\\compile_commands.json copied to project root)",
        "log_copy_fail": "[!] {name}: failed to copy compile_commands.json ({e}); clangd will look inside build\\ itself",
        "log_cmake_not_built": "[!] {name}: {kind} project not built yet; build once, then run this tool again",
        "log_idf_hint": "    (settings.json/.clangd already written; completion activates once the build generates compile_commands.json)",
        "log_done_pio_idf": "[done] Processed {pio} PlatformIO / {idf} ESP-IDF / {cmk} CMake project(s);"
                            " open each folder in VSCode, completion activates after the first build",
        "log_multi_target": "[*] {name}: {n} target(s) found ({names}); arguments taken per target",
        "log_cpu_guess": "[!] {name}: unrecognized CPU type ({raw}); guessing {cpu}, core-specific completions may be off",
        "log_inc_missing": "[!] {n} include path(s) do not exist (e.g. {first}); kept as-is - ignore if the build passes",
        "log_ext_clangd_missing": "[!] clangd extension not detected; install it from the VSCode marketplace and restart",
        "log_ext_cpptools_missing": "[!] C/C++ (cpptools) extension not detected; C51/PlatformIO completion depends on it",
        "log_no_change": "[*] Content identical and clangd started after last config update; no restart needed",
"log_clangd_none": "[*] No running clangd found; config takes effect on next launch",
"log_clangd_stale": "[OK] {n} clangd instance(s) started before this config update; auto-restarted (equivalent to manual restart)",
"log_clangd_stale_fail": "[!] clangd auto-restart incomplete ({e}); do it manually: Ctrl+Shift+P -> clangd: Restart language server",
        "log_settings_same": "[skip] settings.json unchanged, not rewritten",
        "log_keil_fallback": "[*] Keil not found in registry; detected via common install paths: {inc}",
        "btn_log": "Open logs",
        "btn_clear_log": "Clear log",
        "btn_refresh": "Refresh all",
        "log_auto_start": "[*] {n} recorded project(s) changed, auto-refreshing...",
        "log_auto_done": "[done] Auto-refresh finished",
        "log_watch_drop": "[*] Recorded project folder no longer exists, removed: {root}",
        "log_watch_empty": "[!] No recorded projects yet; convert once first",
        "tray_open_gui": "Open main window",
        "tray_open_logs": "Open logs",
        "tray_scan_now": "Scan now",
        "tray_exit": "Exit guard",
        "btn_daemon_on": "Guard:On",
        "btn_daemon_off": "Guard:Off",
        "status_daemon_on": "Auto-start enabled: runs in the tray at logon (no window)",
        "status_daemon_off": "Auto-start disabled: no launch at logon",
        "status_daemon_missing": "[!] Guard entry point not found; the exe may be incomplete",
        "status_tray_hidden": "Hidden to tray, monitoring running; click the tray icon to reopen",
        "status_already_running": "Assistant is already running (check the tray)",
        "log_stale_artifacts": "[*] No recognizable project left in this folder; the previously generated compile_commands.json/.vscode configs are still there (harmless) - delete by hand if unwanted",
        "log_none_found": "[-] No .uvprojx/.uvproj/ESP-IDF/platformio.ini project found; nothing changed",
        "log_parse_fail": "[skip] {name}: parse failed ({e})",
        "log_c51_mixed_1": "[!] Found {n} C51 project(s) which need a different completion engine and conflict with ARM;",
        "log_c51_mixed_2": "    only ARM projects were processed this run; convert C51 separately",
        "log_c51_inc": "[*] Keil C51 headers: {inc}",
        "log_c51_inc_missing": "[!] Keil C51 headers (INC) not found; register definitions will be missing. Install Keil C51 or pick its folder",
        "log_c51_written": "[OK] Wrote {name}: {inc} include paths, {dfn} defines",
        "log_c51_ok": "[OK] {name}: C51 project ({n} source files)",
        "log_c51_done": "[done] Open this folder in VSCode; C51 uses fuzzy parsing, navigation and basic completion work",
        "log_proj_ok": "[OK] {name}: {n} source files ({cpu}, {compiler})",
        "log_no_sources": "[skip] {name}: no usable .c/.cpp sources",
        "log_non_utf8_1": "[!] {name}: {n} source file(s) are not UTF-8 (e.g. {first}),",
        "log_non_utf8_2": "    clangd will report invalid UTF-8; re-save them as UTF-8 in VSCode and re-run",
        "log_cc_written": "[OK] {n} project(s) / {m} entries -> {out}",
        "log_clangd_created": "[OK] .clangd created",
        "log_clangd_skip": "[skip] .clangd already exists, untouched",
        "log_settings_parse_fail": "[!] Existing settings.json failed to parse ({e}), will rebuild",
        "log_settings_updated": "[OK] .vscode\\settings.json updated (managed keys refreshed, custom keys kept)",
        "log_settings_created": "[OK] .vscode\\settings.json created",
        "log_no_convert": "[-] No convertible project",
        "log_done_final": "[done] Open this folder in VSCode and it works; re-run after creating or moving projects",
    },
}

# 界面语言, App 启动时从配置读
_LANG = "zh"


def L(key, **kw):
    text = STRINGS.get(_LANG, STRINGS["zh"]).get(key) or STRINGS["zh"].get(key, key)
    return text.format(**kw) if kw else text


def load_config():
    for p in [CONFIG_PATH] + _LEGACY_CONFIG_PATHS:
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            continue
    return {}


def save_config(**items):
    cfg = load_config()
    cfg.update(items)
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
    except Exception:
        pass  # 配置存不下来不影响主流程


def read_text_auto(p: Path):
    # 按文件头猜测编码读文本, 和 read_uvprojx 同一套逻辑
    data = p.read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="ignore")
    if data[:3] == b"\xef\xbb\xbf":
        return data[3:].decode("utf-8", errors="ignore")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("gbk", errors="ignore")


def registry_keil_root():
    # 从注册表自动找 MDK 安装目录(任意电脑通用), 不写死路径
    try:
        import winreg
        for key_path in (r"SOFTWARE\WOW6432Node\Keil\Products\MDK",
                         r"SOFTWARE\Keil\Products\MDK"):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as k:
                    return Path(winreg.QueryValueEx(k, "Path")[0])
            except OSError:
                continue
    except ImportError:
        pass
    return None


def resolve_keil_include(keil_dir):
    """返回 (编译器头文件目录, 'armclang'/'armcc')。优先 AC6(armclang),
    因为 clangd 本质就是 clang, 解析 armclang 的头文件最准; 只有 AC5 的电脑才退回 armcc。"""
    if not keil_dir:
        return None, None
    d = Path(keil_dir)
    roots = [d]
    name = d.name.lower()
    if name == "armclang":
        roots.insert(0, d.parent.parent)
    elif name == "arm":
        roots.insert(0, d.parent)
    for r in roots:
        for rel, mode in (
            (Path("ARM") / "ARMCLANG" / "include", "armclang"),
            (Path("ARMCLANG") / "include", "armclang"),
            (Path("ARM") / "ARMCC" / "include", "armcc"),
            (Path("ARM") / "ARMCC" / "INC", "armcc"),
        ):
            inc = r / rel
            if inc.is_dir():
                return str(inc).replace("\\", "/"), mode
    return None, None


def registry_c51_root():
    # Keil C51 的安装目录(与 MDK 分开安装, 单独查注册表)
    try:
        import winreg
        for key_path in (r"SOFTWARE\WOW6432Node\Keil\Products\C51",
                         r"SOFTWARE\Keil\Products\C51"):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as k:
                    return Path(winreg.QueryValueEx(k, "Path")[0])
            except OSError:
                continue
    except ImportError:
        pass
    return None


def resolve_c51_include(keil_dir=None):
    cands = []
    reg = registry_c51_root()
    if reg:
        cands.append(reg / "INC")
    if keil_dir:
        d = Path(keil_dir)
        cands += [d / "INC", d / "C51" / "INC",
                  d.parent / "C51" / "INC", d.parent.parent / "C51" / "INC"]
    for c in cands:
        if c.is_dir():
            return str(c).replace("\\", "/")
    return None


# C51 的扩展关键字 clang 不认识, 用宏把它们抹平成标准 C 声明,
# 让 cpptools 的 Tag Parser 能正确识别变量/函数
C51_DEFINES = [
    "__C51__=1",
    "sfr=volatile unsigned char",
    "sfr16=volatile unsigned int",
    "sbit=volatile unsigned char",
    "bit=unsigned char",
    "data=", "idata=", "xdata=", "pdata=", "bdata=",
    "code=const",
    "interrupt=", "using=", "reentrant=", "alien=",
    "small=", "compact=", "large=", "far=", "near=",
    "_at_=",
]

# C51 工程交给 cpptools 的模糊解析器, 不走 clangd
C51_SETTINGS = {
    "C_Cpp.intelliSenseEngine": "Tag Parser",
    "clangd.enable": False,
    "C_Cpp.codeAnalysis.clangTidy.enabled": False,
}

# PlatformIO(ESP32/Arduino) 工程: PIO 编译时会自动生成 c_cpp_properties.json,
# 这里只需写 .vscode\settings.json 关掉 clang-tidy(它不认识 xtensa 交叉编译器
# 的内置头文件, 必然误报 'stddef.h' not found)和 clangd(与 cpptools 抢活)
PIO_SETTINGS = {
    "C_Cpp.codeAnalysis.clangTidy.enabled": False,
    "clangd.enable": False,
}


def find_platformio_projects(root: Path):
    # 找包含 platformio.ini 的目录(即 PlatformIO 工程根); .pio 目录已被排除
    found = []
    for d, filenames in walk_project_dirs(root):
        if "platformio.ini" in filenames:
            found.append(Path(d))
    return sorted(found)


def find_idf_projects(root: Path):
    # ESP-IDF 工程: CMakeLists.txt 里引用 IDF_PATH/project.cmake/idf:: 组件
    # (配合 sdkconfig 存在与否只作提示, 认 CMakeLists 引用最准)
    found = []
    for d, filenames in walk_project_dirs(root):
        if "CMakeLists.txt" not in filenames or "platformio.ini" in filenames:
            continue
        try:
            cl = read_text_auto(Path(d) / "CMakeLists.txt")
        except Exception:
            continue
        if "IDF_PATH" in cl or "project.cmake" in cl or "idf::" in cl:
            found.append(Path(d))
    return sorted(found)


def setup_idf_project(pdir: Path, log):
    # ESP-IDF: idf.py(CMake+Ninja) 编译时会在 build\ 下生成 compile_commands.json,
    # 复制到工程根目录 clangd 找得更快; 没编译过就提示先 build
    setup_cmake_project(pdir, log, "ESP-IDF")


def setup_cmake_project(pdir: Path, log, kind="CMake"):
    # ESP-IDF / 通用 CMake 共用: 编译过就有 build\\compile_commands.json,
    # 复制到工程根; 没编译过就提示先 build
    bootstrap(pdir, log)
    cc_src = pdir / "build" / "compile_commands.json"
    if cc_src.is_file():
        try:
            shutil.copyfile(cc_src, pdir / "compile_commands.json")
            log(L("log_cmake_ok", name=pdir.name, kind=kind))
        except Exception as e:
            # clangd 也能按 build 目录约定自己找到, 复制失败不算失败
            log(L("log_copy_fail", name=pdir.name, e=e))
    else:
        log(L("log_cmake_not_built", name=pdir.name, kind=kind))
        log(L("log_idf_hint"))


def find_built_cmake_projects(root: Path):
    # 通用 CMake 工程(STM32CubeCLT/GCC 等): 排除 IDF/PIO, 只接已经 build 过的
    # (没 build 过的 CMakeLists 目录到处都是, 不该挨个打扰)
    idf = set(find_idf_projects(root))
    found = []
    for d, filenames in walk_project_dirs(root):
        if "CMakeLists.txt" not in filenames or "platformio.ini" in filenames:
            continue
        p = Path(d)
        if p in idf:
            continue
        if (p / "build" / "compile_commands.json").is_file():
            found.append(p)
    return sorted(found)


def write_text_atomic(p: Path, text, encoding="utf-8"):
    # 先写临时文件再替换, 写一半崩了也不会留一个损坏的 JSON
    # newline="\n" 禁用 Windows 的 \n→\r\n 翻译: 文件字节与内存字符串严格一致,
    # 否则无变化检测的哈希永远对不上
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(text, encoding=encoding, newline="\n")
    os.replace(tmp, p)


def write_c51_config(root: Path, c51_projects, inc_dir, log):
    includes, defines = [str(root), str(root / "**")], list(C51_DEFINES)
    if inc_dir:
        includes.insert(0, inc_dir)
        # Keil 机型头文件按厂家放在 INC 子目录(如 INC\Atmel\AT89X51.H), 递归纳入
        includes.insert(1, inc_dir + "/**")
    for info in c51_projects:
        includes.append(str(info["dir"]))
        includes += info["includes"]
        defines += info["defines"]
    includes = [p for p in dedup(includes) if p.endswith("**") or Path(p).is_dir()]

    cfg = {
        "configurations": [{
            "name": "C51",
            "includePath": includes,
            "defines": dedup(defines),
            "cStandard": "c11",
            "intelliSenseMode": "windows-gcc-x86",
        }],
        "version": 4,
    }
    out = root / ".vscode" / "c_cpp_properties.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(out, json.dumps(cfg, ensure_ascii=False, indent=4) + "\n")
    return out, len(includes), len(defines)


def dedup(items):
    # 按小写去重(Windows 路径不区分大小写), 保留首次出现的原写法
    seen, out = set(), []
    for x in items:
        key = str(x).lower()
        if key not in seen:
            seen.add(key)
            out.append(x)
    return out


# clang --target 认得的 ARM 内核名(小写, "+" 归一成 "plus")
KNOWN_CPUS = {
    "cortex-m0", "cortex-m0plus", "cortex-m1", "cortex-m3", "cortex-m4",
    "cortex-m7", "cortex-m23", "cortex-m33", "cortex-m35p", "cortex-m55",
    "cortex-m85", "cortex-a5", "cortex-a7", "cortex-a9", "cortex-a12",
    "cortex-a15", "cortex-a17", "cortex-r4", "cortex-r5", "cortex-r7",
    "arm7tdmi", "arm7tdmi-s", "arm920t", "arm922t", "arm926ej-s",
    "arm946e-s", "arm966e-s", "arm968e-s", "arm1026ej-s", "arm1136j-s",
}


def cpu_flag(uv_text):
    """返回 (-mcpu 参数, 是否精确识别, 原始型号字符串)。
    认不出的型号按 M4 猜并让调用方告警, 不再静默降级。"""
    m = re.search(r'CPUTYPE\("([^"]+)"\)', uv_text)
    raw = (m.group(1) if m else "").strip()
    cpu = raw.lower().replace(" ", "").replace("+", "plus")
    if cpu in KNOWN_CPUS:
        return "-mcpu=" + cpu, True, raw
    return "-mcpu=cortex-m4", False, raw


def read_uvprojx(uv: Path):
    # Keil 老工程可能是 ANSI/GBK 甚至 UTF-16, 按 BOM/试探解码, 别按 UTF-8 硬读
    # 读出来顺手把 XML 转义还原, 否则 CPUTYPE(&quot;...&quot;) 认不出 CPU 型号
    return html.unescape(read_text_auto(uv))


def walk_project_dirs(root: Path):
    # 递归遍历, 跳过资料/例程/.git/编译产物 等目录, 避免把厂家例程和生成文件扫进来
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in dirnames
            if d.lower() not in EXCLUDE_DIRS and not d.startswith(".")
            and d.lower() not in ("objects", "listings", "output", "build",
                                  "build_tmp", "dist")
        ]
        yield Path(dirpath), filenames


def find_projects(root: Path):
    found = []
    for d, filenames in walk_project_dirs(root):
        for f in filenames:
            if f.lower().endswith((".uvprojx", ".uvproj")):
                found.append(d / f)
    return sorted(found)


def scan_c_sources(base: Path):
    srcs = []
    for d, filenames in walk_project_dirs(base):
        for f in filenames:
            if Path(f).suffix.lower() in (".c", ".cpp", ".cc", ".cxx"):
                srcs.append(d / f)
    return sorted(srcs)


def _files_from_text(text, base):
    # 源文件直接取工程文件里列出的, 不再假设 user/src、cmsis 之类的目录结构
    files = []
    for fp in re.findall(r"<FilePath>(.*?)</FilePath>", text, re.S):
        raw = html.unescape(fp.strip()).replace("\\", os.sep)
        if not raw:
            continue
        p = Path(raw)
        if not p.is_absolute():
            p = base / p
        p = p.resolve()
        if p.suffix.lower() in (".c", ".cpp", ".cc", ".cxx") and p.is_file():
            files.append(p)
    return files


def parse_uvprojx(uv: Path):
    """解析 uvprojx, 每个 target 单独取宏/头文件路径/文件清单。
    bootloader+app 这类多 target 工程, 第二个 target 的配置不再丢。"""
    text = read_uvprojx(uv)
    base = uv.parent
    is_c51 = ("<Target51>" in text or "<C51>" in text) and "<TargetArmAds>" not in text

    targets = []
    for m in re.finditer(r"<Target>(.*?)</Target>", text, re.S):
        block = m.group(1)
        nm = re.search(r"<TargetName>(.*?)</TargetName>", block)
        tname = html.unescape(nm.group(1).strip()) if nm else ""
        # 宏和头文件路径取 C 编译器(Cads)那组, 防止拿到汇编器(Aads)的
        m_cads = re.search(r"<Cads>(.*?)</Cads>", block, re.S)
        scope = m_cads.group(1) if m_cads else block
        m_def = re.search(r"<Define>(.*?)</Define>", scope) or re.search(r"<Define>(.*?)</Define>", block)
        m_inc = re.search(r"<IncludePath>(.+?)</IncludePath>", scope) or re.search(r"<IncludePath>(.+?)</IncludePath>", block)
        defines = [d.strip() for d in (m_def.group(1).split(",") if m_def else []) if d.strip()]
        includes = []
        if m_inc:
            for p in m_inc.group(1).split(";"):
                p = p.strip()
                if p:
                    includes.append(str((base / p).resolve()).replace("\\", "/"))
        cpu, exact, raw = cpu_flag(block)
        files = _files_from_text(block, base)
        if not (files or defines or includes):
            continue  # 空壳 target(没文件没配置), 跳过
        targets.append({
            "name": tname, "cpu": cpu, "cpu_exact": exact, "cpu_raw": raw,
            "defines": dedup(defines), "includes": dedup(includes),
            "files": sorted(set(files)),
            "ac6": bool(re.search(r"<uAC6>\s*1\s*</uAC6>", block)),
        })

    if not targets:
        # 结构异常的老工程: 整个文件按单 target 兜底解析
        m_def = re.search(r"<Define>(.*?)</Define>", text)
        m_inc = re.search(r"<IncludePath>(.+?)</IncludePath>", text)
        defines = [d.strip() for d in (m_def.group(1).split(",") if m_def else []) if d.strip()]
        includes = []
        if m_inc:
            for p in m_inc.group(1).split(";"):
                p = p.strip()
                if p:
                    includes.append(str((base / p).resolve()).replace("\\", "/"))
        cpu, exact, raw = cpu_flag(text)
        targets = [{"name": "", "cpu": cpu, "cpu_exact": exact, "cpu_raw": raw,
                    "defines": dedup(defines), "includes": dedup(includes),
                    "files": sorted(set(_files_from_text(text, base))),
                    "ac6": bool(re.search(r"<uAC6>\s*1\s*</uAC6>", text))}]

    return {"dir": base, "c51": is_c51, "targets": targets}


def flatten_targets(info):
    """把多 target 压平成一组并集(C51/统计用); ARM 编译按 target 分别走。"""
    tgts = info["targets"]
    return {
        "dir": info["dir"],
        "cpu": tgts[0]["cpu"],
        "defines": dedup([d for t in tgts for d in t["defines"]]),
        "includes": dedup([i for t in tgts for i in t["includes"]]),
        "files": sorted({f for t in tgts for f in t["files"]}),
        "ac6": any(t["ac6"] for t in tgts),
    }


def build_entries(tgt, base, files, include_sys, mode, use_armclang):
    # clangd 自带 clang, 能吃 armclang 的 --target 参数, 不需要真的调 Keil 编译器
    # -isystem 借 MDK 的 C 库头(string.h/stdio.h...): 裸金属目标没有 sysroot
    entries = []
    for src in files:
        cpp = src.suffix.lower() != ".c"
        args = ["clang", "--target=arm-arm-none-eabi", tgt["cpu"],
                "-xc++" if cpp else "-xc",
                "-std=c++14" if cpp else "-std=c99",
                "-Wall"]
        if use_armclang:
            args.append("-D__ARMCC_VERSION=6190000")
        else:
            args += ["-D__CC_ARM", "-D__ARMCC_VERSION=5060750"]
        if include_sys:
            args += ["-isystem", include_sys]
        args += ["-D" + d for d in tgt["defines"]]
        args += ["-I" + p for p in tgt["includes"]]
        args += ["-c", str(src).replace("\\", "/")]
        entries.append({
            "directory": str(base).replace("\\", "/"),
            "arguments": args,
            "file": str(src).replace("\\", "/"),
        })
    return entries


def load_jsonc(text: str):
    # VS Code 的 settings.json 允许 // 和 /* */ 注释, 标准 json 读不了
    # 这里手动去掉注释(跳过字符串里的 //), 再去掉尾逗号
    out, i, n = [], 0, len(text)
    in_str, esc = False, False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] not in "\r\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    cleaned = re.sub(r",(\s*[}\]])", r"\1", "".join(out))
    return json.loads(cleaned) if cleaned.strip() else {}


# 本工具强制写入的键, 其余自定义项(CMake路径等)原样保留
# autoGuessEncoding: Keil 工程常见 GBK/UTF-8 混杂(如 lvgl.c 是 UTF-8 其余 GBK),
# 按文件猜测编码两边都能正常显示, 猜不出时回落到 files.encoding
MANAGED_SETTINGS = {
    "C_Cpp.intelliSenseEngine": "disabled",
    "clangd.enable": True,
    "clangd.arguments": ["--background-index", "--header-insertion=never"],
    "files.autoGuessEncoding": True,
}


# 注册表认不到时按常见安装位置兜底探测 Keil
COMMON_KEIL_PATHS = [
    Path("C:/Keil_v5"), Path("D:/Keil_v5"), Path("E:/Keil_v5"),
    Path("C:/Program Files (x86)/Keil_v5"), Path("C:/Program Files/Keil_v5"),
    Path("C:/Program Files/ARM/Keil_v5"), Path.home() / "Keil_v5",
]


def bootstrap(root: Path, log, managed=None, write_clangd=True):
    """写编辑器配置: .clangd 与 .vscode\\settings.json。
    managed 是受管键集合(默认 clangd/cpptools 那套, PIO 传自己的);
    write_clangd=False 只写 settings(C51 用 cpptools Tag Parser, 不需要 .clangd)。
    已有的 .clangd 和用户自定义键都保留。"""
    # .clangd 里有编译参数, 已有就不动, 免得覆盖用户手改的 CompileFlags
    conf = root / ".clangd"
    if not write_clangd:
        pass  # C51 用 cpptools Tag Parser, 不需要 clangd 配置
    elif conf.exists():
        log(L("log_clangd_skip"))
    else:
        write_text_atomic(conf,
                          "Diagnostics:\n  UnusedIncludes: None\n  MissingIncludes: None\n")
        log(L("log_clangd_created"))

    vs = root / ".vscode" / "settings.json"
    existed = vs.exists()
    cfg = {}
    old_text = None
    if existed:
        old_text = vs.read_text(encoding="utf-8-sig")
        try:
            cfg = load_jsonc(old_text)
            if not isinstance(cfg, dict):
                raise ValueError("root is not an object")
        except Exception as e:
            log(L("log_settings_parse_fail", e=e))
            cfg = {}
    cfg.update(managed or MANAGED_SETTINGS)
    new_text = json.dumps(cfg, ensure_ascii=False, indent=2) + "\n"
    vs.parent.mkdir(parents=True, exist_ok=True)
    if existed and old_text == new_text:
        log(L("log_settings_same"))  # 内容没变就不动文件, clangd 不必重新加载
        return
    if existed:
        try:
            shutil.copyfile(vs, vs.with_suffix(".json.bak"))  # 改写前留一份, 可回退
        except OSError:
            pass
    write_text_atomic(vs, new_text)
    if existed:
        log(L("log_settings_updated"))
    else:
        log(L("log_settings_created"))


def record_watch(root: Path):
    """把工程根和其中每个 uvprojx 的哈希记进配置。
    Keil 里加文件/改路径/挪位置都会动 uvprojx, 哈希一变就能被发现。"""
    try:
        root = Path(root).resolve()  # 统一绝对路径: 同一目录存成短路径/长路径两条会互相打架
        hashes = {}
        for uv in find_projects(root):
            try:
                key = uv.name + ":" + str(uv.parent)
                hashes[key] = hashlib.sha256(uv.read_bytes()).hexdigest()
            except OSError:
                pass
        watch = load_config().get("watch") or {}
        if isinstance(watch, dict):
            for old in [k for k in watch if k != str(root)]:
                try:
                    if Path(old).resolve() == root:
                        watch.pop(old, None)  # 同一目录的旧写法(8.3 短路径等), 换成当前这条
                except OSError:
                    pass
            watch[str(root)] = hashes
            save_config(watch=watch)
    except Exception:
        pass  # 记录失败不影响主流程


def detect_watch_changes(watch):
    """对比记录的 uvprojx 哈希, 返回 (有变动的root列表, 已失效的root列表)。"""
    changed, missing = [], []
    for root, hashes in (watch or {}).items():
        rp = Path(root)
        if not rp.is_dir():
            missing.append(root)
            continue
        cur = {}
        try:
            for uv in find_projects(rp):
                try:
                    key = uv.name + ":" + str(uv.parent)
                    cur[key] = hashlib.sha256(uv.read_bytes()).hexdigest()
                except OSError:
                    pass
        except OSError:
            missing.append(root)
            continue
        if cur != hashes:
            changed.append(root)
    return changed, missing


def run_logged(log, root_dir, keil_dir=None):
    """run_init + 整轮日志落到配置目录: 同事机器上出问题, 把 last_run.log 发来就能诊断"""
    lines = [f"# {CONFIG_DIR_NAME} v{__version__}",
             f"# {_dt.datetime.now():%Y-%m-%d %H:%M:%S}  lang={_LANG}",
             f"# root: {root_dir}"]

    def tee(text, tag=None):
        if text != "__DONE__":
            lines.append(text)
        log(text, tag)

    try:
        run_init(log=tee, root_dir=root_dir, keil_dir=keil_dir)
        log("", None)
    except Exception as e:
        log(L("err_crash", e=e), "err")
        lines.append(L("err_crash", e=e))
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        (CONFIG_DIR / "last_run.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass  # 日志存不下来不影响主流程
    try:
        record_watch(Path(root_dir).resolve())  # 记入自动刷新名单
    except Exception:
        pass


def check_vscode_extensions(need_clangd, need_cpptools, log):
    # 检测用户装没装对应扩展, 没装就提前说, 免得"转换成功但补全不动"排查半天
    ext_root = Path.home() / ".vscode" / "extensions"
    if not ext_root.is_dir():
        return  # 没装 VSCode 或便携版, 乱提示没意义
    try:
        names = [d.name.lower() for d in ext_root.iterdir() if d.is_dir()]
    except OSError:
        return
    if need_clangd and not any(n.startswith("llvm-vs-code-extensions.vscode-clangd") for n in names):
        log(L("log_ext_clangd_missing"))
    if need_cpptools and not any(n.startswith("ms-vscode.cpptools") for n in names):
        log(L("log_ext_cpptools_missing"))


def _clangd_procs():
    """枚举 clangd.exe 进程, 返回 [{pid, created(datetime,本地), cmd}]。
    枚举失败返回 None(状态未知, 调用方退回旧行为)。"""
    try:
        import subprocess
        import datetime as _dt
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process -Filter \"Name='clangd.exe'\" | "
             "Select-Object ProcessId,CreationDate,CommandLine | ConvertTo-Json -Compress"],
            capture_output=True, text=True, timeout=25)
        data = json.loads(r.stdout or "[]")
        if isinstance(data, dict):
            data = [data]
        procs = []
        for p in data or []:
            d = str(p.get("CreationDate", ""))
            try:    # CIM 时间: 20261123103118.123456+480
                created = _dt.datetime.strptime(d.split(".")[0].split("+")[0],
                                                "%Y%m%d%H%M%S")
            except ValueError:
                continue
            procs.append({"pid": p.get("ProcessId"), "created": created,
                          "cmd": str(p.get("CommandLine", ""))})
        return procs
    except Exception:
        return None


def _restart_stale_clangd(out: Path, same: bool, log):
    """写完 compile_commands.json 后调用。
    clangd 只在启动时读一次配置; 早于本次写入启动的实例必须重启。
    杀掉旧实例, VSCode clangd 扩展会自动重启它们(等效手动 Restart language server)。"""
    procs = _clangd_procs()
    if procs is None:
        if same:
            log(L("log_no_change"))     # 枚举失败, 退回旧行为
        return
    if not procs:
        log(L("log_clangd_none"))
        return
    mtime = out.stat().st_mtime
    stale = [p for p in procs if p["created"] is not None
             and p["created"].timestamp() < mtime]
    if not stale:
        if same:
            log(L("log_no_change"))     # clangd 全部晚于配置更新, 真的不用重启
        return
    import subprocess
    killed, fail = 0, None
    for p in stale:
        try:
            r = subprocess.run(["taskkill", "/PID", str(p["pid"]), "/F"],
                               capture_output=True, timeout=15)
            if r.returncode == 0:
                killed += 1
            else:
                fail = "taskkill 返回 %d" % r.returncode
        except Exception as e:
            fail = str(e)
    if killed:
        log(L("log_clangd_stale", n=killed))
    else:
        log(L("log_clangd_stale_fail", e=fail or "未知原因"))


def run_init(log, root_dir, keil_dir=None):
    """扫描 root_dir 下的工程, 往各工程目录写 compile_commands.json /
    .clangd / .vscode\\settings.json。旧的生成物不清理, 工程消失时只提示。
    自动刷新名单由 run_logged 维护, 本函数不碰。"""
    root = Path(root_dir).resolve()
    log(L("log_root", root=root))

    log(L("log_scanning"))
    projects = find_projects(root)
    pio_projects = find_platformio_projects(root)
    idf_projects = find_idf_projects(root)
    cmake_projects = find_built_cmake_projects(root)

    # ---------- PlatformIO(ESP32/Arduino) 工程: 只补编辑器配置 ----------
    for pdir in pio_projects:
        bootstrap(pdir, log, PIO_SETTINGS, write_clangd=False)
        log(L("log_pio_ok", name=pdir.name))

    # ---------- ESP-IDF 工程: 编译后复制 compile_commands.json, 走 clangd ----------
    for pdir in idf_projects:
        setup_idf_project(pdir, log)

    # ---------- 通用 CMake 工程(STM32CubeCLT/GCC 等): build 过的直接接 ----------
    for pdir in cmake_projects:
        setup_cmake_project(pdir, log, "CMake")

    if not projects:
        if pio_projects or idf_projects or cmake_projects:
            log(L("log_done_pio_idf", pio=len(pio_projects), idf=len(idf_projects),
                  cmk=len(cmake_projects)))
        else:
            log(L("log_none_found"))
            # 工程删光了但旧的生成物还在: 提示一句, 不动手替用户删
            if (root / "compile_commands.json").is_file():
                log(L("log_stale_artifacts"))
        return

    seen, parsed = set(), []
    for uv in projects:
        if uv.parent in seen:
            continue
        seen.add(uv.parent)
        try:
            info = parse_uvprojx(uv)
        except Exception as e:
            log(L("log_parse_fail", name=uv.name, e=e))
            continue
        info["uv"] = uv
        parsed.append(info)

    arms = [i for i in parsed if not i["c51"]]
    c51s = [i for i in parsed if i["c51"]]

    # ---------- 扩展自检: 对应的工程类型在, 对应的扩展没装就提前说 ----------
    check_vscode_extensions(
        need_clangd=bool(arms or idf_projects or cmake_projects),
        need_cpptools=bool(c51s or pio_projects), log=log)

    # ---------- 纯 C51: 用 cpptools 的模糊解析器 ----------
    if not arms and c51s:
        inc = resolve_c51_include(keil_dir)
        if inc:
            log(L("log_c51_inc", inc=inc))
        else:
            log(L("log_c51_inc_missing"))

        c51_flat = [dict(flatten_targets(i), uv=i["uv"]) for i in c51s]
        out, n_inc, n_def = write_c51_config(root, c51_flat, inc, log)
        bootstrap(root, log, C51_SETTINGS, write_clangd=False)
        for info in c51s:
            log(L("log_c51_ok", name=info["uv"].stem,
                  n=len(flatten_targets(info)["files"])))
        log(L("log_c51_written", name=out.name, inc=n_inc, dfn=n_def))
        log(L("log_c51_done"))
        return

    if arms and c51s:
        log(L("log_c51_mixed_1", n=len(c51s)))
        log(L("log_c51_mixed_2"))

    # ---------- ARM: clangd ----------
    include_sys, mode = resolve_keil_include(keil_dir)
    if not include_sys:
        # 注册表和用户指定都没成, 试一遍常见安装路径
        for cand in COMMON_KEIL_PATHS:
            include_sys, mode = resolve_keil_include(str(cand))
            if include_sys:
                log(L("log_keil_fallback", inc=include_sys))
                break
    if include_sys:
        log(L("log_keil_inc", mode=mode, inc=include_sys))
    else:
        log(L("log_keil_inc_missing"))

    all_entries = []
    converted = 0
    for info in arms:
        uv = info["uv"]
        base = info["dir"]
        # 所有 target 都没列文件的老工程, 兜底扫一遍目录
        if not any(t["files"] for t in info["targets"]):
            info["targets"][0]["files"] = scan_c_sources(base)

        for t in info["targets"]:
            if not t["cpu_exact"]:
                log(L("log_cpu_guess", name=uv.stem, raw=t["cpu_raw"] or "-", cpu=t["cpu"]))
        all_inc = dedup([i for t in info["targets"] for i in t["includes"]])
        missing = [p for p in all_inc if not Path(p).is_dir()]
        if missing:
            log(L("log_inc_missing", n=len(missing), first=Path(missing[0]).name))
        if len(info["targets"]) > 1:
            log(L("log_multi_target", name=uv.stem, n=len(info["targets"]),
                  names=", ".join(t["name"] for t in info["targets"] if t["name"])))

        # 同一个源文件在 compile_commands 里只能有一条(多 target 共用文件时
        # 留第一个 target 的参数, clangd 才不会来回切换解析结果)
        use_armclang = mode == "armclang" or any(t["ac6"] for t in info["targets"])
        compiler = "AC6/armclang" if use_armclang else "AC5/armcc"
        seen_files, proj_entries = set(), []
        for t in info["targets"]:
            t_files = [f for f in t["files"] if f not in seen_files]
            seen_files.update(t_files)
            proj_entries += build_entries(t, base, t_files, include_sys, mode, use_armclang)

        if not proj_entries:
            log(L("log_no_sources", name=uv.stem))
            continue
        all_entries += proj_entries
        converted += 1
        log(L("log_proj_ok", name=uv.stem, n=len(proj_entries), cpu=info["targets"][0]["cpu"],
              compiler=compiler))

        # clangd 只认 UTF-8, GBK 中文注释/字符串会报 invalid UTF-8
        bad = []
        for e in proj_entries:
            p = Path(e["file"])
            if not p.is_file():
                continue
            try:
                p.read_bytes()[:65536].decode("utf-8")
            except UnicodeDecodeError:
                bad.append(p)
            except OSError:
                pass
        if bad:
            log(L("log_non_utf8_1", name=uv.stem, n=len(bad), first=bad[0].name))
            log(L("log_non_utf8_2"))

    if not all_entries:
        log(L("log_no_convert"))
        return

    out = root / "compile_commands.json"
    payload = json.dumps(all_entries, indent=2, ensure_ascii=False)
    same = False
    # 内容没变时记录 same, 交给 _restart_stale_clangd 做事实判断:
    # 只有 clangd 启动晚于本次写入, 才真的不用重启
    if out.is_file():
        try:
            same = hashlib.sha256(out.read_bytes()).hexdigest() == \
                hashlib.sha256(payload.encode("utf-8")).hexdigest()
        except OSError:
            same = False
    write_text_atomic(out, payload)
    log(L("log_cc_written", n=converted, m=len(all_entries), out=out))
    _restart_stale_clangd(out, same, log)

    bootstrap(root, log)
    log(L("log_done_final"))


# ---------- 单实例与自启 ----------
_MUTEX_NAME = "McuCodeHelper.SingleInstance"
_mutex_handle = None


def app_single_instance_guard():
    """界面进程防重复打开; 已有实例时返回 False。"""
    global _mutex_handle
    import ctypes
    _mutex_handle = ctypes.windll.kernel32.CreateMutexW(None, False, _MUTEX_NAME)
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "McuCodeHelper"
# 历代产品名写进 Run 键的值名; 换名后旧值还指着已删除的 exe, 开机会弹一次找不到文件的错
_LEGACY_RUN_VALUES = ("嵌入式转VSCode助手守护", "Keil转VSCode助手守护")


def daemon_autostart_enabled():
    # 查 HKCU 的 Run 键, 不需要管理员权限
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH) as k:
            winreg.QueryValueEx(k, RUN_VALUE_NAME)
        return True
    except OSError:
        return False


def set_daemon_autostart(enable):
    """开机自启: 登录后直接缩进托盘(用 --tray 标记这种启动方式,
    双击 exe 永远弹出主界面, 两者不混淆)。"""
    import winreg
    if enable:
        if getattr(sys, "frozen", False):
            cmd = '"' + sys.executable + '" --tray'
        else:
            cmd = ('"' + sys.executable + '" "' +
                   str(Path(__file__).with_name("main.py")) + '" --tray')
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0,
                            winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, RUN_VALUE_NAME, 0, winreg.REG_SZ, cmd)
    else:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0,
                                winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, RUN_VALUE_NAME)
        except FileNotFoundError:
            pass


def purge_stale_autostart():
    """清掉历代产品名留在 Run 键里的残留值。
    只在它指向的 exe 已经不在了才删: 旧版本还在用的机器不该被顺手关掉自启。"""
    try:
        import winreg
    except ImportError:
        return
    for name in _LEGACY_RUN_VALUES:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH) as k:
                cmd, _ = winreg.QueryValueEx(k, name)
        except OSError:
            continue
        m = re.match(r'^\s*"([^"]+)"|^\s*([^\s"]+)', str(cmd))
        target = (m.group(1) or m.group(2)) if m else ""
        if target and Path(target).exists():
            continue  # 旧 exe 还在, 说明用户仍在用旧版本
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0,
                                winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, name)
        except OSError:
            pass


class UvprojxWatcher:
    """ReadDirectoryChangesW 事件驱动监控: 每个被盯目录一个线程, 阻塞在
    内核调用上等待文件事件(零 CPU), *.uvprojx 一有写入/改名立刻置醒标志。
    监控目录集合可随记录的工程动态重建。"""

    _NOTIFY = 0x001 | 0x002 | 0x010 | 0x040  # FILE_NAME|DIR_NAME|LAST_WRITE|SIZE
    _GENERIC_READ = 0x80000000
    _FILE_SHARE_ALL = 0x1 | 0x2 | 0x4
    _OPEN_EXISTING = 3
    _FLAG_BACKUP_SEMANTICS = 0x02000000

    def __init__(self):
        self.wake = threading.Event()
        self._stop = threading.Event()
        self._threads = []
        self._dirs = frozenset()

    def update_dirs(self, dirs):
        dirs = frozenset(dirs)
        if dirs == self._dirs:
            return
        self._stop.set()
        for th in self._threads:
            th.join(timeout=2)
        self._stop.clear()
        self._threads = []
        for d in sorted(dirs):
            th = threading.Thread(target=self._watch_loop, args=(Path(d),), daemon=True)
            th.start()
            self._threads.append(th)
        self._dirs = dirs

    def stop(self):
        self._stop.set()

    def _watch_loop(self, d):
        k32 = ctypes.windll.kernel32
        k32.CreateFileW.restype = wintypes.HANDLE
        handle = k32.CreateFileW(str(d), self._GENERIC_READ, self._FILE_SHARE_ALL,
                                 None, self._OPEN_EXISTING,
                                 self._FLAG_BACKUP_SEMANTICS, None)
        if handle in (0, -1, wintypes.HANDLE(-1).value):
            return  # 目录打不开(被删/权限), 兜底轮询会接管
        buf = ctypes.create_string_buffer(64 * 1024)
        try:
            k32.ReadDirectoryChangesW.restype = wintypes.BOOL
            while not self._stop.is_set():
                nbytes = wintypes.DWORD(0)
                ok = k32.ReadDirectoryChangesW(handle, buf, ctypes.sizeof(buf), 0,
                                               self._NOTIFY, ctypes.byref(nbytes),
                                               None, None)
                if self._stop.is_set():
                    break
                if not ok:
                    break  # 目录被删/句柄失效: 线程退出, 10分钟兜底比对接管, 绝不热循环空转
                if nbytes.value and self._has_uvprojx(buf, nbytes.value):
                    self.wake.set()
        finally:
            k32.CloseHandle(handle)

    @staticmethod
    def _has_uvprojx(buf, nbytes):
        # FILE_NOTIFY_INFORMATION 链表: [NextEntryOffset][Action][NameLen][Name(WCHAR)]
        offset = 0
        raw = buf.raw
        while offset + 12 <= nbytes:
            next_off, _action, name_len = struct.unpack_from("<III", raw, offset)
            name = raw[offset + 12: offset + 12 + name_len].decode("utf-16-le",
                                                                   errors="ignore")
            if name.lower().endswith((".uvprojx", ".uvproj")):
                return True
            if next_off == 0:
                break
            offset += next_off
        return False
