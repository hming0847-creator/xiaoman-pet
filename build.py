# -*- coding: utf-8 -*-
"""小满桌宠 - PyInstaller 打包脚本
运行: python build.py
输出: dist/小满桌宠.exe
"""

import os
import sys
from pathlib import Path

import PyInstaller.__main__

PROJECT_DIR = Path(__file__).parent.absolute()
PET_HTML = PROJECT_DIR / "pet.html"
MAIN_PY = PROJECT_DIR / "main.py"
APP_NAME = "小满桌宠"

if not PET_HTML.exists():
    print(f"错误: 找不到 {PET_HTML}")
    sys.exit(1)

args = [
    str(MAIN_PY),
    "--name", APP_NAME,
    "--onefile",
    "--windowed",
    "--noconsole",
    "--clean",
    "--add-data", f"{PET_HTML}{os.pathsep}.",
    "--hidden-import", "edge_tts",
    "--hidden-import", "pystray",
    "--hidden-import", "PIL",
    "--hidden-import", "PIL.Image",
    "--hidden-import", "PIL.ImageDraw",
    "--hidden-import", "openai",
    "--hidden-import", "webview",
    "--hidden-import", "clr",
    "--collect-all", "edge_tts",
    # 排除不需要的模块减小体积
    "--exclude-module", "matplotlib",
    "--exclude-module", "numpy",
    "--exclude-module", "pandas",
    "--exclude-module", "scipy",
    "--exclude-module", "tkinter",
    "--exclude-module", "gradio",
]

if __name__ == "__main__":
    print(f"[{APP_NAME}] 开始打包...")
    PyInstaller.__main__.run(args)
    print(f"[{APP_NAME}] 打包完成! 输出: dist/{APP_NAME}.exe")
