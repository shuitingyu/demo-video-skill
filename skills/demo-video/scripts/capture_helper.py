#!/usr/bin/env python3
"""Reusable Playwright CDP Retina 2x screenshot & bounding-box helper with loading-state guard."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Iterable, Mapping

DEFAULT_LOADING_MARKERS = (
    "正在加载",
    "加载中",
    "思考中",
    "生成中",
    "Loading...",
    "正在查询",
)


def ensure_no_proxy_for_loopback() -> None:
    current = os.environ.get("NO_PROXY", "")
    parts = [p.strip() for p in current.split(",") if p.strip()]
    for host in ("127.0.0.1", "localhost"):
        if host not in parts:
            parts.append(host)
    os.environ["NO_PROXY"] = ",".join(parts)
    os.environ["no_proxy"] = os.environ["NO_PROXY"]


def connect_cdp(playwright, port: int = 9229, viewport: tuple[int, int] = (1920, 958)):
    """Connect to an existing persistent Chrome CDP instance and return (browser, context, page)."""
    ensure_no_proxy_for_loopback()
    browser = playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
    context = browser.contexts[0] if browser.contexts else browser.new_context(
        viewport={"width": viewport[0], "height": viewport[1]},
        device_scale_factor=2,
    )
    page = context.pages[0] if context.pages else context.new_page()
    page.set_viewport_size({"width": viewport[0], "height": viewport[1]})
    return browser, context, page


def wait_no_loading(
    page,
    markers: Iterable[str] = DEFAULT_LOADING_MARKERS,
    timeout_s: float = 30.0,
    settle_s: float = 0.6,
) -> None:
    """Wait until none of the loading marker strings are visible on the page."""
    marker_list = list(markers)
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        body_text = page.evaluate("() => document.body ? document.body.innerText : ''")
        found = [m for m in marker_list if m in body_text]
        if not found:
            time.sleep(settle_s)
            return
        time.sleep(0.35)
    raise TimeoutError(f"Page still contains loading markers after {timeout_s:.1f}s: {found}")


def collect_rects(page, selectors: Mapping[str, str]) -> dict[str, list[float]]:
    """Resolve CSS selectors to [x, y, width, height] bounding boxes in CSS pixels."""
    rects: dict[str, list[float]] = {}
    for key, selector in selectors.items():
        loc = page.locator(selector).first
        if loc.count() == 0:
            continue
        box = loc.bounding_box()
        if box and box["width"] > 0 and box["height"] > 0:
            rects[key] = [
                round(box["x"], 1),
                round(box["y"], 1),
                round(box["width"], 1),
                round(box["height"], 1),
            ]
    return rects


def capture_shot(
    page,
    shots_dir: Path,
    name: str,
    selectors: Mapping[str, str] | None = None,
    extra_rects: Mapping[str, list[float]] | None = None,
    check_loading: bool = True,
    loading_markers: Iterable[str] = DEFAULT_LOADING_MARKERS,
) -> tuple[Path, Path]:
    """Capture <name>.png and <name>.json metadata after guarding against loading states."""
    if check_loading:
        wait_no_loading(page, markers=loading_markers)
    shots_dir.mkdir(parents=True, exist_ok=True)
    vp = page.viewport_size or {"width": 1920, "height": 958}
    rects = collect_rects(page, selectors or {})
    if extra_rects:
        rects.update({k: [float(v) for v in rect] for k, rect in extra_rects.items()})

    png_path = shots_dir / f"{name}.png"
    json_path = shots_dir / f"{name}.json"
    page.screenshot(path=str(png_path), full_page=False)
    meta = {
        "m": {"iw": vp["width"], "ih": vp["height"], "off": 0, "snap": True},
        "r": rects,
    }
    json_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return png_path, json_path
