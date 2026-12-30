#!/usr/bin/env python3
"""Generate self-contained HTML report, Miaoda chapter navigation app, and Feishu <html5-block> widget."""

from __future__ import annotations

import base64
import html
import io
import json
import shutil
from datetime import date
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
MIAODA_STYLE_SRC = SKILL_ROOT / "templates" / "miaoda-nav" / "style.css"


def fmt_mmss(sec: float) -> str:
    s = max(0, int(round(sec)))
    return f"{s // 60:02d}:{s % 60:02d}"


def fmt_cn_duration(sec: float) -> str:
    s = max(0, int(round(sec)))
    return f"{s // 60} 分 {s % 60} 秒"


def _img_data_uri(png_path: Path) -> str:
    try:
        from PIL import Image

        im = Image.open(png_path).convert("RGB")
        im.thumbnail((1440, 810), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=86, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return "data:image/png;base64," + base64.b64encode(png_path.read_bytes()).decode("ascii")


def build_feature_report_html(project: dict, shots_dir: Path, out_html: Path, timeline: dict | None = None) -> Path:
    title = project.get("title", "产品功能验收与展示报告")
    subtitle = project.get("subtitle", "")
    env = project.get("environment", "")
    brand = project.get("brand_color", "#6864FF")
    sections = project.get("report_sections", [])
    shot_count = 0
    blocks = []

    for sec in sections:
        imgs = []
        for s in sec.get("shots", []):
            p = shots_dir / f"{s}.png"
            if p.exists():
                shot_count += 1
                imgs.append(
                    f'<figure><img src="{_img_data_uri(p)}" alt="{html.escape(s)}" loading="lazy" />'
                    f"<figcaption>{html.escape(s)}.png</figcaption></figure>"
                )
        blocks.append(
            f'<section class="card"><h2>{html.escape(sec.get("title", ""))}</h2>'
            f'<p class="desc">{html.escape(sec.get("desc", ""))}</p>'
            f'<div class="gallery">{"".join(imgs)}</div></section>'
        )

    pills = []
    if env:
        pills.append(f'<span class="pill">录制环境：{html.escape(env)}</span>')
    pills.append(f'<span class="pill">生成日期：{date.today().isoformat()}</span>')
    if shot_count:
        pills.append(f'<span class="pill">{shot_count} 张 Retina 实拍</span>')
    if timeline:
        pills.append(
            f'<span class="pill">配套视频：{fmt_cn_duration(timeline.get("duration", 0))}（{timeline.get("speed", 1.25)}x）</span>'
        )

    doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{html.escape(title)} · 功能展示报告</title>
<style>
  :root{{--brand:{html.escape(brand)};--bg:#f5f6fb;--card:#fff;--ink:#161c2d;--muted:#5e6782;--line:#e4e7f2;}}
  *{{box-sizing:border-box;}} body{{margin:0;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB",sans-serif;background:var(--bg);color:var(--ink);line-height:1.65;}}
  .hero{{background:linear-gradient(135deg,#181d38 0%,#262d59 100%);color:#fff;padding:42px 32px 36px;border-bottom:4px solid var(--brand);}}
  .hero-inner{{max-width:1280px;margin:0 auto;}} .hero h1{{margin:0 0 10px;font-size:32px;}} .hero p{{margin:0 0 16px;color:#cbd2f6;font-size:15px;max-width:880px;}}
  .meta{{display:flex;flex-wrap:wrap;gap:10px;}} .pill{{background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.22);padding:5px 12px;border-radius:999px;font-size:13px;}}
  main{{max-width:1280px;margin:28px auto 64px;padding:0 24px;display:flex;flex-direction:column;gap:24px;}}
  .card{{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:24px 28px;}} .card h2{{margin:0 0 8px;font-size:21px;}}
  .desc{{margin:0 0 18px;color:var(--muted);font-size:14.5px;}} .gallery{{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:16px;}}
  figure{{margin:0;background:#fafbfe;border:1px solid var(--line);border-radius:12px;overflow:hidden;}} figure img{{display:block;width:100%;height:auto;cursor:zoom-in;}}
  figcaption{{padding:8px 12px;font-size:12px;color:var(--muted);font-family:ui-monospace,Menlo,monospace;border-top:1px solid var(--line);}}
  .lb{{position:fixed;inset:0;background:rgba(12,16,30,.88);display:none;align-items:center;justify-content:center;padding:24px;z-index:99;cursor:zoom-out;}}
  .lb.open{{display:flex;}} .lb img{{max-width:96vw;max-height:94vh;border-radius:10px;}}
</style></head><body>
<div class="hero"><div class="hero-inner">
  <h1>{html.escape(title)} · 功能展示报告</h1>
  <p>{html.escape(subtitle)}</p>
  <div class="meta">{"".join(pills)}</div>
</div></div>
<main>{"".join(blocks)}</main>
<div class="lb" id="lb" onclick="this.classList.remove('open')"><img id="lbImg" src="" alt=""/></div>
<script>document.querySelectorAll('figure img').forEach(i=>i.onclick=()=>{{document.getElementById('lbImg').src=i.src;document.getElementById('lb').classList.add('open');}});</script>
</body></html>"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc, encoding="utf-8")
    return out_html


def resolve_lookup_rows(project: dict, timeline: dict) -> list[tuple[str, str, int]]:
    """Resolve lookup question timestamps from explicit seconds, scene_index, or shot name."""
    scenes_by_idx = {int(s["index"]): s for s in timeline.get("scenes", [])}
    first_by_shot: dict[str, dict] = {}
    for s in timeline.get("scenes", []):
        if s["src"] not in first_by_shot:
            first_by_shot[s["src"]] = s

    rows: list[tuple[str, str, int]] = []
    for item in project.get("lookup_questions", []):
        cat = str(item.get("category", ""))
        question = str(item.get("question", ""))
        if "time" in item and item["time"] is not None:
            sec = int(round(float(item["time"])))
        elif "scene_index" in item and int(item["scene_index"]) in scenes_by_idx:
            sec = int(round(float(scenes_by_idx[int(item["scene_index"])]["start"])))
        elif "shot" in item and item["shot"] in first_by_shot:
            sec = int(round(float(first_by_shot[item["shot"]]["start"])))
        else:
            sec = 0
        rows.append((cat, question, sec))
    return rows


def build_miaoda_nav_app(
    project: dict,
    timeline: dict,
    out_dir: Path,
    video_src: str,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    if MIAODA_STYLE_SRC.exists():
        shutil.copy2(MIAODA_STYLE_SRC, out_dir / "style.css")

    title = project.get("title", "产品功能讲解")
    dur = float(timeline.get("duration", 0.0))
    speed = timeline.get("speed", 1.25)
    env = project.get("environment", "")
    chapters = [
        [int(round(c["start"])), c["label"], c["title"]]
        for c in timeline.get("chapters", [])
    ]
    lookup = [[cat, q, sec] for cat, q, sec in resolve_lookup_rows(project, timeline)]

    role_paths = project.get("role_paths", [])
    role_html = ""
    if role_paths:
        items = "".join(
            f"<li><b>{html.escape(r['role'])}</b>：{html.escape(r['path'])}</li>"
            for r in role_paths
        )
        role_html = f'<div class="panel"><h2>按角色快速看</h2><ul class="paths">{items}</ul></div>'

    hint = f"视频为 {speed} 倍速连续配音版"
    if env:
        hint += f"，基于 {env} 真实页面与业务数据录制。"

    index_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} · 章节导航</title>
<link rel="stylesheet" href="./style.css">
</head>
<body>
<header>
  <h1>{html.escape(title)}</h1>
  <p>全片 {fmt_cn_duration(dur)} · 点击右侧任意章节或问题，直接跳到对应时间点播放</p>
</header>
<div class="wrap">
  <div class="player">
    <video id="v" controls preload="metadata" src="{html.escape(video_src)}"></video>
    <div class="now" id="now">尚未开始播放，点击右侧时间点开始</div>
    <div class="hint">{html.escape(hint)}</div>
  </div>
  <div>
    {role_html}
    <div class="panel"><h2>章节时间轴</h2><table id="chapters"></table></div>
    <div class="panel"><h2>按问题速查</h2><table id="lookup"></table></div>
  </div>
</div>
<script src="./app.js"></script>
</body>
</html>
"""
    (out_dir / "index.html").write_text(index_html, encoding="utf-8")

    max_sec = max(1, int(dur))
    app_js = f"""const VIDEO_SRC = {json.dumps(video_src, ensure_ascii=False)};

const CHAPTERS = {json.dumps(chapters, ensure_ascii=False, indent=2)};

const LOOKUP = {json.dumps(lookup, ensure_ascii=False, indent=2)};

function fmt(s) {{
  return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
}}

var v = document.getElementById("v");
var now = document.getElementById("now");
var cur = null;

function jump(t, label, row) {{
  v.currentTime = t + 0.05;
  v.play().catch(function () {{}});
  if (cur) cur.classList.remove("active");
  cur = row;
  if (row) row.classList.add("active");
  now.innerHTML = "正在播放 <b>" + fmt(t) + "</b> · " + label;
}}

function rowHtml(t, label, cells) {{
  return '<tr class="row" onclick="jump(' + t + ',this.dataset.q,this)" data-q="' + label.replace(/"/g, "&quot;") + '">' + cells + "</tr>";
}}

(function renderChapters() {{
  var html = "<thead><tr><th>时间</th><th>章节</th><th>内容</th></tr></thead><tbody>";
  CHAPTERS.forEach(function (c) {{
    html += rowHtml(c[0], c[1],
      '<td class="go">▶ ' + fmt(c[0]) + '</td><td class="ttl" style="white-space:nowrap">' + c[1] + "</td><td>" + c[2] + "</td>");
  }});
  document.getElementById("chapters").innerHTML = html + "</tbody>";
}})();

(function renderLookup() {{
  var html = "<thead><tr><th>模块</th><th>我想知道</th><th>跳到</th></tr></thead><tbody>";
  var i = 0;
  while (i < LOOKUP.length) {{
    var cat = LOOKUP[i][0];
    var j = i;
    while (j < LOOKUP.length && LOOKUP[j][0] === cat) j++;
    for (var k = i; k < j; k++) {{
      var r = LOOKUP[k];
      html += rowHtml(r[2], r[1],
        (k === i ? '<td class="cat" rowspan="' + (j - i) + '">' + cat + "</td>" : "") +
        '<td class="ttl">' + r[1] + '</td><td class="go">▶ ' + fmt(r[2]) + "</td>");
    }}
    i = j;
  }}
  document.getElementById("lookup").innerHTML = html + "</tbody>";
}})();

(function applyQueryTime() {{
  var m = /[?#&]t=(\\d+)/.exec(location.search + location.hash);
  if (!m) return;
  var t = Math.min(parseInt(m[1], 10) || 0, {max_sec});
  function seek() {{
    v.currentTime = t + 0.05;
    var p = v.play();
    now.innerHTML = "已定位到 <b>" + fmt(t) + "</b>，点击播放按钮开始";
    if (p && p.then) p.then(function () {{
      now.innerHTML = "正在播放 <b>" + fmt(t) + "</b>";
    }}, function () {{}});
  }}
  if (v.readyState >= 1) seek();
  else v.addEventListener("loadedmetadata", seek, {{ once: true }});
}})();
"""
    (out_dir / "app.js").write_text(app_js, encoding="utf-8")
    return out_dir


def build_feishu_nav_widget(
    project: dict,
    timeline: dict,
    out_html: Path,
    runtime_url: str,
) -> Path:
    base_url = runtime_url.rstrip("/") + "/"
    title = project.get("title", "产品功能讲解")
    brand = project.get("brand_color", "#6864ff")
    dur_text = fmt_cn_duration(float(timeline.get("duration", 0.0)))

    ch_rows = []
    for c in timeline.get("chapters", []):
        sec = int(round(float(c["start"])))
        ch_rows.append(
            f'        <tr><td><a class="btn" href="{html.escape(base_url)}#t={sec}" target="_blank" rel="noopener">▶ {fmt_mmss(sec)}</a></td>'
            f'<td><b>{html.escape(c["label"])}</b></td><td>{html.escape(c["title"])}</td></tr>'
        )

    lookup = resolve_lookup_rows(project, timeline)
    q_rows = []
    i = 0
    while i < len(lookup):
        cat = lookup[i][0]
        j = i
        while j < len(lookup) and lookup[j][0] == cat:
            j += 1
        for k in range(i, j):
            _cat, question, sec = lookup[k]
            cat_cell = f'<td class="cat" rowspan="{j - i}">{html.escape(cat)}</td>' if k == i else ""
            q_rows.append(
                f'        <tr>{cat_cell}<td>{html.escape(question)}</td>'
                f'<td><a class="btn" href="{html.escape(base_url)}#t={sec}" target="_blank" rel="noopener">▶ {fmt_mmss(sec)}</a></td></tr>'
            )
        i = j

    lookup_block = ""
    if q_rows:
        lookup_block = f"""
  <div class="card">
    <div class="head"><h3>🔍 按问题速查</h3></div>
    <table>
      <thead><tr><th style="width:105px">模块</th><th>我想知道</th><th style="width:92px">跳到</th></tr></thead>
      <tbody>
{chr(10).join(q_rows)}
      </tbody>
    </table>
  </div>"""

    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="use-iframe" content="true">
  <meta name="html-box-height-mode" content="auto">
  <meta name="description" content="{html.escape(title)} 章节导航：点击任意时间点直接跳到对应秒数播放">
  <title>{html.escape(title)} · 快速定位导航</title>
  <style>
    :root {{ --brand:{html.escape(brand)}; --ink:#161c2d; --muted:#646c86; --line:#e3e6f2; --bg:#ffffff; --soft:#f3f2ff; }}
    * {{ box-sizing:border-box; margin:0; padding:0; }}
    body {{ width:100%; max-width:100%; font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB",sans-serif; color:var(--ink); background:var(--bg); padding:4px 2px 8px; }}
    .card {{ border:1px solid var(--line); border-radius:10px; overflow:hidden; margin-bottom:14px; }}
    .head {{ background:#fafbfe; padding:10px 14px; border-bottom:1px solid var(--line); display:flex; justify-content:space-between; align-items:center; gap:8px; }}
    .head h3 {{ font-size:14px; font-weight:600; color:var(--ink); }}
    .head a {{ font-size:12.5px; color:var(--brand); text-decoration:none; font-weight:600; }}
    .head a:hover {{ text-decoration:underline; }}
    table {{ width:100%; border-collapse:collapse; font-size:13px; }}
    th {{ text-align:left; padding:7px 12px; background:#f4f5fa; color:var(--muted); font-weight:500; }}
    td {{ padding:7px 12px; border-top:1px solid var(--line); vertical-align:middle; }}
    tr:hover td {{ background:#fafaff; }}
    .cat {{ font-weight:600; color:var(--brand); white-space:nowrap; }}
    .btn {{ display:inline-block; padding:3px 9px; border-radius:6px; background:var(--soft); color:var(--brand); text-decoration:none; font-family:ui-monospace,Menlo,monospace; font-size:12px; font-weight:600; white-space:nowrap; border:1px solid rgba(104,100,255,.22); }}
    .btn:hover {{ background:var(--brand); color:#fff; }}
  </style>
</head>
<body>
  <div class="card">
    <div class="head">
      <h3>🎬 章节时间轴（点击直接跳到对应秒数播放 · 全片 {dur_text}）</h3>
      <a href="{html.escape(base_url)}#t=0" target="_blank" rel="noopener">打开完整导航页 ↗</a>
    </div>
    <table>
      <thead><tr><th style="width:92px">跳到</th><th style="width:120px">章节</th><th>内容摘要</th></tr></thead>
      <tbody>
{chr(10).join(ch_rows)}
      </tbody>
    </table>
  </div>{lookup_block}
</body>
</html>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc, encoding="utf-8")
    return out_html
