#!/usr/bin/env python3
"""Unified CLI for demo-video skill: init / env-check / audition / render / deliverables."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from fractions import Fraction
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from build_deliverables import build_feature_report_html, build_feishu_nav_widget, build_miaoda_nav_app
from cards_engine import build_cards
from env_check import DEFAULT_RUNTIME, inspect_environment
from speed_up import accelerate
from tts_engine import audition_lines, load_voice_preset
from video_engine import render_mp4, scenes_from_project, write_srt, write_timeline


def cmd_init(args) -> int:
    target = Path(args.dir).expanduser().resolve()
    (target / "shots").mkdir(parents=True, exist_ok=True)
    (target / "out").mkdir(parents=True, exist_ok=True)
    example = SKILL_ROOT / "templates" / "project.example.json"
    dest = target / "project.json"
    if dest.exists() and not args.force:
        print(f"Already exists: {dest} (pass --force to overwrite)")
        return 1
    shutil.copy2(example, dest)
    print(f"Initialized demo-video project at {target}")
    print(f"  Edit {dest} and place Retina screenshots in {target / 'shots'}")
    return 0


def cmd_env_check(args) -> int:
    report = inspect_environment(Path(args.runtime_dir).expanduser(), args.cdp_port)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ready_for_render"] else 1


def _load_project(path: Path) -> tuple[dict, Path]:
    p = path.expanduser().resolve()
    return json.loads(p.read_text(encoding="utf-8")), p.parent


def cmd_audition(args) -> int:
    lines: list[tuple[str, str]] = []
    overrides = None
    preset_name = args.preset
    out_dir = Path(args.out_dir).expanduser().resolve()

    if args.text:
        lines.append(("sample_01", args.text))
    elif args.project:
        project, _proj_dir = _load_project(Path(args.project))
        preset_name = preset_name or project.get("voice_preset")
        overrides = project.get("pronunciation_overrides")
        _chapters, scenes = scenes_from_project(project)
        wanted = {int(x.strip()) for x in args.scenes.split(",") if x.strip()}
        for i, sc in enumerate(scenes, 1):
            if not wanted or i in wanted:
                lines.append((f"scene_{i:02d}", sc.tts or sc.say))
    else:
        print("Provide either --text or --project", file=sys.stderr)
        return 2

    preset = load_voice_preset(preset_name)
    wavs = audition_lines(lines, out_dir, preset, pronunciation_overrides=overrides)
    for w in wavs:
        print(w)
    return 0


def cmd_render(args) -> int:
    t0 = time.time()
    project, proj_dir = _load_project(Path(args.project))
    shots_dir = proj_dir / project.get("shots_dir", "shots")
    out_dir = proj_dir / "out"
    batch_cache_dir = out_dir / "audio_batches"
    batch_cache_dir.mkdir(parents=True, exist_ok=True)

    basename = project.get("output_basename", "demo-video")
    speed = Fraction(str(project.get("speed", 1.25)))
    speed_f = float(speed)
    brand_hex = project.get("brand_color", "#6864FF")
    preset = load_voice_preset(project.get("voice_preset"))
    overrides = project.get("pronunciation_overrides")

    chapters, scenes = scenes_from_project(project)
    cards = build_cards(project.get("cards", {}), brand_hex=brand_hex)

    raw_mp4 = out_dir / f"{basename}-1x.mp4"
    final_mp4 = proj_dir / f"{basename}.mp4"
    final_srt = proj_dir / f"{basename}.srt"
    timeline_json = proj_dir / f"{basename}-timeline.json"
    report_html = proj_dir / f"{basename}-report.html"

    dur_1x = render_mp4(
        chapters=chapters,
        scenes=scenes,
        cards=cards,
        shots_dir=shots_dir,
        batch_cache_dir=batch_cache_dir,
        preset=preset,
        out_path=raw_mp4,
        brand_hex=brand_hex,
        pronunciation_overrides=overrides,
    )
    print(f"1.0x render done: {dur_1x:.1f}s in {time.time() - t0:.1f}s", flush=True)

    dur_final = accelerate(raw_mp4, final_mp4, speed)
    write_srt(scenes, final_srt, speed=speed_f)
    tl = write_timeline(scenes, chapters, timeline_json, speed=speed_f)
    if project.get("report_sections"):
        build_feature_report_html(project, shots_dir, report_html, timeline=tl)

    print(f"=== DONE in {time.time() - t0:.1f}s ===", flush=True)
    print(f"  MP4      : {final_mp4} ({dur_final:.1f}s @ {speed_f}x)")
    print(f"  SRT      : {final_srt}")
    print(f"  Timeline : {timeline_json}")
    if project.get("report_sections"):
        print(f"  Report   : {report_html}")
    return 0


def cmd_deliverables(args) -> int:
    project, proj_dir = _load_project(Path(args.project))
    basename = project.get("output_basename", "demo-video")
    timeline_path = Path(args.timeline).expanduser().resolve() if args.timeline else (proj_dir / f"{basename}-timeline.json")
    timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    shots_dir = proj_dir / project.get("shots_dir", "shots")

    if project.get("report_sections"):
        report_path = build_feature_report_html(project, shots_dir, proj_dir / f"{basename}-report.html", timeline=timeline)
        print(f"Report   : {report_path}")

    if args.video_src:
        nav_dir = build_miaoda_nav_app(project, timeline, proj_dir / "miaoda-nav", video_src=args.video_src)
        print(f"Miaoda   : {nav_dir}")

    if args.runtime_url:
        widget_path = build_feishu_nav_widget(project, timeline, proj_dir / "nav_widget.html", runtime_url=args.runtime_url)
        print(f"Feishu   : {widget_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Demo Video Skill CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Scaffold a new demo-video project directory")
    p_init.add_argument("dir", help="Target project directory")
    p_init.add_argument("--force", action="store_true")
    p_init.set_defaults(func=cmd_init)

    p_env = sub.add_parser("env-check", help="Check local runtime environment")
    p_env.add_argument("--runtime-dir", default=str(DEFAULT_RUNTIME))
    p_env.add_argument("--cdp-port", type=int, default=9229)
    p_env.set_defaults(func=cmd_env_check)

    p_aud = sub.add_parser("audition", help="Synthesize audition WAVs for pronunciation/tone verification")
    p_aud.add_argument("--text", help="Single line of text to audition")
    p_aud.add_argument("--project", help="Path to project.json")
    p_aud.add_argument("--scenes", default="1", help="Comma-separated 1-based scene indices (with --project)")
    p_aud.add_argument("--preset", help="Voice preset name override")
    p_aud.add_argument("--out-dir", default="/tmp/demo-video-audition")
    p_aud.set_defaults(func=cmd_audition)

    p_ren = sub.add_parser("render", help="Render full demo video, SRT, timeline, and HTML report")
    p_ren.add_argument("--project", required=True, help="Path to project.json")
    p_ren.set_defaults(func=cmd_render)

    p_del = sub.add_parser("deliverables", help="Generate HTML report, Miaoda nav app, and Feishu nav widget")
    p_del.add_argument("--project", required=True, help="Path to project.json")
    p_del.add_argument("--timeline", help="Optional path to timeline JSON")
    p_del.add_argument("--video-src", help="Miaoda storage object path for <video src>")
    p_del.add_argument("--runtime-url", help="Miaoda runtime URL (https://...aiforce.run/app/<app_id>/)")
    p_del.set_defaults(func=cmd_deliverables)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
