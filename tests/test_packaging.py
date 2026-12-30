#!/usr/bin/env python3
"""Repository-level contract and Skill ZIP packaging tests."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

REPO_ROOT = Path(__file__).resolve().parents[1]
PKG_ROOT = REPO_ROOT / "skills" / "demo-video"
sys.path.insert(0, str(PKG_ROOT / "scripts"))

import build_zip


class PackagingTests(unittest.TestCase):
    def test_skill_frontmatter(self):
        text = (PKG_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        self.assertIn("name: demo-video\n", text)
        self.assertIn("description:", text)

    def test_json_assets_valid(self):
        for rel in (
            "references/voice-presets.json",
            "references/pronunciation.json",
            "templates/project.example.json",
        ):
            data = json.loads((PKG_ROOT / rel).read_text(encoding="utf-8"))
            self.assertIsInstance(data, dict)

    def test_build_zip_excludes_tests_and_builder(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_zip = Path(tmp) / "demo-video.zip"
            build_zip.build(PKG_ROOT, out_zip)
            with ZipFile(out_zip) as zf:
                names = set(zf.namelist())
            self.assertIn("SKILL.md", names)
            self.assertIn("references/voice-presets.json", names)
            self.assertIn("references/pronunciation.json", names)
            self.assertIn("scripts/render_project.py", names)
            self.assertIn("templates/project.example.json", names)
            self.assertIn("templates/miaoda-nav/style.css", names)
            self.assertNotIn("scripts/build_zip.py", names)
            self.assertFalse(any(n.startswith("tests/") for n in names))


if __name__ == "__main__":
    unittest.main()
