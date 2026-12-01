# -*- coding: utf-8 -*-
# 一键构建: PyInstaller 打包 -> 归整到 release/ -> 迁移开机自启路径
# 用法: python build.py  (在开发目录执行; 构建工作目录 build/ 结束后自动清理)
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP_NAME = "McuCodeHelper"
SPEC = ROOT / (APP_NAME + ".spec")
BUILD = ROOT / "build"
RELEASE = ROOT / "release"

# 历代产品名。换名后旧 exe 留在 release/ 里会被误当成还能用的版本,
# 自启项则指向已删除的文件, 开机会弹一次找不到目标。
LEGACY_APP_NAMES = ("嵌入式转VSCode助手", "Keil转VSCode助手")
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = APP_NAME


def migrate_autostart(new_exe: Path):
    """把开机自启指向新 exe, 并清掉历代产品名留下的值。
    原来没开自启就什么都不写, 不替用户做决定。"""
    import winreg

    def has_value(name):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
                winreg.QueryValueEx(k, name)
            return True
        except OSError:
            return False

    legacy = [n + "守护" for n in LEGACY_APP_NAMES if has_value(n + "守护")]
    if not has_value(RUN_VALUE) and not legacy:
        return  # 本来就没开启自启
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                        winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, RUN_VALUE, 0, winreg.REG_SZ, '"%s" --tray' % new_exe)
        for name in legacy:
            try:
                winreg.DeleteValue(k, name)
            except OSError:
                pass
    print("[OK] 开机自启已指向新 exe:", new_exe)


def main():
    # 1) 清掉上一次的构建产物(含改名前的旧 exe)
    for p in [RELEASE / (APP_NAME + ".exe")] + \
             [RELEASE / (n + ".exe") for n in LEGACY_APP_NAMES]:
        if p.exists():
            p.unlink()
            print("[*] 删除旧产物:", p.name)

    # 2) 打包(工作目录收进 build/, 不污染开发目录)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--clean", "-y",
                    "--distpath", str(BUILD / "dist"),
                    "--workpath", str(BUILD / "work"),
                    str(SPEC)], check=True)

    # 3) 归整到 release/: exe + _internal, 旧产物整体替换
    built = BUILD / "dist" / APP_NAME
    if RELEASE.exists():
        shutil.rmtree(RELEASE)
    shutil.copytree(built, RELEASE)
    shutil.rmtree(BUILD)

    # 4) 自启路径迁移(exe 名字或位置变化时)
    new_exe = RELEASE / (APP_NAME + ".exe")
    migrate_autostart(new_exe)

    print("[完] 发行目录:", RELEASE)
    print("     ", new_exe)


if __name__ == "__main__":
    main()
