#!/usr/bin/env python3
"""Data-driven 1920x958 concept, title, overview, chapter, and closing card renderer."""

from __future__ import annotations

from functools import lru_cache
from typing import Callable

W = 1920
BAR = 122
H = 1080
SH = H - BAR

BG = (246, 247, 251)
INK = (22, 28, 45)
MUTED = (110, 118, 140)
LINE = (214, 218, 232)
SOFT = (236, 235, 255)
DIM = (176, 182, 200)

F_REG = ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0)
F_BOLD = ("/System/Library/Fonts/Hiragino Sans GB.ttc", 2)
F_MONO = ("/System/Library/Fonts/Menlo.ttc", 0)


def parse_hex_color(value: str, default: tuple[int, int, int] = (104, 100, 255)) -> tuple[int, int, int]:
    if not value:
        return default
    s = value.strip().lstrip("#")
    if len(s) != 6:
        return default
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return default


@lru_cache(maxsize=None)
def font(size: int, kind: str = "reg"):
    from PIL import ImageFont

    p, i = {"reg": F_REG, "bold": F_BOLD, "mono": F_MONO}[kind]
    return ImageFont.truetype(p, size, index=i)


def _canvas(brand: tuple[int, int, int]):
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (W, SH), BG)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 8), fill=brand)
    return im, d


def _heading(d, text: str, sub: str | None = None):
    d.text((120, 92), text, font=font(56, "bold"), fill=INK, anchor="lm")
    if sub:
        d.text((122, 160), sub, font=font(30), fill=MUTED, anchor="lm")


def _box(d, xy, fill=(255, 255, 255), outline=LINE, width=3, radius=22):
    d.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def _pill(d, x, y, text, fg, bg=SOFT, size=24):
    f = font(size, "bold")
    tw = d.textlength(text, font=f)
    d.rounded_rectangle((x, y, x + tw + 32, y + size + 20), radius=(size + 20) // 2, fill=bg)
    d.text((x + 16, y + (size + 20) / 2), text, font=f, fill=fg, anchor="lm")
    return x + tw + 32


def build_cards(cards_spec: dict, brand_hex: str = "#6864FF") -> dict[str, Callable[[int], object]]:
    """Build a dictionary of card renderers keyed by card name from project.json `cards`."""
    brand = parse_hex_color(brand_hex)
    renderers: dict[str, Callable[[int], object]] = {}

    for key, cfg in cards_spec.items():
        ctype = cfg.get("type", "chapter")
        if ctype == "title":
            renderers[key] = _make_title_card(cfg, brand)
        elif ctype == "overview":
            renderers[key] = _make_overview_card(cfg, brand)
        elif ctype == "closing":
            renderers[key] = _make_closing_card(cfg, brand)
        else:
            renderers[key] = _make_chapter_card(cfg, brand)
    return renderers


def _make_title_card(cfg: dict, brand: tuple[int, int, int]):
    title = cfg.get("title", "")
    subtitle = cfg.get("subtitle", "")
    tags = cfg.get("tags", [])
    footer = cfg.get("footer", "")

    def render(step: int = 0):
        im, d = _canvas(brand)
        d.rectangle((0, 0, W, SH), fill=(20, 24, 44))
        d.rectangle((0, 0, W, 8), fill=brand)
        d.text((W / 2, 310), title, font=font(112, "bold"), fill=(255, 255, 255), anchor="mm")
        if subtitle:
            d.text((W / 2, 455), subtitle, font=font(54), fill=(200, 204, 255), anchor="mm")
        if tags:
            f = font(26, "bold")
            total_w = sum(d.textlength(t, font=f) + 44 for t in tags) + 22 * (len(tags) - 1)
            x = (W - total_w) / 2
            for t in tags:
                tw = d.textlength(t, font=f)
                d.rounded_rectangle((x, 590, x + tw + 44, 650), radius=30, fill=(44, 50, 86))
                d.text((x + 22, 620), t, font=f, fill=(214, 218, 255), anchor="lm")
                x += tw + 44 + 22
        if footer:
            d.text((W / 2, 790), footer, font=font(29), fill=(140, 148, 180), anchor="mm")
        return im

    return render


def _make_overview_card(cfg: dict, brand: tuple[int, int, int]):
    heading_text = cfg.get("heading", "")
    subheading = cfg.get("subheading", "")
    columns = cfg.get("columns", [])

    def render(step: int = 0):
        im, d = _canvas(brand)
        _heading(d, heading_text, subheading)
        n = max(1, len(columns))
        margin = 100
        gap = 24
        bw = (W - 2 * margin - gap * (n - 1)) / n
        for i, col in enumerate(columns):
            x = margin + i * (bw + gap)
            on = step == 0 or step == i + 1
            _box(d, (x, 240, x + bw, 820), outline=brand if (on and step) else LINE, width=5 if (on and step) else 3)
            _pill(d, x + 28, 276, col.get("tag", ""), fg=brand if on else DIM, bg=SOFT if on else (238, 240, 246), size=22)
            d.text((x + 28, 382), col.get("title", ""), font=font(36, "bold"), fill=INK if on else DIM, anchor="lm")
            for j, item in enumerate(col.get("items", [])):
                yy = 480 + j * 82
                d.ellipse((x + 30, yy - 6, x + 42, yy + 6), fill=brand if on else DIM)
                d.text((x + 58, yy), item, font=font(26), fill=(52, 60, 84) if on else DIM, anchor="lm")
        return im

    return render


def _make_chapter_card(cfg: dict, brand: tuple[int, int, int]):
    no = cfg.get("no", "")
    title = cfg.get("title", "")
    sub = cfg.get("subtitle", "")

    def render(step: int = 0):
        im, d = _canvas(brand)
        d.rectangle((0, 0, W, SH), fill=(20, 24, 44))
        d.rectangle((0, 0, W, 8), fill=brand)
        if no:
            d.text((W / 2, 300), no, font=font(42, "bold"), fill=(150, 156, 255), anchor="mm")
        d.text((W / 2, 430), title, font=font(92, "bold"), fill=(255, 255, 255), anchor="mm")
        if sub:
            d.text((W / 2, 575), sub, font=font(36), fill=(180, 186, 220), anchor="mm")
        return im

    return render


def _make_closing_card(cfg: dict, brand: tuple[int, int, int]):
    heading_text = cfg.get("heading", "核心总结")
    subheading = cfg.get("subheading", "")
    items = cfg.get("items", [])

    def render(step: int = 0):
        im, d = _canvas(brand)
        _heading(d, heading_text, subheading)
        for i, item in enumerate(items):
            y = 225 + i * 162
            on = step == 0 or step == i + 1
            _box(d, (120, y, W - 120, y + 134), outline=brand if (on and step) else LINE, width=5 if (on and step) else 3)
            d.text((168, y + 67), item.get("title", ""), font=font(40, "bold"), fill=brand if on else DIM, anchor="lm")
            d.text((530, y + 67), item.get("desc", ""), font=font(30), fill=INK if on else DIM, anchor="lm")
        return im

    return render
