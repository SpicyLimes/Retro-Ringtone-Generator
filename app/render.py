"""Render a tune as a phone-beeper square wave, then encode it to WAV or iPhone .m4r."""
from __future__ import annotations

import io
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

from .rtttl import Tune

SR = 44100
GATE = 0.88          # fraction of each note that sounds; the rest is a short gap
LEVEL = 0.6
MAX_SECONDS = 40.0   # iOS refuses ringtones longer than 40 s


def synth(tune: Tune, tail: float = 1.0) -> np.ndarray:
    """Square-wave samples (float32, mono, SR) for the tune plus `tail` seconds of silence."""
    parts = []
    for n in tune.notes:
        k = int(round(n.seconds(tune.bpm) * SR))
        if n.midi is None:
            parts.append(np.zeros(k, np.float32))
            continue
        on = int(k * GATE)
        f = 440.0 * 2 ** ((n.midi - 69) / 12)
        tone = np.where(np.sin(2 * np.pi * f * np.arange(on) / SR) >= 0, 1.0, -1.0).astype(np.float32)
        r = min(40, on // 2)  # ~1 ms ramps stop clicks without softening the beep
        if r:
            tone[:r] *= np.linspace(0, 1, r, dtype=np.float32)
            tone[-r:] *= np.linspace(1, 0, r, dtype=np.float32)
        parts.append(np.concatenate([tone, np.zeros(k - on, np.float32)]))
    parts.append(np.zeros(int(tail * SR), np.float32))
    return np.concatenate(parts) * LEVEL


def to_wav(samples: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def to_m4r(samples: np.ndarray) -> bytes:
    """AAC in an MP4 ('ipod') container, which is all an .m4r is."""
    samples = samples[: int(MAX_SECONDS * SR)]
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp, "in.wav"), Path(tmp, "out.m4r")
        src.write_bytes(to_wav(samples))
        subprocess.run(
            ["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(src),
             "-c:a", "aac", "-b:a", "128k", "-f", "ipod", str(dst)],
            check=True, capture_output=True, timeout=60)
        return dst.read_bytes()
