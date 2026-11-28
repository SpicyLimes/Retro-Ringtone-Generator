"""Extract a single melody line (pitch + timing) from instrumental audio.

This module is the swappable seam: anything returning ``list[RawNote]`` can replace it.
"""
from __future__ import annotations

from dataclasses import dataclass

import librosa
import numpy as np
from scipy.ndimage import median_filter

HOP = 256
FMIN = librosa.note_to_hz("C3")
FMAX = librosa.note_to_hz("C7")
MIN_NOTE_S = 0.06


@dataclass(frozen=True)
class RawNote:
    midi: int
    start: float
    end: float


def estimate_bpm(y: np.ndarray, sr: int) -> float:
    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    return float(np.atleast_1d(tempo)[0])


def extract(y: np.ndarray, sr: int) -> list[RawNote]:
    """Track the dominant pitch with pYIN and cut it into notes at pitch changes and onsets."""
    harmonic = librosa.effects.harmonic(y)  # drop most percussion before pitch tracking
    f0, voiced, _ = librosa.pyin(harmonic, fmin=FMIN, fmax=FMAX, sr=sr,
                                 frame_length=2048, hop_length=HOP)
    pitch = np.where(voiced & np.isfinite(f0), np.round(librosa.hz_to_midi(np.nan_to_num(f0, nan=1.0))), -1)
    pitch = median_filter(pitch.astype(int), size=5, mode="nearest")  # remove 1-2 frame blips

    onsets = set(librosa.onset.onset_detect(y=harmonic, sr=sr, hop_length=HOP, units="frames").tolist())
    frame_s = HOP / sr
    min_frames = max(1, int(round(MIN_NOTE_S / frame_s)))

    notes, start = [], 0
    for i in range(1, len(pitch) + 1):
        boundary = i == len(pitch) or pitch[i] != pitch[start] or (i in onsets and pitch[i] != -1)
        if not boundary:
            continue
        if pitch[start] != -1 and i - start >= min_frames:
            notes.append(RawNote(int(pitch[start]), start * frame_s, i * frame_s))
        start = i
    return notes
