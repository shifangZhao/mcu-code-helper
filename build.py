# -*- coding: utf-8 -*-
# 一键构建: PyInstaller 打包 -> 归整到 release/ -> 迁移开机自启路径
# 用法: python build.py  (在开发目录执行; 构建工作目录 build/ 结束后自动清理)
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SPEC = ROOT / "嵌入式转VSCode助手.spec"
BUILD = ROOT / "build"
RELEASE = ROOT / "release"
APP_NAME = "嵌入式转VSCode助手"


def migrate_autostart(old_exe: Path, new_exe: Path):
    """exe 位置变了就把开机自启的 Run 键指到新路径(保留 --tray)。"""
    import winreg
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    value_name = APP_NAME + "守护"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as k:
            cmd, _ = winreg.QueryValueEx(k, value_name)
    except OSError:
        return  # 本来就没开启自启
    if old_exe and old_exe.as_posix() in cmd.replace("\\", "/"):
        new_cmd = cmd.replace(str(old_exe), str(new_exe))
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0,
                            winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, value_name, 0, winreg.REG_SZ, new_cmd)
        print("[OK] 开机自启路径已迁移 ->", new_cmd)


def main():
    old_exe = RELEASE / (APP_NAME + ".exe")
    if old_exe.exists():
        old_exe.unlink()  # 上一次的构建产物

    # 1) 打包(工作目录收进 build/, 不污染开发目录)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--clean", "-y",
                    "--distpath", str(BUILD / "dist"),
                    "--workpath", str(BUILD / "work"),
                    str(SPEC)], check=True)

    # 2) 归整到 release/: exe + _internal, 旧产物整体替换
    built = BUILD / "dist" / APP_NAME
    if RELEASE.exists():
        shutil.rmtree(RELEASE)
    shutil.copytree(built, RELEASE)
    shutil.rmtree(BUILD)

    # 3) 自启路径迁移(exe 位置变化时)
    new_exe = RELEASE / (APP_NAME + ".exe")
    migrate_autostart(old_exe, new_exe)

    print("[完] 发行目录:", RELEASE)
    print("     ", new_exe)


if __name__ == "__main__":
    main()
