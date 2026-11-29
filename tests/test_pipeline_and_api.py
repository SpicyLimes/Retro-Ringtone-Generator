import difflib
import json
import subprocess

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import melody, render, rtttl
from app.main import app
from app.quantizer import quantize
from tests.conftest import FUR_ELISE, synth_instrument, wav_bytes

client = TestClient(app)


def pitches(tune):
    return [n.midi for n in tune.notes if n.midi is not None]


def test_extracts_melody_from_synthetic_instrumental(fur_elise):
    y = synth_instrument(fur_elise)
    q = quantize(melody.extract(y, 22050), 70)
    ratio = difflib.SequenceMatcher(None, pitches(q), pitches(fur_elise)).ratio()
    assert ratio >= 0.8, (ratio, rtttl.encode(q))


def test_synth_length_and_wav(fur_elise):
    s = render.synth(fur_elise, tail=1.0)
    assert len(s) == pytest.approx((fur_elise.seconds() + 1.0) * render.SR, abs=len(fur_elise.notes) + 1)
    assert render.to_wav(s)[:4] == b"RIFF"


def test_mix_mono_is_plain_synth_and_poly_stays_in_level(fur_elise):
    assert np.array_equal(render.mix([fur_elise]), render.synth(fur_elise))
    low = rtttl.parse("x:d=16,o=4,b=70:" + ",".join(["c"] * 10))
    for tone in render.TONES:
        out = render.mix([fur_elise, low], tone=tone)
        assert len(out) == len(render.synth(fur_elise))
        assert np.abs(out).max() == pytest.approx(render.LEVEL, rel=1e-3)


def ffprobe(data: bytes, tmp_path) -> dict:
    p = tmp_path / "x.m4r"
    p.write_bytes(data)
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name:format=duration",
                          "-of", "json", str(p)], capture_output=True, check=True, text=True).stdout
    return json.loads(out)


def test_api_health():
    assert client.get("/api/health").json() == {"ok": True}
    assert "Retro Ringtone Generator" in client.get("/").text


def test_api_render_m4r(tmp_path, fur_elise):
    r = client.post("/api/render", json={"rtttl": FUR_ELISE, "format": "m4r"})
    assert r.status_code == 200
    assert r.headers["content-disposition"].endswith('FurElise.m4r"')
    info = ffprobe(r.content, tmp_path)
    assert info["streams"][0]["codec_name"] == "aac"
    assert float(info["format"]["duration"]) == pytest.approx(fur_elise.seconds() + 1, abs=0.1)


@pytest.mark.parametrize("fmt,codec", [("mp3", "mp3"), ("ogg", "vorbis")])
def test_api_render_compressed_formats(tmp_path, fur_elise, fmt, codec):
    r = client.post("/api/render", json={"rtttl": FUR_ELISE, "format": fmt})
    assert r.status_code == 200 and r.headers["content-disposition"].endswith(f'FurElise.{fmt}"')
    info = ffprobe(r.content, tmp_path)
    assert info["streams"][0]["codec_name"] == codec
    assert float(info["format"]["duration"]) == pytest.approx(fur_elise.seconds() + 1, abs=0.15)


def test_api_render_midi_keeps_channels(tmp_path):
    import pretty_midi
    text = FUR_ELISE + "\nFurElise:d=16,o=4,b=70:a,p,a,p,e"
    r = client.post("/api/render", json={"rtttl": text, "format": "mid", "tone": "synth"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/midi"
    (tmp_path / "x.mid").write_bytes(r.content)
    pm = pretty_midi.PrettyMIDI(str(tmp_path / "x.mid"))
    melody, harmony = pm.instruments
    assert [n.pitch for n in melody.notes] == [n.midi for n in rtttl.parse(FUR_ELISE).notes if n.midi]
    assert [n.pitch for n in harmony.notes] == [69, 69, 64]
    assert melody.program == render.MIDI_PROGRAM["synth"]
    assert pm.get_tempo_changes()[1][0] == pytest.approx(70, abs=0.01)


def test_api_render_txt():
    r = client.post("/api/render", json={"rtttl": " " + FUR_ELISE + "\n", "format": "txt"})
    assert r.status_code == 200 and r.headers["content-disposition"].endswith('FurElise.txt"')
    assert rtttl.parse(r.text) == rtttl.parse(FUR_ELISE)


def test_api_render_poly_synth():
    text = FUR_ELISE + "\nFurElise:d=16,o=4,b=99:a,p,a,p,e,p,e"
    r = client.post("/api/render", json={"rtttl": text, "format": "wav", "tone": "synth"})
    assert r.status_code == 200 and r.content[:4] == b"RIFF"
    assert float(r.headers["x-ringtone-seconds"]) == pytest.approx(rtttl.parse(FUR_ELISE).seconds(), abs=0.01)
    assert client.post("/api/render", json={"rtttl": FUR_ELISE, "tone": "fm"}).status_code == 422


def test_api_render_errors():
    assert client.post("/api/render", json={"rtttl": "nope"}).status_code == 400
    assert client.post("/api/render", json={"rtttl": FUR_ELISE, "format": "flac"}).status_code == 422
    too_long = "x:d=1,o=5,b=25:" + ",".join(["c"] * 12)
    assert client.post("/api/render", json={"rtttl": too_long}).status_code == 400


def test_api_convert(fur_elise):
    data = wav_bytes(synth_instrument(fur_elise))
    r = client.post("/api/convert", files={"file": ("Fur Elise.wav", data, "audio/wav")},
                    data={"start": "0", "duration": "30", "bpm": "70"})
    assert r.status_code == 200, r.text
    body = r.json()
    tune = rtttl.parse(body["rtttl"])
    assert tune.name == "Fur Elise" and body["bpm"] == 70 and body["notes"] > 20


def test_api_convert_poly(fur_elise):
    lead = synth_instrument(fur_elise, accompany=False)
    t = np.arange(len(lead)) / 22050
    y = 0.75 * lead + 0.25 * np.sin(2 * np.pi * 261.63 * t)          # a held c4 under the melody
    r = client.post("/api/convert", files={"file": ("x.wav", wav_bytes((y / np.abs(y).max() * 0.8).astype(np.float32)), "audio/wav")},
                    data={"bpm": "70", "channels": "2"})
    assert r.status_code == 200, r.text
    body = r.json()
    tunes = rtttl.parse_channels(body["rtttl"])
    assert body["channels"] == len(tunes) == 2
    assert {n.midi for n in tunes[1].notes if n.midi} & {60, 72}     # the held c, folded or not


def test_api_convert_rejects_garbage():
    r = client.post("/api/convert", files={"file": ("x.mp3", b"not audio", "audio/mpeg")})
    assert r.status_code == 400


@pytest.mark.parametrize("payload", [
    b"#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nfile:///etc/passwd\n#EXT-X-ENDLIST\n",
    b"ffconcat version 1.0\nfile '/etc/passwd'\n",
])
def test_api_convert_rejects_playlists(payload):
    r = client.post("/api/convert", files={"file": ("x.mp3", payload, "audio/mpeg")})
    assert r.status_code == 400 and "Unsupported" in r.json()["detail"]


def test_api_rejects_oversized_upload(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "MAX_UPLOAD_MB", 1)
    big = b"RIFF" + b"\0" * (2 << 20)
    r = client.post("/api/convert", files={"file": ("big.wav", big, "audio/wav")})
    assert r.status_code == 413


@pytest.mark.parametrize("head,fmt", [
    (b"RIFF\0\0\0\0WAVEfmt ", "wav"), (b"fLaC\0\0\0\x22", "flac"), (b"OggS\0\x02", "ogg"),
    (b"\0\0\0\x20ftypM4A ", "mov"), (b"ID3\x04\0\0", "mp3"), (b"\xff\xfb\x90\x00", "mp3"),
    (b"\xff\xf1\x50\x80", "aac"), (b"#EXTM3U\n", None), (b"<html>", None),
])
def test_sniff_format(head, fmt):
    from app.audio_io import sniff_format
    assert sniff_format(head) == fmt
