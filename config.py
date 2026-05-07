"""全局配置：从环境变量 / .env 读取。"""
from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).parent / ".env")
except ImportError:
    pass

# === 项目路径 ===
PROJECT_ROOT = Path(__file__).parent.resolve()
DATA_DIR = PROJECT_ROOT / "data"
IMAGES_DIR = DATA_DIR / "images"
QUEUE_FILE = DATA_DIR / "queue.json"
STATE_FILE = DATA_DIR / "state.json"
COOKIE_FILE = DATA_DIR / "account.json"
FONT_DIR = PROJECT_ROOT / "fonts"

DATA_DIR.mkdir(exist_ok=True)
IMAGES_DIR.mkdir(exist_ok=True)
FONT_DIR.mkdir(exist_ok=True)

# === LLM ===
LLM_API_KEY = os.getenv("LLM_API_KEY", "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")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "minimax/minimax-m2.5:free")

# === 浏览器 ===
HEADLESS = os.getenv("HEADLESS", "false").lower() in ("1", "true", "yes")
CHROME_PATH = os.getenv("CHROME_PATH", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")  # 留空则自动查找系统 Chrome

# === 调度默认值 ===
DEFAULT_INTERVAL_MINUTES = int(os.getenv("DEFAULT_INTERVAL_MINUTES", "60"))
DEFAULT_GENERATE_COUNT = int(os.getenv("DEFAULT_GENERATE_COUNT", "20"))
