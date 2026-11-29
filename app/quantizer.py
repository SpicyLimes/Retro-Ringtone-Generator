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


def _grid(raw: Sequence[RawNote], step: float) -> list[list[int]]:
    """[midi, start, end] in grid steps, with overlaps inside the line removed."""
    events: list[list[int]] = []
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
    return events


def _line(events: list[list[int]], pitches: list[int], origin: int, max_rest: int | None) -> tuple[Note, ...]:
    notes, pos = [], origin
    for (_, s, e), m in zip(events, pitches):
        gap = s - pos if max_rest is None else min(s - pos, max_rest)
        notes += [Note(None, d, dot) for d, dot in _pieces(gap)]
        d, dot = _pieces(e - s)[0]            # one note per event; any leftover becomes silence
        notes.append(Note(m, d, dot))
        used = next(k for k, v in _LENGTHS.items() if v == (d, dot))
        notes += [Note(None, d2, dot2) for d2, dot2 in _pieces(e - s - used)]
        pos = e
    return tuple(notes)


def quantize_channels(channels: Sequence[Sequence[RawNote]], bpm: float, name: str = "Ringtone",
                      octave_shift: int = 0, max_notes: int | None = None) -> list[Tune]:
    """Snap each channel to a shared 16th grid at the song's exact tempo; tunes play at round(bpm).

    Channel 1 (the melody) sets the octave shift and the `max_notes` cut-off for every channel.
    With more than one channel, long silences are kept as-is so the channels stay in step.
    """
    step = 60 / bpm / 4
    grids = [_grid(raw, step) for raw in channels]
    if not grids or not grids[0]:
        raise ValueError("No melody notes were found in that segment.")
    if max_notes and len(grids[0]) > max_notes:
        end = grids[0][max_notes - 1][2]
        grids = [[[m, s, min(e, end)] for m, s, e in g if s < end] for g in grids]
    shift = _fit_shift([m for m, _, _ in grids[0]]) + 12 * octave_shift
    origin = min(g[0][1] for g in grids if g)
    max_rest = MAX_REST if len(grids) == 1 else None
    tunes = []
    for g in grids:
        if g:
            pitches = _fix_octave_jumps([_fold(m + shift) for m, _, _ in g])
            tunes.append(Tune(name, int(round(bpm)), _line(g, pitches, origin, max_rest)))
    return tunes


def quantize(raw: Sequence[RawNote], bpm: float, name: str = "Ringtone",
             octave_shift: int = 0, max_notes: int | None = None) -> Tune:
    """Single-line (monophonic) version of `quantize_channels`."""
    return quantize_channels([raw], bpm, name, octave_shift, max_notes)[0]
