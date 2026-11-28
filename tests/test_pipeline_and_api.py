import difflib
import json
import subprocess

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


def test_api_render_errors():
    assert client.post("/api/render", json={"rtttl": "nope"}).status_code == 400
    assert client.post("/api/render", json={"rtttl": FUR_ELISE, "format": "mp3"}).status_code == 422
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
