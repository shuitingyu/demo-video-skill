#!/usr/bin/env python3
"""Unit tests for demo-video skill core logic (stdlib only)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SKILL_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from build_deliverables import build_feature_report_html, build_feishu_nav_widget, build_miaoda_nav_app, resolve_lookup_rows
from cards_engine import parse_hex_color
from tts_engine import build_chapter_batches, load_pronunciation_rules, load_voice_preset, normalize_spoken_text
from video_engine import caption_chunks, fit_view, format_srt_ts, scenes_from_project


class CoreTests(unittest.TestCase):
    def test_voice_preset_default(self):
        preset = load_voice_preset()
        self.assertEqual(preset["name"], "serena-sweet-default")
        self.assertEqual(preset["speaker"], "Serena")
        self.assertAlmostEqual(preset["speed"], 1.25)

    def test_pronunciation_normalization_and_overrides(self):
        repls, regex_repls = load_pronunciation_rules(overrides=[["demo_remark", "demo remark"]])
        spoken = normalize_spoken_text("在 Schema 模块查看 JSON 和 AI API 的 ID 与 demo_remark", repls, regex_repls)
        self.assertIn("schema", spoken)
        self.assertIn("jason", spoken)
        self.assertIn("A I A P I", spoken)
        self.assertIn("I D", spoken)
        self.assertIn("demo remark", spoken)
        self.assertNotIn("Schema", spoken)

    def test_caption_chunks_and_srt_timestamp(self):
        chunks = caption_chunks("点开任意编号引用，右侧立即展开精确的出处摘录和取数时间，点在页面中定位还能直接跳回对应配置。")
        self.assertGreaterEqual(len(chunks), 2)
        self.assertTrue(all(len(c) <= 34 for c in chunks))
        self.assertEqual(format_srt_ts(191.05), "00:03:11,050")

    def test_fit_view_bounds(self):
        x, y, w, h = fit_view(1920, 958, (1800, 860, 80, 80), maxzoom=1.75)
        self.assertGreaterEqual(x, 0)
        self.assertGreaterEqual(y, 0)
        self.assertLessEqual(x + w, 1920.01)
        self.assertLessEqual(y + h, 958.01)

    def test_chapter_batching(self):
        example = json.loads((SKILL_ROOT / "templates" / "project.example.json").read_text(encoding="utf-8"))
        chapters, scenes = scenes_from_project(example)
        self.assertEqual(len(chapters), 3)
        self.assertEqual(len(scenes), 4)
        batches = build_chapter_batches(chapters, lambda sc: sc.say, max_chars=240, max_scenes=6)
        self.assertEqual(len(batches), 3)

    def test_parse_hex_color(self):
        self.assertEqual(parse_hex_color("#6864FF"), (104, 100, 255))
        self.assertEqual(parse_hex_color("invalid"), (104, 100, 255))

    def test_deliverables_generation(self):
        example = json.loads((SKILL_ROOT / "templates" / "project.example.json").read_text(encoding="utf-8"))
        timeline = {
            "speed": 1.25,
            "duration": 120.5,
            "chapters": [
                {"label": "0 开场", "title": "能力全景概览", "start": 0.0, "duration": 20.0, "scene_count": 1},
                {"label": "1 核心实操", "title": "入口与查询演示", "start": 20.0, "duration": 80.0, "scene_count": 2},
            ],
            "scenes": [
                {"index": 1, "chapter": "0 开场", "kind": "card", "src": "title", "start": 0.0, "duration": 20.0},
                {"index": 2, "chapter": "1 核心实操", "kind": "shot", "src": "01_entry", "start": 24.4, "duration": 30.0},
            ],
        }
        rows = resolve_lookup_rows(example, timeline)
        self.assertEqual(rows, [("核心实操", "功能入口在哪里打开", 24)])

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            shots_dir = tmp_path / "shots"
            shots_dir.mkdir()
            # Minimal valid 1x1 PNG bytes
            (shots_dir / "01_entry.png").write_bytes(
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
                b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0"
                b"\x00\x00\x00\x00IEND\xaeB`\x82"
            )
            report = build_feature_report_html(example, shots_dir, tmp_path / "report.html", timeline=timeline)
            self.assertIn("示例模块能力讲解", report.read_text(encoding="utf-8"))

            nav_dir = build_miaoda_nav_app(example, timeline, tmp_path / "miaoda", video_src="/spark/app/test/video.mp4")
            self.assertTrue((nav_dir / "index.html").is_file())
            self.assertTrue((nav_dir / "app.js").is_file())
            self.assertTrue((nav_dir / "style.css").is_file())
            self.assertIn("24", (nav_dir / "app.js").read_text(encoding="utf-8"))

            widget = build_feishu_nav_widget(
                example,
                timeline,
                tmp_path / "nav_widget.html",
                runtime_url="https://tenant-app_x-1.aiforce.run/app/app_x/",
            )
            widget_text = widget.read_text(encoding="utf-8")
            self.assertIn("https://tenant-app_x-1.aiforce.run/app/app_x/#t=24", widget_text)
            self.assertIn('name="use-iframe"', widget_text)


if __name__ == "__main__":
    unittest.main()
