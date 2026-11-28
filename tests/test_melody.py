from app.melody import RawNote, top_voice


def test_top_voice_higher_note_wins():
    # a low pad under a higher melody note: the pad is cut where the melody starts
    out = top_voice([(0.0, 1.0, 60), (0.5, 0.8, 72)])
    assert out == [RawNote(60, 0.0, 0.5), RawNote(72, 0.5, 0.8)]


def test_top_voice_lower_note_waits():
    out = top_voice([(0.0, 0.5, 72), (0.2, 1.0, 60)])
    assert out == [RawNote(72, 0.0, 0.5), RawNote(60, 0.5, 1.0)]


def test_top_voice_drops_slivers():
    out = top_voice([(0.0, 0.5, 72), (0.1, 0.52, 60)])
    assert out == [RawNote(72, 0.0, 0.5)]
