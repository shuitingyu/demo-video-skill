#!/usr/bin/env python3
"""Continuous paragraph-batch Qwen3-TTS engine with F0 pitch consistency lock and silence-valley alignment."""

from __future__ import annotations

import hashlib
import json
import os
import re
import wave
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Sequence

SR = 24000
SKILL_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PRONUNCIATION_PATH = SKILL_ROOT / "references" / "pronunciation.json"
DEFAULT_VOICE_PRESETS_PATH = SKILL_ROOT / "references" / "voice-presets.json"


def load_voice_preset(preset_name: str | None = None, presets_path: Path = DEFAULT_VOICE_PRESETS_PATH) -> dict:
    data = json.loads(presets_path.read_text(encoding="utf-8"))
    name = preset_name or data.get("default")
    presets = data.get("presets", {})
    if name not in presets:
        raise KeyError(f"Unknown voice preset: {name!r}. Available: {sorted(presets)}")
    preset = dict(presets[name])
    preset["name"] = name
    preset["model_dir"] = os.environ.get(
        "DEMO_TTS_MODEL",
        str(Path(preset["model_dir"]).expanduser()),
    )
    return preset


def load_pronunciation_rules(
    pronunciation_path: Path = DEFAULT_PRONUNCIATION_PATH,
    overrides: Sequence[Sequence[str]] | None = None,
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    data = json.loads(pronunciation_path.read_text(encoding="utf-8"))
    replacements = [(str(a), str(b)) for a, b in data.get("replacements", [])]
    if overrides:
        # Project-level overrides run before defaults so specific tokens (e.g. demo_remark) win.
        replacements = [(str(a), str(b)) for a, b in overrides] + replacements
    regex_replacements = [(str(p), str(r)) for p, r in data.get("regex_replacements", [])]
    return replacements, regex_replacements


def normalize_spoken_text(
    text: str,
    replacements: Sequence[tuple[str, str]] | None = None,
    regex_replacements: Sequence[tuple[str, str]] | None = None,
) -> str:
    if replacements is None or regex_replacements is None:
        replacements, regex_replacements = load_pronunciation_rules()
    out = text
    for old, new in replacements:
        out = out.replace(old, new)
    for pattern, repl in regex_replacements:
        out = re.sub(pattern, repl, out)
    return out


def normalize_loudness(audio):
    import numpy as np

    block = SR // 5
    trimmed = audio[: len(audio) // block * block]
    if not len(trimmed):
        return audio
    rms = np.sqrt(np.mean(trimmed.reshape(-1, block) ** 2, axis=1))
    voiced = rms[rms > 0.01]
    if not len(voiced):
        return audio
    gain = float(np.clip(0.055 / np.median(voiced), 0.72, 1.45))
    peak = float(np.max(np.abs(audio)))
    if peak > 0:
        gain = min(gain, 0.94 / peak)
    return audio * gain


def estimate_f0(audio, sr: int = SR) -> float:
    """Estimate median voiced pitch (Hz) via frame autocorrelation (120-380 Hz)."""
    import numpy as np

    win = int(0.04 * sr)
    hop = int(0.02 * sr)
    min_lag = int(sr / 380)
    max_lag = int(sr / 120)
    f0s = []
    for i in range(0, len(audio) - win, hop):
        seg = audio[i : i + win]
        rms = float(np.sqrt(np.mean(seg * seg)))
        if rms < 0.02:
            continue
        seg = seg - np.mean(seg)
        ac = np.correlate(seg, seg, mode="full")[win - 1 :]
        if ac[0] <= 0:
            continue
        ac = ac / ac[0]
        peak_idx = min_lag + int(np.argmax(ac[min_lag:max_lag]))
        if ac[peak_idx] > 0.45:
            f0s.append(sr / peak_idx)
    return float(np.median(f0s)) if len(f0s) >= 5 else 0.0


def build_chapter_batches(
    chapters: Sequence[tuple[str, str, Sequence]],
    spoken_fn,
    max_chars: int = 240,
    max_scenes: int = 6,
) -> list[tuple[str, list[tuple[int, object, str]]]]:
    """Group scenes within each chapter into continuous narration paragraphs."""
    batches: list[tuple[str, list[tuple[int, object, str]]]] = []
    idx = 0
    for ch_label, _ch_title, ss in chapters:
        cur: list[tuple[int, object, str]] = []
        cur_len = 0
        for sc in ss:
            spoken = spoken_fn(sc)
            if cur and (cur_len + len(spoken) > max_chars or len(cur) >= max_scenes):
                batches.append((ch_label, cur))
                cur, cur_len = [], 0
            cur.append((idx, sc, spoken))
            cur_len += len(spoken)
            idx += 1
        if cur:
            batches.append((ch_label, cur))
    return batches


def split_by_silence_valleys(audio, spoken_texts: Sequence[str], sr: int = SR):
    """Split continuous batch audio into len(spoken_texts) clips at inter-sentence silence valleys."""
    import numpy as np

    n = len(spoken_texts)
    if n <= 1:
        return [audio]
    hop = int(0.02 * sr)
    nframes = max(1, len(audio) // hop)
    rms = np.array([float(np.sqrt(np.mean(audio[i * hop : (i + 1) * hop] ** 2))) for i in range(nframes)])
    smooth = np.convolve(rms, np.ones(3) / 3.0, mode="same")

    weights = [max(4, len(sp)) for sp in spoken_texts]
    total_w = sum(weights)
    cum = []
    acc = 0
    for w in weights[:-1]:
        acc += w
        cum.append(acc / total_w)

    cuts = [0]
    prev_f = 0
    for k, ratio in enumerate(cum):
        exp_f = int(round(ratio * nframes))
        win = max(15, int(0.14 * nframes))
        lo = max(prev_f + 15, exp_f - win)
        hi = min(nframes - 15 * (n - 1 - k), exp_f + win)
        if lo >= hi:
            best_f = exp_f
        else:
            idx_range = np.arange(lo, hi)
            dist_pen = ((idx_range - exp_f) / max(1.0, win)) ** 2 * 0.018
            score = smooth[lo:hi] + dist_pen
            best_f = int(lo + np.argmin(score))
        cuts.append(best_f * hop)
        prev_f = best_f
    cuts.append(len(audio))
    return [audio[cuts[i] : cuts[i + 1]] for i in range(n)]


@lru_cache(maxsize=2)
def get_tts_model(model_dir: str):
    from mlx_audio.tts.utils import load_model

    return load_model(model_dir)


def write_wav(path: Path, audio, sr: int = SR) -> None:
    import numpy as np

    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(audio, -0.98, 0.98) * 32767).astype("<i2")
    tmp = path.with_suffix(".tmp.wav")
    with wave.open(str(tmp), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    tmp.replace(path)


def read_wav(path: Path):
    import numpy as np

    with wave.open(str(path), "rb") as wf:
        if wf.getframerate() != SR or wf.getnchannels() != 1:
            raise RuntimeError(f"Unexpected audio format in {path}")
        return np.frombuffer(wf.readframes(wf.getnframes()), dtype="<i2").astype(np.float32) / 32768.0


def synthesize_batch(
    batch_no: int,
    spoken_texts: Sequence[str],
    cache_dir: Path,
    preset: dict,
    ref_f0: float | None = None,
    log=print,
):
    """Synthesize one continuous batch with max_tokens guard and F0 timbre-consistency lock."""
    import mlx.core as mx
    import numpy as np

    joined = " ".join(spoken_texts)
    cache_tag = preset.get("cache_tag", "cont-v2")
    key = hashlib.sha256(
        f"{cache_tag}|{preset['speaker']}|{preset['instruct']}|{joined}".encode("utf-8")
    ).hexdigest()[:16]
    wav_path = cache_dir / f"{batch_no:02d}-{key}.wav"
    max_dur = max(14.0, len(joined) * 0.30)
    f0_tol = float(preset.get("f0_tolerance", 0.10))
    f0_cache_tol = float(preset.get("f0_cache_tolerance", 0.13))

    if wav_path.exists():
        audio = read_wav(wav_path)
        if len(audio) / SR <= max_dur:
            f0 = estimate_f0(audio)
            if ref_f0 is None or f0 == 0 or abs(f0 - ref_f0) / ref_f0 <= f0_cache_tol:
                return normalize_loudness(audio), f0
        wav_path.unlink()

    model = get_tts_model(preset["model_dir"])
    base_temp = float(preset.get("temperature", 0.30))
    best = None
    best_score = 1e9
    for attempt in range(6):
        mx.random.seed(42 + attempt * 11)
        temp = base_temp if attempt == 0 else min(0.50, base_temp + 0.02 + attempt * 0.03)
        res = list(
            model.generate_custom_voice(
                text=joined,
                speaker=preset["speaker"],
                language=preset.get("language", "Chinese"),
                instruct=preset["instruct"],
                temperature=temp,
                max_tokens=int(max_dur * 13) + 60,
            )
        )
        if not res or any(r.sample_rate != SR for r in res):
            continue
        raw = np.concatenate([np.asarray(r.audio, dtype=np.float32).reshape(-1) for r in res])
        dur = len(raw) / SR
        if dur < 1.0 or not np.isfinite(raw).all() or dur > max_dur:
            log(f"  [batch {batch_no:02d} retry {attempt + 1}] dur={dur:.1f}s > {max_dur:.1f}s")
            continue
        nz = np.nonzero(np.abs(raw) > 0.004)[0]
        if len(nz):
            raw = raw[max(0, nz[0] - int(0.03 * SR)) : min(len(raw), nz[-1] + int(0.10 * SR))]
        f0 = estimate_f0(raw)
        dev = abs(f0 - ref_f0) / ref_f0 if (ref_f0 and f0 > 0) else 0.0
        log(f"  [batch {batch_no:02d} try {attempt + 1}] dur={len(raw) / SR:.1f}s f0={f0:.1f}Hz (dev={dev * 100:.1f}%)")
        if dev < best_score:
            best_score = dev
            best = (raw, f0)
        if ref_f0 is None or dev <= f0_tol:
            break

    if best is None:
        raise RuntimeError(f"Failed to synthesize batch {batch_no}")
    raw, f0 = best
    write_wav(wav_path, raw)
    return normalize_loudness(raw), f0


def audition_lines(
    lines: Iterable[tuple[str, str]],
    out_dir: Path,
    preset: dict,
    pronunciation_overrides: Sequence[Sequence[str]] | None = None,
) -> list[Path]:
    """Synthesize standalone audition WAV files for rapid pronunciation / tone checks."""
    repls, regex_repls = load_pronunciation_rules(overrides=pronunciation_overrides)
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []
    ref_f0 = None
    for idx, (label, text) in enumerate(lines, 1):
        spoken = normalize_spoken_text(text, repls, regex_repls)
        audio, f0 = synthesize_batch(idx, [spoken], out_dir / "_cache", preset, ref_f0=ref_f0)
        if ref_f0 is None and f0 > 0:
            ref_f0 = f0
        wav_out = out_dir / f"{label}.wav"
        write_wav(wav_out, audio)
        outputs.append(wav_out)
    return outputs
