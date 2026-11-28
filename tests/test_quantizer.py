import pytest

from app import rtttl
from app.melody import RawNote
from app.quantizer import quantize

STEP_70 = 60 / 70 / 4


def raw_from_tune(tune, jitter=0.0):
    out, t = [], 0.0
    for i, n in enumerate(tune.notes):
        d = n.seconds(tune.bpm)
        if n.midi is not None:
            j = jitter if i % 2 else -jitter
            out.append(RawNote(n.midi, max(0.0, t + j), t + d * 0.9 + j))
        t += d
    return out


def test_recovers_exact_tune(fur_elise):
    q = quantize(raw_from_tune(fur_elise), 70, name="FurElise")
    assert [n.midi for n in q.notes] == [n.midi for n in fur_elise.notes]
    assert q.seconds() == pytest.approx(fur_elise.seconds())


def test_tolerates_timing_jitter(fur_elise):
    q = quantize(raw_from_tune(fur_elise, jitter=0.3 * STEP_70), 70)
    assert [n.midi for n in q.notes if n.midi] == [n.midi for n in fur_elise.notes if n.midi]


def test_output_is_rtttl_legal():
    raw = [RawNote(30 + 7 * i, i * 0.37, i * 0.37 + 0.29) for i in range(14)]
    q = quantize(raw, 125)
    assert all(rtttl.MIDI_MIN <= n.midi <= rtttl.MIDI_MAX for n in q.notes if n.midi)
    assert all(n.duration in rtttl.DURATIONS for n in q.notes)
    assert rtttl.parse(rtttl.encode(q)) == q


def test_octave_shift_and_max_notes(fur_elise):
    raw = raw_from_tune(fur_elise)
    base = quantize(raw, 70)
    down = quantize(raw, 70, octave_shift=-1)
    assert [n.midi for n in down.notes if n.midi] == [n.midi - 12 for n in base.notes if n.midi]
    assert sum(n.midi is not None for n in quantize(raw, 70, max_notes=5).notes) == 5


def test_octave_glitch_is_folded():
    raw = [RawNote(m, i * 0.25, i * 0.25 + 0.2) for i, m in enumerate([76, 77, 91, 79, 81])]
    assert [n.midi for n in quantize(raw, 60).notes if n.midi] == [76, 77, 79, 79, 81]


def test_keeps_pitch_when_already_in_range():
    raw = [RawNote(m, i * 0.25, i * 0.25 + 0.2) for i, m in enumerate([67, 70, 72, 75])]
    assert [n.midi for n in quantize(raw, 100).notes if n.midi] == [67, 70, 72, 75]


def test_shifts_low_melody_into_range():
    raw = [RawNote(m, i * 0.25, i * 0.25 + 0.2) for i, m in enumerate([52, 55, 59, 64])]
    assert [n.midi for n in quantize(raw, 100).notes if n.midi] == [64, 67, 71, 76]


def test_exact_tempo_grid_and_rounded_playback():
    q = quantize([RawNote(70, i * 60 / 103.4 / 4, i * 60 / 103.4 / 4 + 0.1) for i in range(0, 120, 2)], 103.4)
    assert q.bpm == 103
    assert all(n.duration == 16 for n in q.notes)   # every note and gap stays one 16th: no grid drift


def test_long_gap_collapses():
    q = quantize([RawNote(76, 0, 0.2), RawNote(76, 20, 20.2)], 120)
    assert q.seconds() < 3


def test_empty_raises():
    with pytest.raises(ValueError):
        quantize([], 100)
