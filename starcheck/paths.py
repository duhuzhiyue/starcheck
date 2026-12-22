# -*- coding: utf-8 -*-
"""统一处理“源码运行”和“打包成 exe 运行”时的路径。"""
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))

if FROZEN:
    # PyInstaller 单文件模式：资源在 _MEIPASS，输出放在 exe 旁边。
    RESOURCE_ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    APP_ROOT = Path(sys.executable).resolve().parent
else:
    RESOURCE_ROOT = Path(__file__).resolve().parent.parent
    APP_ROOT = RESOURCE_ROOT

DEFAULT_DATA = RESOURCE_ROOT / "data" / "telemetry_sample.csv"
OUTPUT_DIR = APP_ROOT / "output"
DEFAULT_REPORT = OUTPUT_DIR / "daily_report.md"
