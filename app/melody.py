"""Extract note lines (pitch + timing) from instrumental audio.

Uses Spotify's Basic Pitch (Apache-2.0) note transcription through its ONNX model. Channel 1 is
the melody (the highest line); extra channels hold the other notes that sound at the same time.
This module is the swappable seam: anything returning ``list[RawNote]`` lines works.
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
    from basic_pitch.inference import Model, run_inference
    from basic_pitch.note_creation import model_output_to_notes
finally:
    _root.setLevel(_level)

FMIN, FMAX = 130.0, 2100.0     # C3..C7: skip the bass, keep the lead
ONSET_THRESHOLD = 0.5
FRAME_THRESHOLD = 0.3
MIN_AMPLITUDE = 0.25
MIN_NOTE_S = 0.06
# Extra channels pick up quieter notes than the melody does.
POLY_ONSET_THRESHOLD = 0.3
POLY_FRAME_THRESHOLD = 0.2
POLY_MIN_AMPLITUDE = 0.1
MAX_CHANNELS = 3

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


def fill_channels(lead: list[RawNote], notes: list[tuple[float, float, int]], n: int) -> list[list[RawNote]]:
    """Spread the notes the melody doesn't already play over `n` more channels, highest first."""
    def overlaps(s, e, r):
        return min(e, r.end) - max(s, r.start) > MIN_NOTE_S

    lines: list[list[RawNote]] = [[] for _ in range(n)]
    for s, e, p in sorted(notes, key=lambda x: (-x[2], x[0])):
        if e - s < MIN_NOTE_S or any(r.midi == p and overlaps(s, e, r) for r in lead):
            continue
        for line in lines:
            if not any(overlaps(s, e, r) for r in line):
                line.append(RawNote(p, s, e))
                break
    return [sorted(line, key=lambda r: r.start) for line in lines]


def _infer(y: np.ndarray, sr: int) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        with wave.open(f.name, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
        return run_inference(f.name, _get_model())


def _notes(output: dict, onset: float, frame: float, min_amp: float) -> list[tuple[float, float, int]]:
    _, events = model_output_to_notes({k: v.copy() for k, v in output.items()}, onset_thresh=onset,
                                      frame_thresh=frame, min_freq=FMIN, max_freq=FMAX,
                                      melodia_trick=True, multiple_pitch_bends=False)
    return [(float(s), float(e), int(p)) for s, e, p, a, _ in events if a >= min_amp]


def extract_channels(y: np.ndarray, sr: int, channels: int = 1) -> list[list[RawNote]]:
    """Channel 1 is the melody; channels 2.. hold other notes playing at the same time."""
    output = _infer(y, sr)
    lead = top_voice(_notes(output, ONSET_THRESHOLD, FRAME_THRESHOLD, MIN_AMPLITUDE))
    if channels <= 1:
        return [lead]
    rest = _notes(output, POLY_ONSET_THRESHOLD, POLY_FRAME_THRESHOLD, POLY_MIN_AMPLITUDE)
    return [lead] + fill_channels(lead, rest, min(channels, MAX_CHANNELS) - 1)


def extract(y: np.ndarray, sr: int) -> list[RawNote]:
    return extract_channels(y, sr, 1)[0]
