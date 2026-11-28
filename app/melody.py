"""Extract a single melody line (pitch + timing) from instrumental audio.

Uses Spotify's Basic Pitch (Apache-2.0) note transcription through its ONNX model, then keeps
the top voice. This module is the swappable seam: anything returning ``list[RawNote]`` works.
"""
from __future__ import annotations

import logging
import tempfile
import threading
import wave
from dataclasses import dataclass

import librosa
import numpy as np

_root = logging.getLogger()
_level = _root.level
_root.setLevel(logging.ERROR)  # basic_pitch warns at import about backends we don't use
try:
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import Model, predict
finally:
    _root.setLevel(_level)

FMIN, FMAX = 130.0, 2100.0     # C3..C7: skip the bass, keep the lead
ONSET_THRESHOLD = 0.5
FRAME_THRESHOLD = 0.3
MIN_AMPLITUDE = 0.25
MIN_NOTE_S = 0.06

_model = None
_model_lock = threading.Lock()


@dataclass(frozen=True)
class RawNote:
    midi: int
    start: float
    end: float


def _get_model():
    global _model
    with _model_lock:
        if _model is None:
            _model = Model(ICASSP_2022_MODEL_PATH)
        return _model


def estimate_bpm(y: np.ndarray, sr: int) -> float:
    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    return float(np.atleast_1d(tempo)[0])


def top_voice(notes: list[tuple[float, float, int]]) -> list[RawNote]:
    """Reduce overlapping notes to one line, letting the higher note win."""
    out: list[RawNote] = []
    for s, e, p in sorted(notes):
        if out and s < out[-1].end:
            prev = out[-1]
            if p > prev.midi:          # new note is higher: cut the previous one short
                out[-1] = RawNote(prev.midi, prev.start, s)
                if out[-1].end - out[-1].start < MIN_NOTE_S:
                    out.pop()
            else:                      # new note is lower: it starts when the previous ends
                s = prev.end
        if e - s >= MIN_NOTE_S:
            out.append(RawNote(p, s, e))
    return out


def extract(y: np.ndarray, sr: int) -> list[RawNote]:
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        with wave.open(f.name, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
        _, _, events = predict(f.name, _get_model(), onset_threshold=ONSET_THRESHOLD,
                               frame_threshold=FRAME_THRESHOLD, minimum_frequency=FMIN,
                               maximum_frequency=FMAX, melodia_trick=True, multiple_pitch_bends=False)
    return top_voice([(float(s), float(e), int(p)) for s, e, p, a, _ in events if a >= MIN_AMPLITUDE])
