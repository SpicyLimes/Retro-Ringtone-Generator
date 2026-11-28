"""Decode and trim uploaded audio with ffmpeg."""
from __future__ import annotations

import subprocess

import numpy as np

SR = 22050


class AudioError(ValueError):
    """The upload could not be decoded."""


def load_segment(path: str, start: float, duration: float, sr: int = SR) -> np.ndarray:
    """Mono float32 samples of `duration` seconds starting at `start`."""
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{max(start, 0):.3f}", "-t", f"{duration:.3f}",
           "-i", path, "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
    except subprocess.TimeoutExpired as e:
        raise AudioError("Decoding took too long") from e
    if proc.returncode != 0:
        raise AudioError("Couldn't decode that file. Try MP3, M4A, WAV or FLAC.")
    y = np.frombuffer(proc.stdout, dtype="<f4").copy()
    if y.size < sr // 2:
        raise AudioError("That segment is empty. Is the start time past the end of the song?")
    return y
