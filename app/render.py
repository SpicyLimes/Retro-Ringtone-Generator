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


TONES = ("beeper", "synth")
CHANNEL_GAIN = (1.0, 0.7, 0.7)   # keep the melody on top of the other channels


def _beeper(f: float, k: int) -> np.ndarray:
    """Raw square wave for GATE of the note, then a short gap: the 5110 sound."""
    on = int(k * GATE)
    tone = np.where(np.sin(2 * np.pi * f * np.arange(on) / SR) >= 0, 1.0, -1.0).astype(np.float32)
    r = min(40, on // 2)  # ~1 ms ramps stop clicks without softening the beep
    if r:
        tone[:r] *= np.linspace(0, 1, r, dtype=np.float32)
        tone[-r:] *= np.linspace(1, 0, r, dtype=np.float32)
    return np.concatenate([tone, np.zeros(k - on, np.float32)])


def _synth(f: float, k: int) -> np.ndarray:
    """Plucky two-operator FM, like the polyphonic phone chips of 2003-05."""
    t = np.arange(k) / SR
    env = np.minimum(1, t / 0.004) * np.exp(-t * 2.0)
    r = min(k // 2, int(0.015 * SR))
    if r:
        env[-r:] *= np.linspace(1, 0, r)
    return (env * np.sin(2 * np.pi * f * t + 1.6 * env * np.sin(2 * np.pi * f * t))).astype(np.float32)


def synth(tune: Tune, tail: float = 1.0, tone: str = "beeper") -> np.ndarray:
    """Samples (float32, mono, SR) for the tune plus `tail` seconds of silence."""
    voice = _synth if tone == "synth" else _beeper
    parts = []
    for n in tune.notes:
        k = int(round(n.seconds(tune.bpm) * SR))
        if n.midi is None:
            parts.append(np.zeros(k, np.float32))
        else:
            parts.append(voice(440.0 * 2 ** ((n.midi - 69) / 12), k))
    parts.append(np.zeros(int(tail * SR), np.float32))
    return np.concatenate(parts) * LEVEL


def mix(tunes: list[Tune], tail: float = 1.0, tone: str = "beeper") -> np.ndarray:
    """Play the channels together, melody loudest, peak-normalised to LEVEL."""
    if len(tunes) == 1:
        return synth(tunes[0], tail, tone)
    tracks = [synth(t, tail, tone) * CHANNEL_GAIN[min(i, len(CHANNEL_GAIN) - 1)] for i, t in enumerate(tunes)]
    out = np.zeros(max(len(x) for x in tracks), np.float32)
    for x in tracks:
        out[: len(x)] += x
    peak = float(np.abs(out).max())
    return out * (LEVEL / peak) if peak > 0 else out


def to_wav(samples: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


# ffmpeg encoder settings per download format. Only .m4r is capped: iOS refuses longer ringtones.
_ENCODERS = {
    "m4r": ["-c:a", "aac", "-b:a", "128k", "-f", "ipod"],          # AAC in MP4: all an .m4r is
    "mp3": ["-c:a", "libmp3lame", "-b:a", "160k", "-f", "mp3"],
    "ogg": ["-c:a", "libvorbis", "-q:a", "5", "-f", "ogg"],          # Android's native ringtone format
}
# General MIDI programs that sound closest to each tone.
MIDI_PROGRAM = {"beeper": 80, "synth": 4}                            # Lead 1 (square), E.Piano 1 (FM)


def encode(samples: np.ndarray, fmt: str) -> bytes:
    """Encode samples to one of the compressed formats in _ENCODERS with ffmpeg."""
    if fmt == "m4r":
        samples = samples[: int(MAX_SECONDS * SR)]
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp, "in.wav"), Path(tmp, f"out.{fmt}")
        src.write_bytes(to_wav(samples))
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(src), *_ENCODERS[fmt], str(dst)],
                       check=True, capture_output=True, timeout=60)
        return dst.read_bytes()


def to_m4r(samples: np.ndarray) -> bytes:
    return encode(samples, "m4r")


def to_midi(tunes: list[Tune], tone: str = "beeper") -> bytes:
    """A Standard MIDI File with one track per channel, at the first channel's tempo."""
    import pretty_midi  # only needed here; it comes with basic-pitch

    bpm = tunes[0].bpm
    pm = pretty_midi.PrettyMIDI(initial_tempo=bpm)
    for i, tune in enumerate(tunes):
        inst = pretty_midi.Instrument(program=MIDI_PROGRAM.get(tone, 80), name=f"Channel {i + 1}")
        t = 0.0
        for n in tune.notes:
            d = n.seconds(bpm)
            if n.midi is not None:
                inst.notes.append(pretty_midi.Note(velocity=100 if i == 0 else 80, pitch=n.midi,
                                                   start=t, end=t + d * GATE))
            t += d
        pm.instruments.append(inst)
    buf = io.BytesIO()
    pm.write(buf)
    return buf.getvalue()
