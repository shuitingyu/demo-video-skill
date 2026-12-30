#!/usr/bin/env python3
"""Check local macOS demo-video runtime: venv, packages, Qwen3-TTS model, fonts, and Chrome CDP."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

DEFAULT_RUNTIME = Path.home() / ".cache" / "demo-video-runtime"
REQUIRED_MODULES = ("mlx_audio", "av", "PIL", "numpy", "playwright")
REQUIRED_FONTS = (
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/Menlo.ttc",
)


def check_cdp(port: int) -> dict:
    url = f"http://127.0.0.1:{port}/json/version"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return {"ok": True, "browser": data.get("Browser", ""), "url": url}
    except Exception as exc:
        return {"ok": False, "url": url, "error": str(exc)}


def check_venv_modules(venv_python: Path) -> dict:
    if not venv_python.exists():
        return {"ok": False, "missing": list(REQUIRED_MODULES), "error": "venv python not found"}
    code = (
        "import importlib, json; "
        f"mods = {list(REQUIRED_MODULES)!r}; "
        "missing = []; "
        "\nfor m in mods:\n"
        "  try:\n    importlib.import_module(m)\n  except Exception:\n    missing.append(m)\n"
        "print(json.dumps(missing))"
    )
    proc = subprocess.run([str(venv_python), "-c", code], capture_output=True, text=True)
    if proc.returncode != 0:
        return {"ok": False, "missing": list(REQUIRED_MODULES), "error": proc.stderr.strip()}
    missing = json.loads(proc.stdout.strip() or "[]")
    return {"ok": len(missing) == 0, "missing": missing}


def inspect_environment(runtime_dir: Path, cdp_port: int) -> dict:
    venv_python = runtime_dir / "venv" / "bin" / "python"
    model_dir = runtime_dir / "qwen3-tts-custom"
    chrome_profile = runtime_dir / "chrome-profile"
    modules = check_venv_modules(venv_python)
    fonts_missing = [p for p in REQUIRED_FONTS if not Path(p).exists()]
    model_ok = model_dir.is_dir() and any(model_dir.iterdir())
    cdp = check_cdp(cdp_port)
    return {
        "runtime_dir": str(runtime_dir),
        "venv_python": str(venv_python),
        "venv_ok": modules["ok"],
        "missing_modules": modules.get("missing", []),
        "model_dir": str(model_dir),
        "model_ok": model_ok,
        "chrome_profile": str(chrome_profile),
        "chrome_profile_exists": chrome_profile.is_dir(),
        "fonts_ok": len(fonts_missing) == 0,
        "fonts_missing": fonts_missing,
        "cdp": cdp,
        "ready_for_render": bool(modules["ok"] and model_ok and len(fonts_missing) == 0),
        "ready_for_capture": bool(modules["ok"] and cdp["ok"]),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect local demo-video runtime environment.")
    parser.add_argument("--runtime-dir", type=Path, default=Path(os.environ.get("DEMO_VIDEO_RUNTIME", DEFAULT_RUNTIME)))
    parser.add_argument("--cdp-port", type=int, default=int(os.environ.get("DEMO_CHROME_CDP_PORT", "9229")))
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    args = parser.parse_args()

    report = inspect_environment(args.runtime_dir.expanduser(), args.cdp_port)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Runtime dir : {report['runtime_dir']}")
        print(f"Venv Python : {'OK' if report['venv_ok'] else 'MISSING'} ({report['venv_python']})")
        if report["missing_modules"]:
            print(f"  Missing   : {', '.join(report['missing_modules'])}")
        print(f"Qwen3-TTS   : {'OK' if report['model_ok'] else 'MISSING'} ({report['model_dir']})")
        print(f"Fonts       : {'OK' if report['fonts_ok'] else 'MISSING ' + ', '.join(report['fonts_missing'])}")
        print(f"Chrome CDP  : {'OK ' + report['cdp'].get('browser', '') if report['cdp']['ok'] else 'NOT RUNNING on ' + report['cdp']['url']}")
        if not report["cdp"]["ok"]:
            print(
                "\nTip: launch persistent Chrome with:\n"
                f'  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" '
                f'--remote-debugging-port={args.cdp_port} '
                f'--user-data-dir="{report["chrome_profile"]}" --window-size=1920,1080 &'
            )
    return 0 if report["ready_for_render"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
