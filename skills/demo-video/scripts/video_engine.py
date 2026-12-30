#!/usr/bin/env python3
"""Still-based 1920x1080 demo video composer: Retina shots + highlight/zoom/cursor + concept cards + continuous audio."""

from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Sequence

from cards_engine import BAR, H, SH, W, font, parse_hex_color
from tts_engine import (
    SR,
    build_chapter_batches,
    load_pronunciation_rules,
    normalize_spoken_text,
    split_by_silence_valleys,
    synthesize_batch,
)

FPS = 30
ASPECT = W / SH
ACCENT = (255, 77, 79)
CURSOR = [(0, 0), (0, 30), (7, 23), (12, 35), (17, 33), (12, 21), (22, 21)]
SPLIT = re.compile(r"(?<=[。！？；])")


class Shot:
    def __init__(self, shots_dir: Path, name: str):
        self.shots_dir = shots_dir
        self.name = name
        meta_path = shots_dir / f"{name}.json"
        with meta_path.open(encoding="utf-8") as f:
            d = json.load(f)
        self.m, self.r = d["m"], d.get("r", {})
        self.iw, self.ih = self.m["iw"], self.m["ih"]
        if "off" in self.m and self.m["off"] is not None:
            self.off = self.m["off"]
        else:
            self.off = 0 if self.m.get("snap") else 122

    @property
    def img(self):
        return load_img(str(self.shots_dir / f"{self.name}.png"))

    def has_rect(self, key) -> bool:
        v = self.r.get(key)
        return bool(v and len(v) == 4 and v[0] is not None and v[2] > 0 and v[3] > 0)

    def rect(self, key):
        if isinstance(key, (tuple, list)):
            return tuple(key)
        v = self.r.get(key)
        if not v or v[0] is None:
            raise KeyError(f"{self.name}: no rect {key}")
        return tuple(v)

    def union(self, keys):
        rs = [self.rect(k) for k in keys]
        x0 = min(r[0] for r in rs)
        y0 = min(r[1] for r in rs)
        x1 = max(r[0] + r[2] for r in rs)
        y1 = max(r[1] + r[3] for r in rs)
        return (x0, y0, x1 - x0, y1 - y0)


@lru_cache(maxsize=12)
def load_img(path_str: str):
    from PIL import Image

    return Image.open(path_str).convert("RGB")


def fit_view(iw: float, ih: float, rect, pad=None, maxzoom: float = 1.75):
    x, y, w, h = rect
    if pad is None:
        pad = max(28, 0.07 * max(w, h))
    x -= pad
    y -= pad
    w += 2 * pad
    h += 2 * pad
    if w / h < ASPECT:
        nw = h * ASPECT
        x -= (nw - w) / 2
        w = nw
    else:
        nh = w / ASPECT
        y -= (nh - h) / 2
        h = nh
    minw = W / maxzoom
    if w < minw:
        cx, cy = x + w / 2, y + h / 2
        w = minw
        h = w / ASPECT
        x = cx - w / 2
        y = cy - h / 2
    maxw = min(iw, ih * ASPECT)
    if w > maxw:
        cx, cy = x + w / 2, y + h / 2
        w = maxw
        h = w / ASPECT
        x = cx - w / 2
        y = cy - h / 2
    x = min(max(x, 0), max(0, iw - w))
    y = min(max(y, 0), max(0, ih - h))
    return (x, y, w, h)


def render_view(sh: Shot, view, resample=None):
    from PIL import Image

    if resample is None:
        resample = Image.BICUBIC
    x, y, w, h = view
    s = sh.img.width / sh.iw
    box = (x * s, (y + sh.off) * s, (x + w) * s, (y + h + sh.off) * s)
    return sh.img.resize((W, SH), resample, box=box)


def to_stage(view, rect):
    x, y, w, h = view
    k = W / w
    return ((rect[0] - x) * k, (rect[1] - y) * k, rect[2] * k, rect[3] * k)


def draw_highlights(base, view, rects, alpha: float = 1.0):
    from PIL import Image, ImageDraw, ImageFilter

    if not rects or alpha <= 0:
        return base
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0))
    glow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d, g = ImageDraw.Draw(ov), ImageDraw.Draw(glow)
    for r in rects:
        x, y, w, h = to_stage(view, r)
        m = 7
        box = (x - m, y - m, x + w + m, y + h + m)
        g.rounded_rectangle(box, radius=12, outline=ACCENT + (150,), width=14)
        d.rounded_rectangle(box, radius=12, outline=ACCENT + (255,), width=5)
    glow = glow.filter(ImageFilter.GaussianBlur(9))
    out = base.convert("RGBA")
    for layer in (glow, ov):
        if alpha < 1:
            a = layer.getchannel("A").point(lambda v: int(v * alpha))
            layer.putalpha(a)
        out = Image.alpha_composite(out, layer)
    return out.convert("RGB")


def draw_cursor(img, pos, ripple=None, alpha: float = 1.0):
    from PIL import Image, ImageDraw

    out = img.convert("RGBA")
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    x, y = pos
    if ripple is not None:
        rad = 14 + 46 * ripple
        a = int(220 * (1 - ripple))
        d.ellipse((x - rad, y - rad, x + rad, y + rad), outline=ACCENT + (a,), width=6)
        d.ellipse((x - 10, y - 10, x + 10, y + 10), fill=ACCENT + (int(150 * (1 - ripple)),))
    k = 1.7
    pts = [(x + px * k, y + py * k) for px, py in CURSOR]
    sh_pts = [(px + 3, py + 4) for px, py in pts]
    d.polygon(sh_pts, fill=(0, 0, 0, int(70 * alpha)))
    d.polygon(pts, fill=(255, 255, 255, int(255 * alpha)), outline=(20, 20, 20, int(255 * alpha)))
    d.line(pts + [pts[0]], fill=(20, 20, 20, int(255 * alpha)), width=3)
    return Image.alpha_composite(out, ov).convert("RGB")


def ease(t: float) -> float:
    return t * t * (3 - 2 * t)


def lerp_view(a, b, t: float):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(4))


def caption_chunks(text: str, limit: int = 34) -> list[str]:
    out = []
    for s in [p for p in SPLIT.split(text) if p.strip()]:
        s = s.strip()
        while len(s) > limit:
            cut = -1
            for m in re.finditer(r"[，：、]", s):
                if 8 <= m.end() <= limit:
                    cut = m.end()
            if cut < 0:
                break
            out.append(s[:cut])
            s = s[cut:]
        if s:
            out.append(s)
    merged = []
    for c in out:
        if merged and len(merged[-1]) + len(c) <= 18:
            merged[-1] += c
        else:
            merged.append(c)
    return merged


@lru_cache(maxsize=256)
def bar_image(chapter: str, caption: str, progress_px: int, brand: tuple[int, int, int]):
    import numpy as np
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (W, BAR), (16, 20, 34))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 3), fill=(40, 46, 66))
    d.rectangle((0, 0, progress_px, 3), fill=brand)
    if chapter:
        f = font(24, "bold")
        tw = d.textlength(chapter, font=f)
        d.rounded_rectangle((36, 42, 36 + tw + 36, 86), radius=22, fill=(38, 44, 70))
        d.text((54, 64), chapter, font=f, fill=(190, 196, 255), anchor="lm")
    if caption:
        cap = caption.rstrip("，；。、：")
        size = 40
        f = font(size)
        maxw = W - 2 * 340
        while d.textlength(cap, font=f) > maxw and size > 26:
            size -= 2
            f = font(size)
        d.text((W / 2, 64), cap, font=f, fill=(255, 255, 255), anchor="mm")
    return np.asarray(im)


class Scene:
    def __init__(
        self,
        kind: str,
        src: str,
        say: str = "",
        view=None,
        hl=(),
        click=None,
        cap=None,
        tts=None,
        hold: float = 0.0,
        pad=None,
        zoom: float = 1.75,
        step: int = 0,
        note: str = "",
        op: str = "",
        chapter: str = "",
    ):
        self.kind, self.src, self.say = kind, src, say
        self.view_spec, self.hl_keys, self.click = view, list(hl), click
        self.cap, self.tts, self.hold, self.pad, self.zoom, self.step = cap, tts, hold, pad, zoom, step
        self.note, self.op = note, op
        self.chapter = chapter

    def resolve(self, shots_dir: Path, shot_cache: dict[str, Shot]):
        if self.kind == "card":
            self.view = None
            self.hl = []
            self.click_pt = None
            return
        if self.src not in shot_cache:
            shot_cache[self.src] = Shot(shots_dir, self.src)
        sh = shot_cache[self.src]
        self.sh = sh
        self.hl = [sh.rect(k) for k in self.hl_keys if isinstance(k, (tuple, list)) or sh.has_rect(k)]
        spec = self.view_spec
        if spec == "full":
            rect = (0, 0, sh.iw, sh.ih)
        elif spec is None:
            keys = [k for k in self.hl_keys if isinstance(k, (tuple, list)) or sh.has_rect(k)]
            if self.click and (isinstance(self.click, (tuple, list)) or sh.has_rect(self.click)):
                keys.append(self.click)
            rect = sh.union(keys) if keys else (0, 0, sh.iw, sh.ih)
        elif isinstance(spec, str):
            rect = sh.rect(spec) if sh.has_rect(spec) else (0, 0, sh.iw, sh.ih)
        elif isinstance(spec, (list, tuple)) and spec and isinstance(spec[0], str):
            valid = [k for k in spec if sh.has_rect(k)]
            rect = sh.union(valid) if valid else (0, 0, sh.iw, sh.ih)
        else:
            rect = tuple(spec)
        self.view = fit_view(sh.iw, sh.ih, rect, self.pad, self.zoom)
        self.click_pt = None
        if self.click and (isinstance(self.click, (tuple, list)) or sh.has_rect(self.click)):
            r = sh.rect(self.click)
            x, y, w, h = to_stage(self.view, r)
            self.click_pt = (x + w / 2, y + h / 2)

    def base_stage(self, cards):
        from PIL import Image

        if self.kind == "card":
            return cards[self.src](self.step)
        return render_view(self.sh, self.view, Image.LANCZOS)

    def key(self):
        return (self.kind, self.src, self.step if self.kind == "card" else self.view)


def scenes_from_project(project: dict) -> tuple[list[tuple[str, str, list[Scene]]], list[Scene]]:
    chapters = []
    all_scenes: list[Scene] = []
    for ch in project.get("chapters", []):
        label = ch["label"]
        title = ch["title"]
        ss = []
        for s in ch.get("scenes", []):
            sc = Scene(
                kind=s["kind"],
                src=s["src"],
                say=s.get("say", ""),
                view=s.get("view"),
                hl=s.get("hl", ()),
                click=s.get("click"),
                cap=s.get("cap"),
                tts=s.get("tts"),
                hold=float(s.get("hold", 0.0)),
                pad=s.get("pad"),
                zoom=float(s.get("zoom", 1.75)),
                step=int(s.get("step", 0)),
                note=s.get("note", ""),
                op=s.get("op", ""),
                chapter=label,
            )
            ss.append(sc)
            all_scenes.append(sc)
        chapters.append((label, title, ss))
    return chapters, all_scenes


def plan_continuous(
    chapters: Sequence[tuple[str, str, Sequence[Scene]]],
    scenes: Sequence[Scene],
    shots_dir: Path,
    batch_cache_dir: Path,
    preset: dict,
    pronunciation_overrides=None,
    log=print,
) -> float:
    repls, regex_repls = load_pronunciation_rules(overrides=pronunciation_overrides)
    batches = build_chapter_batches(
        chapters,
        spoken_fn=lambda sc: normalize_spoken_text(sc.tts or sc.say, repls, regex_repls),
        max_chars=int(preset.get("batch_max_chars", 240)),
        max_scenes=int(preset.get("batch_max_scenes", 6)),
    )
    log(f"Continuous narration: {len(scenes)} scenes merged into {len(batches)} coherent batches")

    ref_f0 = None
    all_clips = {}
    for bno, (ch_label, items) in enumerate(batches, 1):
        log(f"Batch {bno:02d}/{len(batches)} [{ch_label}] ({len(items)} scenes):")
        spoken_texts = [sp for _, _, sp in items]
        audio, f0 = synthesize_batch(bno, spoken_texts, batch_cache_dir, preset, ref_f0=ref_f0, log=log)
        if ref_f0 is None and f0 > 0:
            ref_f0 = f0
            log(f"  -> Locked reference F0 = {ref_f0:.1f} Hz")
        clips = split_by_silence_valleys(audio, spoken_texts)
        for (sc_idx, _, _), clip in zip(items, clips):
            all_clips[sc_idx] = (clip, bno, sc_idx == items[0][0], sc_idx == items[-1][0])

    shot_cache: dict[str, Shot] = {}
    t = 0.0
    for i, sc in enumerate(scenes):
        sc.resolve(shots_dir, shot_cache)
        clip, _bno, is_first, is_last = all_clips[i]
        sc.audio = clip
        sc.adur = len(clip) / SR
        prev = scenes[i - 1] if i else None
        if prev is None:
            sc.trans = ("fade", 0.4)
        elif prev.kind == sc.kind == "shot" and prev.src == sc.src and prev.view != sc.view:
            sc.trans = ("move", 0.55)
        elif prev.key() == sc.key():
            sc.trans = ("none", 0.0)
        else:
            sc.trans = ("fade", 0.3)
        sc.lead = 0.14 if is_first else 0.0
        tail = (0.30 + sc.hold) if is_last else 0.04
        sc.click_t = None
        if sc.click_pt:
            sc.click_t = max(sc.lead + sc.adur - 0.35, sc.trans[1] + 0.22)
            tail_end = sc.click_t + 0.55 + 0.30 + 0.08
        else:
            tail_end = 0.0
        sc.dur = max(sc.lead + sc.adur + tail, tail_end, 1.0)
        sc.nframes = int(round(sc.dur * FPS))
        sc.dur = sc.nframes / FPS
        sc.t0 = t
        t += sc.dur
        chunks = caption_chunks(sc.cap or sc.say) if (sc.cap or sc.say) else []
        total_len = sum(len(c) for c in chunks) or 1
        sc.caps = []
        acc = sc.lead
        for c in chunks:
            d = sc.adur * len(c) / total_len
            sc.caps.append((acc, acc + d, c))
            acc += d
    return t


def caption_at(sc: Scene, tt: float) -> str:
    if not sc.caps:
        return ""
    for _a, b, c in sc.caps:
        if tt < b:
            return c
    return sc.caps[-1][2]


def format_srt_ts(sec: float) -> str:
    ms = max(0, round(sec * 1000))
    hh, ms = divmod(ms, 3600000)
    mm, ms = divmod(ms, 60000)
    ss, ms = divmod(ms, 1000)
    return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"


def write_srt(scenes: Sequence[Scene], out_path: Path, speed: float = 1.0) -> None:
    lines = []
    idx = 1
    for sc in scenes:
        for a, b, c in sc.caps:
            t0 = (sc.t0 + a) / speed
            t1 = (sc.t0 + b) / speed
            lines.append(f"{idx}\n{format_srt_ts(t0)} --> {format_srt_ts(t1)}\n{c}\n")
            idx += 1
    out_path.write_text("\n".join(lines), encoding="utf-8")


def write_timeline(
    scenes: Sequence[Scene],
    chapters: Sequence[tuple[str, str, Sequence[Scene]]],
    out_path: Path,
    speed: float = 1.0,
) -> dict:
    data = {
        "speed": speed,
        "duration": sum(s.dur for s in scenes) / speed,
        "chapters": [],
        "scenes": [],
    }
    for label, title, ss in chapters:
        data["chapters"].append(
            {
                "label": label,
                "title": title,
                "start": round(ss[0].t0 / speed, 2) if ss else 0.0,
                "duration": round(sum(s.dur for s in ss) / speed, 2),
                "scene_count": len(ss),
            }
        )
    for i, sc in enumerate(scenes):
        data["scenes"].append(
            {
                "index": i + 1,
                "chapter": sc.chapter,
                "kind": sc.kind,
                "src": sc.src,
                "start": round(sc.t0 / speed, 2),
                "duration": round(sc.dur / speed, 2),
                "say": sc.say,
                "op": sc.op,
            }
        )
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def render_mp4(
    chapters,
    scenes: Sequence[Scene],
    cards: dict,
    shots_dir: Path,
    batch_cache_dir: Path,
    preset: dict,
    out_path: Path,
    brand_hex: str = "#6864FF",
    pronunciation_overrides=None,
    log=print,
) -> float:
    import av
    import numpy as np
    from PIL import Image

    brand = parse_hex_color(brand_hex)
    total = plan_continuous(
        chapters,
        scenes,
        shots_dir=shots_dir,
        batch_cache_dir=batch_cache_dir,
        preset=preset,
        pronunciation_overrides=pronunciation_overrides,
        log=log,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    container = av.open(str(out_path), "w")
    vs = container.add_stream("libx264", rate=FPS)
    vs.width, vs.height, vs.pix_fmt = W, H, "yuv420p"
    vs.options = {"crf": "19", "preset": os.environ.get("DEMO_VIDEO_PRESET", "veryfast"), "tune": "stillimage"}
    as_ = container.add_stream("aac", rate=SR)
    as_.bit_rate = 128000
    try:
        as_.layout = "mono"
    except Exception:
        pass

    state = {"n": 0}

    def emit(stage_arr, sc: Scene, tt: float):
        cap = caption_at(sc, tt)
        prog = int(W * (sc.t0 + tt) / total)
        bar = bar_image(sc.chapter, cap, prog // 4 * 4, brand)
        frame = av.VideoFrame.from_ndarray(np.vstack([stage_arr, bar]), format="rgb24")
        frame.pts = state["n"]
        state["n"] += 1
        for pkt in vs.encode(frame):
            container.mux(pkt)

    prev_final = None
    for si, sc in enumerate(scenes):
        base = sc.base_stage(cards)
        hl_img = draw_highlights(base, sc.view, sc.hl) if sc.hl else base
        base_arr, hl_arr = np.asarray(base), np.asarray(hl_img)
        kind, tdur = sc.trans
        if si == 0:
            kind, tdur = "fade", 0.4
        tf = int(round(tdur * FPS))
        hf = 7 if sc.hl else 0
        prev_sc = scenes[si - 1] if si else None
        for f in range(sc.nframes):
            tt = f / FPS
            if f < tf:
                p = ease((f + 1) / tf)
                if kind == "move":
                    v = lerp_view(prev_sc.view, sc.view, p)
                    arr = np.asarray(render_view(sc.sh, v, Image.BILINEAR))
                else:
                    a = prev_final if prev_final is not None else np.full_like(base_arr, 16)
                    arr = (a.astype(np.float32) * (1 - p) + base_arr.astype(np.float32) * p).astype(np.uint8)
            elif f < tf + hf:
                p = (f - tf + 1) / hf
                arr = (base_arr.astype(np.float32) * (1 - p) + hl_arr.astype(np.float32) * p).astype(np.uint8)
            else:
                arr = hl_arr
            if sc.click_t is not None and tt >= sc.click_t:
                ct = tt - sc.click_t
                tx, ty = sc.click_pt
                sx, sy = min(W - 60, tx + 230), min(SH - 50, ty + 170)
                if ct < 0.55:
                    p = ease(ct / 0.55)
                    pos = (sx + (tx - sx) * p, sy + (ty - sy) * p)
                    arr = np.asarray(draw_cursor(Image.fromarray(arr), pos, alpha=min(1, ct / 0.15)))
                else:
                    rp = min(1.0, (ct - 0.55) / 0.3)
                    arr = np.asarray(draw_cursor(Image.fromarray(arr), (tx, ty), ripple=rp))
            emit(arr, sc, tt)
        prev_final = hl_arr
        if si % 5 == 0 or si == len(scenes) - 1:
            log(f"  rendered scene {si + 1}/{len(scenes)} t={sc.t0:.1f}s")

    for pkt in vs.encode():
        container.mux(pkt)

    track = np.zeros(int((total + 0.15) * SR), dtype=np.float32)
    for sc in scenes:
        if len(sc.audio):
            s = int((sc.t0 + sc.lead) * SR)
            e = min(len(track), s + len(sc.audio))
            track[s:e] += sc.audio[: e - s]
    track = np.clip(track, -0.98, 0.98)
    pcm = (track * 32767).astype("<i2")
    resampler = av.AudioResampler(format=as_.codec_context.format, layout=as_.codec_context.layout, rate=SR)
    step = 1024 * 8
    pts = 0
    for i in range(0, len(pcm), step):
        chunk = pcm[i : i + step]
        fr = av.AudioFrame.from_ndarray(chunk.reshape(1, -1), format="s16", layout="mono")
        fr.sample_rate = SR
        fr.pts = pts
        pts += len(chunk)
        for rf in resampler.resample(fr):
            for pkt in as_.encode(rf):
                container.mux(pkt)
    for rf in resampler.resample(None):
        for pkt in as_.encode(rf):
            container.mux(pkt)
    for pkt in as_.encode():
        container.mux(pkt)
    container.close()
    return total
