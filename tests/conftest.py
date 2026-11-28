import io
import wave

import numpy as np
import pytest

from app import rtttl

FUR_ELISE = ("FurElise:d=16,o=5,b=70:e6,d#6,e6,d#6,e6,b,d6,c6,8a,p,c,e,a,8b,p,e,g#,b,8c6,p,e,"
             "e6,d#6,e6,d#6,e6,b,d6,c6,8a,p,c,e,a,8b,p,e,c6,b,4a")


def synth_instrument(tune: rtttl.Tune, sr: int = 22050, accompany: bool = True) -> np.ndarray:
    """A plausible 'instrumental': harmonic lead + quiet bass drone + noise."""
    rng = np.random.default_rng(0)
    out = []
    for n in tune.notes:
        k = int(n.seconds(tune.bpm) * sr)
        t = np.arange(k) / sr
        if n.midi is None:
            out.append(np.zeros(k))
            continue
        f = 440 * 2 ** ((n.midi - 69) / 12)
        env = np.minimum(1, t / 0.01) * np.exp(-t * 2.5)
        out.append(env * sum(np.sin(2 * np.pi * f * h * t) / h for h in (1, 2, 3)))
    y = np.concatenate(out)
    if accompany:
        t = np.arange(len(y)) / sr
        y += 0.15 * np.sin(2 * np.pi * 110 * t) + 0.01 * rng.standard_normal(len(y))
    return (y / np.abs(y).max() * 0.8).astype(np.float32)


def wav_bytes(y: np.ndarray, sr: int = 22050) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((y * 32767).astype("<i2").tobytes())
    return buf.getvalue()


@pytest.fixture(scope="session")
def fur_elise():
    return rtttl.parse(FUR_ELISE)
