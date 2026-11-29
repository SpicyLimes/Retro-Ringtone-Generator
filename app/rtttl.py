"""RTTTL (Ring Tone Text Transfer Language) parsing and encoding.

A tune is a list of ``Note`` objects. ``midi`` is ``None`` for a rest (``p``).
Durations are stored as RTTTL denominators (1 = whole, 4 = quarter, ...) plus a dot flag.
Octaves follow the RTTTL convention where ``a4`` = 440 Hz (MIDI 69).
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, replace

DURATIONS = (1, 2, 4, 8, 16, 32)
OCTAVES = (4, 5, 6, 7)
MIDI_MIN, MIDI_MAX = 60, 107  # c4 .. b7
# Tempos defined by the original Nokia Smart Messaging spec.
BPMS = (25, 28, 31, 35, 40, 45, 50, 56, 63, 70, 80, 90, 100, 112, 125, 140, 160, 180,
        200, 225, 250, 285, 320, 355, 400, 450, 500, 565, 635, 715, 800, 900)
NAME_MAX = 10
MAX_CHANNELS = 3   # poly ringtones: one RTTTL line per channel

_NAMES = ("c", "c#", "d", "d#", "e", "f", "f#", "g", "g#", "a", "a#", "b")
_PC = {n: i for i, n in enumerate(_NAMES)}
_PC.update({"h": 11, "b#": 0, "e#": 5, "db": 1, "eb": 3, "gb": 6, "ab": 8, "bb": 10})
_TOKEN = re.compile(r"^(\d{1,2})?(p|[a-h](?:#|b)?)(\.)?([4-7])?(\.)?$")


class RtttlError(ValueError):
    """Raised for malformed RTTTL text."""


@dataclass(frozen=True)
class Note:
    midi: int | None  # None = rest
    duration: int     # RTTTL denominator: 1, 2, 4, 8, 16, 32
    dotted: bool = False

    def beats(self) -> float:
        """Length in quarter-note beats."""
        return 4 / self.duration * (1.5 if self.dotted else 1.0)

    def seconds(self, bpm: int) -> float:
        return self.beats() * 60 / bpm


@dataclass(frozen=True)
class Tune:
    name: str
    bpm: int
    notes: tuple[Note, ...]

    def seconds(self) -> float:
        return sum(n.seconds(self.bpm) for n in self.notes)


def clean_name(name: str) -> str:
    """RTTTL names are short and must not contain ':' or ','."""
    s = re.sub(r"[^A-Za-z0-9 ]+", "", name).strip()
    return (s or "Ringtone")[:NAME_MAX]


def nearest_bpm(bpm: float) -> int:
    return min(BPMS, key=lambda b: abs(b - bpm))


def parse(text: str) -> Tune:
    """Parse RTTTL text. Lenient about whitespace, case and dot position."""
    parts = text.strip().split(":")
    if len(parts) != 3:
        raise RtttlError("RTTTL needs three sections: name:defaults:notes")
    name, defaults, body = parts
    d, o, b = 4, 6, 63  # spec defaults
    for item in filter(None, (x.strip().lower() for x in defaults.split(","))):
        key, _, val = item.partition("=")
        if not val.strip().isdigit():
            raise RtttlError(f"Bad default setting: {item!r}")
        v = int(val)
        if key.strip() == "d":
            d = v
        elif key.strip() == "o":
            o = v
        elif key.strip() == "b":
            b = v
        else:
            raise RtttlError(f"Unknown default setting: {item!r}")
    if d not in DURATIONS:
        raise RtttlError(f"Default duration d={d} must be one of {DURATIONS}")
    if o not in OCTAVES:
        raise RtttlError(f"Default octave o={o} must be one of {OCTAVES}")
    if not 1 <= b <= 900:
        raise RtttlError(f"Tempo b={b} must be between 1 and 900")

    notes = []
    for raw in body.split(","):
        tok = raw.strip().lower()
        if not tok:
            continue
        m = _TOKEN.match(tok)
        if not m:
            raise RtttlError(f"Bad note: {raw.strip()!r}")
        dur, pitch, dot1, octave, dot2 = m.groups()
        dur = int(dur) if dur else d
        if dur not in DURATIONS:
            raise RtttlError(f"Bad duration in {raw.strip()!r}")
        dotted = bool(dot1 or dot2)
        if pitch == "p":
            notes.append(Note(None, dur, dotted))
            continue
        if pitch not in _PC:
            raise RtttlError(f"Bad note name in {raw.strip()!r}")
        octv = int(octave) if octave else o
        notes.append(Note(12 * (octv + 1) + _PC[pitch], dur, dotted))
    if not any(n.midi is not None for n in notes):
        raise RtttlError("RTTTL has no notes")
    return Tune(clean_name(name), b, tuple(notes))


def _octave(midi: int) -> int:
    return midi // 12 - 1


def encode(tune: Tune) -> str:
    """Encode a tune, choosing the defaults that make the text shortest."""
    pitched = [n for n in tune.notes if n.midi is not None]
    d = Counter(n.duration for n in tune.notes).most_common(1)[0][0] if tune.notes else 4
    o = Counter(_octave(n.midi) for n in pitched).most_common(1)[0][0] if pitched else 6
    out = []
    for n in tune.notes:
        s = "" if n.duration == d else str(n.duration)
        if n.midi is None:
            s += "p"
        else:
            if not MIDI_MIN <= n.midi <= MIDI_MAX:
                raise RtttlError(f"MIDI note {n.midi} is outside the RTTTL range")
            s += _NAMES[n.midi % 12]
            if _octave(n.midi) != o:
                s += str(_octave(n.midi))
        if n.dotted:
            s += "."
        out.append(s)
    return f"{clean_name(tune.name)}:d={d},o={o},b={tune.bpm}:{','.join(out)}"


def parse_channels(text: str) -> list[Tune]:
    """Parse one RTTTL per channel. A new channel starts on a line with a ``name:defaults:`` header;
    lines without a colon continue the previous one. Every channel plays at the first one's tempo."""
    chunks: list[str] = []
    for line in text.strip().splitlines():
        if not line.strip():
            continue
        if ":" in line or not chunks:
            chunks.append(line)
        else:
            chunks[-1] += line
    if len(chunks) > MAX_CHANNELS:
        raise RtttlError(f"At most {MAX_CHANNELS} channels (RTTTL lines) are supported")
    tunes = [parse(c) for c in chunks] if chunks else [parse(text)]
    return [tunes[0]] + [replace(t, bpm=tunes[0].bpm) for t in tunes[1:]]


def encode_channels(tunes: list[Tune]) -> str:
    return "\n".join(encode(t) for t in tunes)
