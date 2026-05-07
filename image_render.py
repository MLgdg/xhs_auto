"""渲染小红书风格图文卡片（封面图 + 正文图），尺寸 1080x1440。"""
from __future__ import annotations

import hashlib
import random
from pathlib import Path
from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFont

from config import IMAGES_DIR, FONT_DIR

CARD_W, CARD_H = 1080, 1440
PAD = 80
Color3 = Tuple[int, int, int]

PALETTES: List[Tuple[Color3, Color3, Color3]] = [
    ((255, 236, 224), (255, 200, 200), (60, 30, 30)),
    ((220, 240, 255), (200, 220, 255), (30, 40, 80)),
    ((240, 255, 235), (210, 240, 215), (30, 70, 40)),
    ((255, 248, 220), (255, 225, 180), (90, 60, 20)),
    ((245, 230, 255), (220, 200, 250), (60, 30, 90)),
    ((255, 230, 240), (255, 200, 220), (110, 30, 70)),
]

_FONT_PATH: str | None = None

def _find_font() -> str:
    for ext in ("*.ttf", "*.otf"):
        for f in FONT_DIR.glob(ext):
            return str(f)
    for path in [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/Supplemental/Songti.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "C:/Windows/Fonts/msyh.ttc",
    ]:
        if Path(path).exists():
            return path
    raise RuntimeError("找不到中文字体，请在 fonts/ 放一个 .ttf 文件")


def _font(size: int) -> ImageFont.FreeTypeFont:
    global _FONT_PATH
    if _FONT_PATH is None:
        _FONT_PATH = _find_font()
    return ImageFont.truetype(_FONT_PATH, size)


def _gradient(w: int, h: int, top: Color3, bottom: Color3) -> Image.Image:
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        r = y / h
        color = tuple(int(top[i] * (1 - r) + bottom[i] * r) for i in range(3))
        for x in range(w):
            px[x, y] = color
    return img


def _lighten(c: Color3, f: float = 0.5) -> Color3:
    return tuple(int(v + (255 - v) * f) for v in c)  # type: ignore


def _wrap(text: str, font: ImageFont.FreeTypeFont, max_w: int) -> List[str]:
    lines: List[str] = []
    for para in text.split("\n"):
        if not para.strip():
            lines.append("")
            continue
        cur = ""
        for ch in para:
            test = cur + ch
            if font.getbbox(test)[2] > max_w and cur:
                lines.append(cur)
                cur = ch
            else:
                cur = test
        if cur:
            lines.append(cur)
    return lines


def _render_text_card(text: str, font_size: int, bg_top: Color3, bg_bottom: Color3,
                      text_color: Color3, center: bool = False, min_size: int = 32) -> Image.Image:
    """通用文字卡片渲染，自动缩字号适配。"""
    img = _gradient(CARD_W, CARD_H, bg_top, bg_bottom)
    draw = ImageDraw.Draw(img)
    max_w = CARD_W - PAD * 2
    fnt = _font(font_size)
    lines = _wrap(text, fnt, max_w)
    line_h = int(font_size * 1.5)

    while line_h * len(lines) > CARD_H - PAD * 2 - 80 and fnt.size > min_size:
        font_size -= 4
        fnt = _font(font_size)
        lines = _wrap(text, fnt, max_w)
        line_h = int(font_size * 1.5)

    total_h = line_h * len(lines)
    y = (CARD_H - total_h) // 2
    for line in lines:
        if center:
            w = fnt.getbbox(line)[2]
            x = (CARD_W - w) // 2
        else:
            x = PAD
        draw.text((x, y), line, fill=text_color, font=fnt)
        y += line_h
    return img


def build_images(title: str, content: str) -> List[str]:
    """生成封面图 + 正文图，返回路径列表。"""
    idx = random.randint(0, len(PALETTES) - 1)
    bg_top, bg_bottom, text_color = PALETTES[idx]

    cover = _render_text_card(title, 150, bg_top, bg_bottom, text_color, center=True, min_size=60)
    body = _render_text_card(content, 80, _lighten(bg_top), (255, 255, 255), text_color)

    h = hashlib.md5(title.encode()).hexdigest()[:8]
    safe = "".join(c for c in title if c.isalnum() or c in "_-")[:16]
    base = f"{safe}_{h}" if safe else h

    cover_path = IMAGES_DIR / f"{base}_cover.jpg"
    body_path = IMAGES_DIR / f"{base}_body.jpg"
    cover.save(cover_path, quality=92)
    body.save(body_path, quality=92)
    return [str(cover_path), str(body_path)]
