import pytest

from app import rtttl
from app.rtttl import Note, RtttlError, Tune


def test_parse_fur_elise(fur_elise):
    assert fur_elise.name == "FurElise"
    assert fur_elise.bpm == 70
    assert fur_elise.notes[:3] == (Note(88, 16), Note(87, 16), Note(88, 16))
    assert fur_elise.notes[8] == Note(81, 8)          # 8a  -> a5
    assert fur_elise.notes[9] == Note(None, 16)       # p
    assert fur_elise.notes[-1] == Note(81, 4)         # 4a


def test_seconds(fur_elise):
    # 16th at 70 bpm = 60/70/4 s; the tune is 48 sixteenths long.
    assert fur_elise.seconds() == pytest.approx(48 * 60 / 70 / 4)


def test_roundtrip(fur_elise):
    assert rtttl.parse(rtttl.encode(fur_elise)) == fur_elise


@pytest.mark.parametrize("token,expected", [
    ("8c#6.", Note(85, 8, True)), ("8c#.6", Note(85, 8, True)),
    ("4P", Note(None, 4)), ("16h5", Note(83, 16)),
])
def test_token_variants(token, expected):
    assert rtttl.parse(f"x:d=4,o=5,b=100:{token},c").notes[0] == expected


def test_defaults_when_missing():
    t = rtttl.parse("x::c")
    assert (t.bpm, t.notes[0]) == (63, Note(84, 4))   # spec defaults d=4,o=6,b=63 -> c6


@pytest.mark.parametrize("bad", ["", "a:b", "x:d=3:c", "x:o=9:c", "x:d=4:zz", "x:d=4:p,p", "x:q=1:c"])
def test_rejects_bad_input(bad):
    with pytest.raises(RtttlError):
        rtttl.parse(bad)


def test_encode_rejects_out_of_range():
    with pytest.raises(RtttlError):
        rtttl.encode(Tune("x", 100, (Note(40, 4),)))


def test_clean_name_and_bpm():
    assert rtttl.clean_name("My:Song, Remix!!") == "MySong Rem"
    assert rtttl.clean_name("::") == "Ringtone"
    assert rtttl.nearest_bpm(73) == 70
    assert rtttl.nearest_bpm(10_000) == 900


def test_parse_channels_one_line_per_channel():
    text = "A:d=4,o=5,b=100:c,e,g\nA:d=4,o=5,b=90:p,c4\n"
    melody, harmony = rtttl.parse_channels(text)
    assert [n.midi for n in melody.notes] == [72, 76, 79]
    assert harmony.bpm == 100            # every channel follows the first line's tempo
    assert rtttl.parse_channels(rtttl.encode_channels([melody, harmony])) == [melody, harmony]


def test_parse_channels_joins_wrapped_lines():
    (t,) = rtttl.parse_channels("A:d=4,o=5,b=100:c,e,\ng,c6\n\n")
    assert len(t.notes) == 4


def test_parse_channels_limit():
    with pytest.raises(rtttl.RtttlError):
        rtttl.parse_channels("\n".join(["A:d=4,o=5,b=100:c"] * (rtttl.MAX_CHANNELS + 1)))
