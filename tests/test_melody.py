from app.melody import RawNote, fill_channels, top_voice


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


def test_fill_channels_skips_melody_notes_and_stacks_the_rest():
    lead = [RawNote(76, 0.0, 1.0)]
    notes = [(0.0, 1.0, 76),                  # the melody itself: skipped
             (0.0, 1.0, 67), (0.0, 1.0, 60),  # two notes under it: one per channel
             (0.0, 0.5, 55)]                  # no channel left: dropped
    assert fill_channels(lead, notes, 2) == [[RawNote(67, 0.0, 1.0)], [RawNote(60, 0.0, 1.0)]]


def test_fill_channels_reuses_a_channel_once_free():
    out = fill_channels([], [(0.0, 0.5, 60), (0.5, 1.0, 62)], 2)
    assert out == [[RawNote(60, 0.0, 0.5), RawNote(62, 0.5, 1.0)], []]
