# 自测脚本: 全程用临时目录, 不读写真实用户配置。直接 py 运行, 退出码 0 = 全过。
# 依赖本机环境的用例(真实工程、Keil 头文件)找不到就跳过, 保证在别人的机器上跑不会误报失败。
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core
import main

# Windows 控制台默认 cp1252/cp936, 直接打印中文用例名会抛 UnicodeEncodeError
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass

# Keil 安装目录: 环境变量 KEIL_ROOT 优先, 其次注册表 / 常见路径探测。
# 都找不到就留空 —— 生成的命令不带 -isystem, 宏 / CPU / 文件清单等逻辑照样验证得了。
KEIL_DIR = os.environ.get("KEIL_ROOT") or core.registry_keil_root() or None
# CI 上没有真正可用的桌面会话, 托盘/窗口相关用例设 SKIP_GUI_TESTS=1 跳过
SKIP_GUI = os.environ.get("SKIP_GUI_TESTS") == "1"

# 配置目录改指临时目录: 真实配置里的自动刷新名单不能被测试写脏
import tempfile as _td_cfg
_cfg_tmp = Path(_td_cfg.mkdtemp())
core.CONFIG_DIR = _cfg_tmp
core.CONFIG_PATH = _cfg_tmp / "config.json"
core._LEGACY_CONFIG_PATH = _cfg_tmp / "legacy.json"
main.CONFIG_DIR = _cfg_tmp  # 测试断言用

results = []

# ---------- 测试1: 多 target 解析 ----------
# resolve(): 名单里存的是绝对长路径, 断言用同一种写法, 免得 8.3 短路径(TEMP 常见)对不上
tmp = Path(tempfile.mkdtemp()).resolve()
UV = """<?xml version="1.0" encoding="UTF-8"?>
<Project>
  <Targets>
    <Target>
      <TargetName>bootloader</TargetName>
      <TargetOption><TargetArmAds><Cads><VariousControls>
        <Define>BOOT=1</Define>
        <IncludePath>..\\inc_boot</IncludePath>
      </VariousControls></Cads>
      <Cpu>CPUTYPE("Cortex-M4")</Cpu>
      <uAC6>1</uAC6></TargetArmAds></TargetOption>
      <Groups><Group><Files>
        <File><FileName>a.c</FileName><FilePath>..\\src\\a.c</FilePath></File>
        <File><FileName>common.c</FileName><FilePath>..\\src\\common.c</FilePath></File>
      </Files></Group></Groups>
    </Target>
    <Target>
      <TargetName>app</TargetName>
      <TargetOption><TargetArmAds><Cads><VariousControls>
        <Define>BOOT=0,APP=1</Define>
        <IncludePath>..\\inc_app</IncludePath>
      </VariousControls></Cads>
      <Cpu>CPUTYPE("Cortex-M7")</Cpu>
      <uAC6>1</uAC6></TargetArmAds></TargetOption>
      <Groups><Group><Files>
        <File><FileName>common.c</FileName><FilePath>..\\src\\common.c</FilePath></File>
        <File><FileName>b.c</FileName><FilePath>..\\src\\b.c</FilePath></File>
      </Files></Group></Groups>
    </Target>
  </Targets>
</Project>
"""
(tmp / "proj").mkdir()
(tmp / "proj" / "test.uvprojx").write_text(UV, encoding="utf-8")
(tmp / "src").mkdir(); (tmp / "inc_boot").mkdir(); (tmp / "inc_app").mkdir()
for f in ("a.c", "b.c", "common.c"):
    (tmp / "src" / f).write_text("int x;\n", encoding="utf-8")

info = core.parse_uvprojx(tmp / "proj" / "test.uvprojx")
assert not info["c51"]
assert len(info["targets"]) == 2, f"期望2个target, 实得{len(info['targets'])}"
boot, app = info["targets"]
assert boot["defines"] == ["BOOT=1"] and app["defines"] == ["BOOT=0", "APP=1"]
assert boot["cpu"] == "-mcpu=cortex-m4" and app["cpu"] == "-mcpu=cortex-m7"
assert boot["cpu_exact"] and app["cpu_exact"]
assert "common.c" in [Path(f).name for f in boot["files"]]
results.append(("多target解析: 2个target, 各自宏/CPU/文件正确", True))

# ---------- 测试2: run_init 全流程(多target + 去重 + 日志) ----------
buf = []
core.run_init(log=lambda t, tag=None: buf.append(t), root_dir=str(tmp),
              keil_dir=KEIL_DIR)
cc = json.loads((tmp / "compile_commands.json").read_text(encoding="utf-8"))
files = [Path(e["file"]).name for e in cc]
assert len(files) == 3, f"期望3条(去重后), 实得{len(files)}: {files}"
# common.c 只留第一个 target(bootloader)的参数
common_entry = next(e for e in cc if Path(e["file"]).name == "common.c")
assert "BOOT=1" in [d[2:] for d in common_entry["arguments"] if d.startswith("-D")], common_entry["arguments"]
assert "-mcpu=cortex-m4" in common_entry["arguments"]
assert any("-mcpu=cortex-m7" in e["arguments"] for e in cc), "app target 的 M7 参数丢失"
log_text = "\n".join(buf)
assert "2 个 target" in log_text or "2 target(s)" in log_text, log_text
results.append(("多target构建: 3条entry, common.c取首个target参数, M7参数保留", True))

# ---------- 测试3: CPU 猜测告警 ----------
tmp2 = Path(tempfile.mkdtemp())
uv2 = UV.replace('CPUTYPE("Cortex-M4")', 'CPUTYPE("SomeWeirdCore")').replace(
    '<File><FileName>b.c</FileName><FilePath>..\\src\\b.c</FilePath></File>', '')
(tmp2 / "proj").mkdir()
(tmp2 / "proj" / "weird.uvprojx").write_text(uv2, encoding="utf-8")
(tmp2 / "src").mkdir(); (tmp2 / "inc_boot").mkdir(); (tmp2 / "inc_app").mkdir()
for f in ("a.c", "common.c"):
    (tmp2 / "src" / f).write_text("int x;\n", encoding="utf-8")
buf2 = []
core.run_init(log=lambda t, tag=None: buf2.append(t), root_dir=str(tmp2), keil_dir=KEIL_DIR)
t2 = "\n".join(buf2)
assert ("SomeWeirdCore" in t2) and ("-mcpu=cortex-m4" in json.dumps(json.loads((tmp2/"compile_commands.json").read_text(encoding="utf-8"))[0]["arguments"]))
results.append(("CPU猜测告警: 未知型号提示 + M4兜底", True))

# ---------- 测试4: settings.json 备份 + 原子写 + 无变化跳过 ----------
buf4 = []
core.run_init(log=lambda t, tag=None: buf4.append(t), root_dir=str(tmp), keil_dir=KEIL_DIR)
t4 = "\n".join(buf4)
assert "settings.json 内容无变化" in t4 or "settings.json unchanged" in t4, "第二次运行未识别无变化: " + t4
# 用户改了 settings.json(带注释, 规范化后必然与原文不同): 旧内容应备份为 .bak, 自定义键保留
vs_path = tmp / ".vscode" / "settings.json"
custom = "/* user tweaks */\n" + \
    vs_path.read_text(encoding="utf-8-sig").rstrip("}\n") + ',\n  "my.custom.key": 1\n}\n'
vs_path.write_text(custom, encoding="utf-8")
core.run_init(log=lambda t, tag=None: None, root_dir=str(tmp), keil_dir=KEIL_DIR)
assert (tmp / ".vscode" / "settings.json.bak").exists(), "settings.json.bak 未生成"
after = json.loads(vs_path.read_text(encoding="utf-8-sig"))
assert after.get("my.custom.key") == 1, "自定义键丢失"
assert after.get("files.autoGuessEncoding") is True, "管理键未刷新"
assert not list(tmp.glob("**/*.tmp")), "残留 .tmp 文件"
results.append(("settings.json: 无变化跳过 + 改动前备份 + 自定义键保留", True))

# ---------- 测试5: 真实工程回归(可选, 本机没有就跳过) ----------
# 用自己的工程跑: KEIL_REAL_PROJECTS="D:\proj_a;D:\proj_b" (引号内用 ";" 分隔)
# 想顺带校验条数: KEIL_REAL_EXPECT="proj_a=120;proj_b=45", 不设就只校验非空
REAL = [p.strip() for p in os.environ.get("KEIL_REAL_PROJECTS", "").split(";") if p.strip()]
REAL = [p for p in REAL if Path(p).is_dir()]
_expect = {}
for _item in os.environ.get("KEIL_REAL_EXPECT", "").split(";"):
    _k, _, _v = _item.partition("=")
    if _k.strip() and _v.strip().isdigit():
        _expect[_k.strip()] = int(_v.strip())
if not REAL:
    results.append(("真实工程回归: 跳过(本机未找到, 可用 KEIL_REAL_PROJECTS 指定)", True))
for root in REAL:
    buf3 = []
    core.run_init(log=lambda t, tag=None: buf3.append(t), root_dir=root, keil_dir=KEIL_DIR)
    cc = json.loads((Path(root) / "compile_commands.json").read_text(encoding="utf-8"))
    name = Path(root).name
    n = len(cc)
    if name in _expect:
        ok, note = n == _expect[name], f"期望{_expect[name]}"
    else:
        ok, note = n > 0, "外部工程, 仅校验非空"   # 环境变量传入的工程不知道条数
    cmsis_ok = any("cmsis/core" in i for i in cc[0]["arguments"]
                   if i.startswith("-I")) if cc else False
    results.append((f"{name}: {n}条({note}) + cmsis/core={cmsis_ok}", ok))

# ---------- 测试6: 无变化检测(幂等) ----------
# 用测试1的 fixture: 前面已跑过两轮, 再跑一次输出必须逐字节不变。
# 有 clangd 在运行时日志给"与上次一致", 没有时给"没有运行中的 clangd" —— 两者都说明走了 no-change 分支
cc_path = tmp / "compile_commands.json"
before = hashlib.sha256(cc_path.read_bytes()).hexdigest()
buf6 = []
core.run_init(log=lambda t, tag=None: buf6.append(t), root_dir=str(tmp), keil_dir=KEIL_DIR)
t6 = "\n".join(buf6)
after = hashlib.sha256(cc_path.read_bytes()).hexdigest()
assert before == after, "重跑后 compile_commands.json 内容变了, 不幂等"
assert ("与上次一致" in t6 or "identical" in t6.lower()
        or "没有运行中的 clangd" in t6 or "No running clangd" in t6), \
    "未进入 no-change 分支: " + t6
results.append(("compile_commands 幂等 + no-change 分支", True))

# ---------- 测试7: last_run.log ----------
main.run_logged(log=lambda t, tag=None: None,
                root_dir=REAL[0] if REAL else str(tmp), keil_dir=KEIL_DIR)
lr = Path(main.CONFIG_DIR) / "last_run.log"
ok6 = lr.exists() and f"v{main.__version__}" in lr.read_text(encoding="utf-8")
results.append(("last_run.log 已生成且带版本头: " + str(ok6), ok6))

# ---------- 测试8: 工程自动刷新(记录/变动检测/失效移除) ----------
main.record_watch(tmp)
watch = main.load_config().get("watch")
assert watch and str(tmp) in watch, "工程根未记录"
changed, missing = main.detect_watch_changes(watch)
assert str(tmp) not in changed and str(tmp) not in missing, "未变动却被报变动"
# 动 uvprojx(Keil 加文件/改宏都会这样) -> 应检出变动
uv_file = next((tmp / "proj").glob("*.uvprojx"))
uv_file.write_text(uv_file.read_text(encoding="utf-8") + chr(10) + "<!-- touched -->", encoding="utf-8")
changed, missing = main.detect_watch_changes(watch)
assert str(tmp) in changed, "uvprojx 变动未检出"
# 目录消失 -> 应进 missing
fake_root = str(tmp / "gone")
watch[fake_root] = {}
changed, missing = main.detect_watch_changes(watch)
assert fake_root in missing, "失效目录未检出"
results.append(("工程自动刷新: 记录/变动检测/失效移除", True))

# ---------- 测试9: 工程删除的自愈 ----------
# fixture 里所有 uvprojx 删掉后重跑: 应给出遗留提示, 且记录自愈为空(下次不再触发)
logs9 = []
for uvf in (tmp / "proj").glob("*.uvprojx"):
    uvf.unlink()
main.run_logged(log=lambda t, tag=None: logs9.append(t), root_dir=str(tmp), keil_dir=None)
t9 = chr(10).join(logs9)
assert ("compile_commands.json/.vscode" in t9) or ("compile_commands.json/.vscode 配置" in t9), "缺遗留提示: " + t9
watch9 = main.load_config().get("watch", {}).get(str(tmp))
assert watch9 == {}, "记录未自愈为空: " + repr(watch9)
changed, missing = main.detect_watch_changes(main.load_config().get("watch"))
assert str(tmp) not in changed, "自愈后仍误报变动"
results.append(("工程删除自愈: 遗留提示 + 记录清空 + 不再误报", True))

# ---------- 测试10: 监控巡检 ----------
import tempfile as _td
tmp3 = Path(_td.mkdtemp()).resolve()
# 复用测试1的结构: proj/ 下放 uvprojx, src 在上层
(tmp3 / "proj").mkdir(); (tmp3 / "proj" / "inc").mkdir(); (tmp3 / "src").mkdir()
uv3 = main.read_text_auto(next((tmp / "proj").glob("*.uvprojx"))) if any((tmp / "proj").glob("*.uvprojx")) else None
_watch = main.load_config().get("watch") or {}
_c, _m = main.detect_watch_changes(_watch)
for _r in _c:  # 先消化历史遗留变动, 保证起点干净
    main.run_logged(log=lambda t, tag=None: None, root_dir=_r, keil_dir=None)
main.record_watch(tmp3)
_c, _m = main.detect_watch_changes(main.load_config().get("watch") or {})
assert str(tmp3) not in _c, "无变动却触发刷新"
# 动 uvprojx -> 巡检路径应检出并重刷
(tmp3 / "src" / "a.c").write_text("int x;", encoding="utf-8")
(tmp3 / "proj" / "demo.uvprojx").write_text(
    '<?xml version="1.0"?><Project><Targets><Target><TargetName>demo</TargetName>'
    '<TargetOption><TargetArmAds><Cads><VariousControls>'
    '<IncludePath>..' + chr(92) + 'inc</IncludePath></VariousControls></Cads>'
    '<Cpu>CPUTYPE("Cortex-M4")</Cpu></TargetArmAds></TargetOption>'
    '<Groups><Group><Files><File><FileName>a.c</FileName><FilePath>..'
    + chr(92) + 'src' + chr(92) + 'a.c</FilePath></File></Files></Group></Groups>'
    '</Target></Targets></Project>', encoding="utf-8")
_c, _ = main.detect_watch_changes(main.load_config().get("watch") or {})
assert str(tmp3) in _c, "uvprojx 变动未检出"
main.run_logged(log=lambda t, tag=None: None, root_dir=str(tmp3), keil_dir=None)
assert (tmp3 / "compile_commands.json").exists(), "巡检后未生成配置"
_c, _ = main.detect_watch_changes(main.load_config().get("watch") or {})
assert str(tmp3) not in _c, "重录后仍报变动"
results.append(("监控巡检: 变动检出/配置生成/重录自愈", True))

# 只读查询自启状态, 不改注册表; 开没开过都可能, 只验返回值是布尔
assert main.daemon_autostart_enabled() in (True, False)
results.append(("开机自启读取函数可用", True))

# ---------- 测试11: 事件驱动监控(毫秒级响应) ----------
import time as _time, tempfile as _td2
import core as _core
tmpw = Path(_td2.mkdtemp())
(tmpw / "proj").mkdir()
w = _core.UvprojxWatcher()
w.update_dirs([str(tmpw / "proj")])
_time.sleep(0.5)
(tmpw / "proj" / "readme.txt").write_text("hi", encoding="utf-8")
assert not w.wake.wait(2.0), "非uvprojx写入误触发"
(tmpw / "proj" / "a.uvprojx").write_text("<x/>", encoding="utf-8")
assert w.wake.wait(5.0), "uvprojx写入未触发"
w.wake.clear()
(tmpw / "proj" / "a.uvprojx").write_text("<x/><!--chg-->", encoding="utf-8")
assert w.wake.wait(5.0), "uvprojx修改未触发"
w.stop()
results.append(("事件驱动监控: uvprojx毫秒级触发, 无关文件不误报", True))

# ---------- 测试12: 托盘对象构造(不显示, 验证依赖与菜单) ----------
if SKIP_GUI:
    results.append(("托盘: 跳过(SKIP_GUI_TESTS=1)", True))
else:
    _icon_obj = main.build_tray(
        show_cb=lambda: None, logs_cb=lambda: None,
        scan_cb=lambda: None, exit_cb=lambda: None)
    assert _icon_obj.title and _icon_obj.menu is not None, "托盘对象构造失败"
    assert _icon_obj.icon is not None, "托盘图像缺失"
    results.append(("托盘: 对象/菜单/图像构造成功(未显示窗口)", True))

# ---------- 测试13: i18n 键全覆盖(代码里用到的键, 中英两套都必须有) ----------
import re as _re
_used = set()
for _f in ("main.py", "core.py"):
    _used |= set(_re.findall(r'L\("([a-z0-9_]+)"',
                             Path(_f).read_text(encoding="utf-8")))
_miss = sorted(k for k in _used if k not in main.STRINGS["zh"] or k not in main.STRINGS["en"])
assert not _miss, f"缺失的 i18n 键: {_miss}"
results.append((f"i18n 键全覆盖({len(_used)} 个键, 中英双语)", True))

# ---------- 测试14: 布局贴合(按钮不裁剪出窗口) ----------
if SKIP_GUI:
    results.append(("布局贴合: 跳过(SKIP_GUI_TESTS=1)", True))
else:
    _app = main.App()
    try:
        _app.deiconify()  # start_hidden 场景下先唤出
        _app.update_idletasks()
        for _ in range(5):  # pack 布局需要多轮 update 才完成映射
            _app.update()
            _app.after(50)
            _app.update()
            _time.sleep(0.05)
        win_w = _app.winfo_width()
        fit_ok, off = True, []
        for name in ("btn_daemon", "btn_help", "btn_lang", "btn_clear",
                     "btn_log", "btn_refresh", "go"):
            w = getattr(_app, name, None)
            if w is None:
                fit_ok, off = False, off + [f"{name} 不存在"]
                continue
            _app.update()
            if not w.winfo_ismapped():
                fit_ok, off = False, off + [f"{name} 未映射"]
                continue
            right = w.winfo_rootx() + w.winfo_width() - _app.winfo_rootx()
            if right > win_w:
                fit_ok, off = False, off + [f"{name} 超出窗口右缘 {right}>{win_w}"]
        results.append((f"布局贴合: 窗口宽{win_w}, 全部按钮在界内" if fit_ok
                        else f"布局裁剪: {off}", fit_ok))
    finally:
        _app.tray_stop.set(); _app.monitor_stop.set()
        _app.destroy()

print()
for text, ok in results:
    print(("PASS " if ok else "FAIL ") + text)
sys.exit(0 if all(ok for _, ok in results) else 1)
