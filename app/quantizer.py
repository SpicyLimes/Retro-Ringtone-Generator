"""Turn raw detected notes into an RTTTL-legal tune: 16th-note grid, RTTTL lengths, c4-b7 range."""
from __future__ import annotations

from collections.abc import Sequence


from .melody import RawNote
from .rtttl import MIDI_MAX, MIDI_MIN, Note, Tune

# Length in 16th notes -> (RTTTL duration, dotted)
_LENGTHS = {24: (1, True), 16: (1, False), 12: (2, True), 8: (2, False), 6: (4, True),
            4: (4, False), 3: (8, True), 2: (8, False), 1: (16, False)}
MAX_REST = 16       # longer silences collapse to one whole rest


def _pieces(units: int) -> list[tuple[int, bool]]:
    out = []
    for size in sorted(_LENGTHS, reverse=True):
        while units >= size:
            out.append(_LENGTHS[size])
            units -= size
    return out


def _fold(m: int) -> int:
    while m < MIDI_MIN:
        m += 12
    while m > MIDI_MAX:
        m -= 12
    return m


def _fix_octave_jumps(pitches: list[int]) -> list[int]:
    """Move single notes that leap an octave away from both neighbours (a classic pYIN error)."""
    p = list(pitches)
    for i in range(1, len(p) - 1):
        a, b = p[i - 1], p[i + 1]
        if abs(a - b) <= 5 and min(abs(p[i] - a), abs(p[i] - b)) >= 10:
            for shift in (12, -12):
                if abs(p[i] + shift - (a + b) / 2) + 2 < abs(p[i] - (a + b) / 2):
                    p[i] += shift
                    break
    return p


def _fit_shift(pitches: list[int]) -> int:
    """Smallest octave shift that puts the most notes inside the RTTTL range (0 if they already fit)."""
    def outside(k):
        return sum(not MIDI_MIN <= m + k <= MIDI_MAX for m in pitches)
    return min((12 * o for o in range(-4, 5)), key=lambda k: (outside(k), abs(k)))


def quantize(raw: Sequence[RawNote], bpm: float, name: str = "Ringtone",
             octave_shift: int = 0, max_notes: int | None = None) -> Tune:
    """Snap notes to a 16th grid at the song's exact tempo; the tune plays back at round(bpm)."""
    step = 60 / bpm / 4
    events = []
    for r in sorted(raw, key=lambda r: r.start):
        s, e = int(round(r.start / step)), int(round(r.end / step))
        if e <= s:
            if (r.end - r.start) < 0.5 * step:
                continue
            e = s + 1
        if events and s < events[-1][2]:
            s = events[-1][2]
            if e <= s:
                continue
        events.append([r.midi, s, e])
    if not events:
        raise ValueError("No melody notes were found in that segment.")

    pitches = [m for m, _, _ in events]
    shift = _fit_shift(pitches) + 12 * octave_shift
    pitches = _fix_octave_jumps([_fold(m + shift) for m in pitches])

    notes, pos, count = [], events[0][1], 0
    for (_, s, e), m in zip(events, pitches):
        if max_notes and count >= max_notes:
            break
        gap = min(s - pos, MAX_REST)
        notes += [Note(None, d, dot) for d, dot in _pieces(gap)]
        d, dot = _pieces(e - s)[0]            # one note per event; any leftover becomes silence
        notes.append(Note(m, d, dot))
        used = next(k for k, v in _LENGTHS.items() if v == (d, dot))
        notes += [Note(None, d2, dot2) for d2, dot2 in _pieces(e - s - used)]
        pos, count = e, count + 1
    return Tune(name, int(round(bpm)), tuple(notes))
