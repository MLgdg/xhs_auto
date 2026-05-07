"""内置工具：日志、stealth 注入、图片校验。"""
from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

logger.remove()
logger.add(sys.stdout, colorize=True, format=(
    "<fg #70acde>{time:HH:mm:ss}</fg #70acde> | "
    "<level>{level}</level>: <light-white>{message}</light-white>"
))
xhs_logger = logger

STEALTH_JS = Path(__file__).parent / "stealth.min.js"

async def set_init_script(context):
    """注入 stealth.min.js 规避反爬。"""
    if STEALTH_JS.exists():
        await context.add_init_script(path=str(STEALTH_JS))
    return context

SUPPORTED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

def validate_image_file(file_path: str | Path) -> Path:
    path = Path(file_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"图片不存在: {path}")
    if path.suffix.lower() not in SUPPORTED_IMAGE_EXTS:
        raise ValueError(f"不支持的图片格式: {path.suffix}")
    return path
