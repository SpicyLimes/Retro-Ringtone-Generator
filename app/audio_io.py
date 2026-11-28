"""Decode and trim uploaded audio with ffmpeg.

Uploads are untrusted. The container format is chosen from the file's magic bytes and passed to
ffmpeg explicitly, and ffmpeg may only touch the local file. Playlist and concat formats, which
could make ffmpeg read other files or fetch URLs, are never auto-detected.
"""
from __future__ import annotations

import subprocess

import numpy as np

SR = 22050


class AudioError(ValueError):
    """The upload could not be decoded."""


def sniff_format(head: bytes) -> str | None:
    """Map a file's first bytes to an allowlisted ffmpeg demuxer, or None."""
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if head[:4] == b"fLaC":
        return "flac"
    if head[:4] == b"OggS":
        return "ogg"
    if head[4:8] == b"ftyp":
        return "mov"          # mp4 / m4a / aac-in-mp4
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "matroska"     # mka / webm
    if head[:4] == b"FORM" and head[8:12] in (b"AIFF", b"AIFC"):
        return "aiff"
    if head[:3] == b"ID3":
        return "mp3"
    if len(head) >= 2 and head[0] == 0xFF:
        if head[1] & 0xF6 == 0xF0:
            return "aac"      # ADTS
        if head[1] & 0xE0 == 0xE0:
            return "mp3"      # MPEG audio frame sync
    return None


def load_segment(path: str, start: float, duration: float, sr: int = SR) -> np.ndarray:
    """Mono float32 samples of `duration` seconds starting at `start`."""
    with open(path, "rb") as f:
        fmt = sniff_format(f.read(16))
    if fmt is None:
        raise AudioError("Unsupported file type. Use MP3, M4A, WAV, FLAC, OGG or AIFF.")
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-protocol_whitelist", "file",
           "-ss", f"{max(start, 0):.3f}", "-t", f"{duration:.3f}",
           "-f", fmt, "-i", f"file:{path}", "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "pipe:1"]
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
