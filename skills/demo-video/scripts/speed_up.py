#!/usr/bin/env python3
"""Lossless frame-preserving MP4 speed adjustment with pitch-preserving audio atempo."""

from __future__ import annotations

import argparse
from fractions import Fraction
from pathlib import Path


def accelerate(source_path: Path, dest_path: Path, speed: Fraction = Fraction(5, 4)) -> float:
    import av
    import numpy as np

    if dest_path.exists():
        dest_path.unlink()
    if speed == Fraction(1, 1):
        dest_path.write_bytes(source_path.read_bytes())
        with av.open(str(dest_path)) as src:
            v = src.streams.video[0]
            return float(Fraction(v.duration) * v.time_base)

    new_video_base = Fraction(1, 38400)
    source = av.open(str(source_path))
    source_video = source.streams.video[0]
    source_audio = source.streams.audio[0]
    source_duration = Fraction(source_video.duration) * source_video.time_base
    new_duration = source_duration / speed
    sample_rate = source_audio.rate
    target_samples = round(new_duration * sample_rate)

    output = av.open(str(dest_path), "w")
    video = output.add_stream_from_template(source_video)
    video.time_base = new_video_base
    audio = output.add_stream("aac", rate=sample_rate)
    audio.bit_rate = 128000
    audio.layout = "mono"

    for packet in source.demux(source_video):
        if packet.dts is None:
            continue
        original_base = packet.time_base
        for field in ("pts", "dts", "duration"):
            value = getattr(packet, field)
            if value is not None:
                setattr(packet, field, round(Fraction(value) * original_base / speed / new_video_base))
        packet.time_base = new_video_base
        packet.stream = video
        output.mux(packet)
    source.close()

    source = av.open(str(source_path))
    source_audio = source.streams.audio[0]
    graph = av.filter.Graph()
    graph.link_nodes(
        graph.add_abuffer(template=source_audio),
        graph.add("atempo", f"{float(speed):.3f}"),
        graph.add("abuffersink"),
    ).configure()
    written = 0
    filtered_format = None
    filtered_layout = None

    def encode_frame(frame):
        nonlocal written, filtered_format, filtered_layout
        if filtered_format is None:
            filtered_format, filtered_layout = frame.format.name, frame.layout.name
        remaining = target_samples - written
        if remaining <= 0:
            return
        if frame.samples > remaining:
            samples = frame.to_ndarray()[:, :remaining].copy()
            trimmed = av.AudioFrame.from_ndarray(samples, format=frame.format.name, layout=frame.layout.name)
            trimmed.sample_rate = sample_rate
            frame = trimmed
        frame.pts = written
        frame.time_base = Fraction(1, sample_rate)
        written += frame.samples
        for pkt in audio.encode(frame):
            output.mux(pkt)

    def drain():
        while True:
            try:
                encode_frame(graph.pull())
            except (av.BlockingIOError, av.EOFError):
                break

    for frame in source.decode(source_audio):
        graph.push(frame)
        drain()
    graph.push(None)
    drain()
    missing = target_samples - written
    if missing > 0:
        silence = np.zeros((1, missing), dtype=np.float32)
        frame = av.AudioFrame.from_ndarray(silence, format=filtered_format, layout=filtered_layout)
        frame.sample_rate = sample_rate
        encode_frame(frame)
    for pkt in audio.encode(None):
        output.mux(pkt)
    output.close()
    source.close()
    return float(new_duration)


def main() -> int:
    p = argparse.ArgumentParser(description="Accelerate an MP4 preserving encoded frames and speech pitch.")
    p.add_argument("source", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("--speed", type=str, default="1.25", help="Playback speed ratio (e.g. 1.25)")
    args = p.parse_args()
    dur = accelerate(args.source, args.destination, Fraction(args.speed))
    print(f"{args.speed}x ready: {args.destination} ({dur:.1f}s)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
