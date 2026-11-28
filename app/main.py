"""Web API and static UI for the Retro Ringtone Generator."""
from __future__ import annotations

import os
import shutil
import tempfile
import threading
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import audio_io, melody, quantizer, render, rtttl

MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "60"))
MAX_SEGMENT_S = 30.0
STATIC = Path(__file__).parent / "static"
# Conversions are CPU-heavy; run them one at a time so the host stays responsive.
_convert_lock = threading.Semaphore(int(os.environ.get("MAX_CONCURRENT_CONVERSIONS", "1")))

app = FastAPI(title="Retro Ringtone Generator", docs_url=None, redoc_url=None)


class BodyLimit:
    """Reject request bodies over the upload cap while they stream in, before anything spools to disk."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = (MAX_UPLOAD_MB << 20) + (64 << 10)   # file + form-field overhead
        length = dict(scope.get("headers") or []).get(b"content-length")
        if length is not None and length.isdigit() and int(length) > limit:
            response = Response(f'{{"detail":"File is larger than {MAX_UPLOAD_MB} MB."}}', 413,
                                media_type="application/json")
            return await response(scope, receive, send)
        seen = 0

        async def limited_receive():
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    raise HTTPException(413, f"File is larger than {MAX_UPLOAD_MB} MB.")
            return message

        await self.app(scope, limited_receive, send)


app.add_middleware(BodyLimit)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


@app.post("/api/convert")
def convert(
    file: UploadFile,
    start: float = Form(0.0, ge=0),
    duration: float = Form(MAX_SEGMENT_S, gt=0, le=MAX_SEGMENT_S),
    bpm: float = Form(0, ge=0, le=900),          # song tempo; 0 = detect
    octave_shift: int = Form(0, ge=-3, le=3),
    max_notes: int = Form(0, ge=0, le=500),      # 0 = no limit
    name: str = Form(""),
) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp, "upload")
        with path.open("wb") as out:
            shutil.copyfileobj(file.file, out, 1 << 20)   # size already capped by BodyLimit
        try:
            y = audio_io.load_segment(str(path), start, duration)
        except audio_io.AudioError as e:
            raise HTTPException(400, str(e)) from e

    with _convert_lock:
        detected = melody.estimate_bpm(y, audio_io.SR)
        tempo = bpm if bpm >= 20 else detected   # quantize on the song's real tempo, not a rounded one
        raw = melody.extract(y, audio_io.SR)
    try:
        tune = quantizer.quantize(raw, tempo, name=rtttl.clean_name(name or Path(file.filename or "").stem),
                                  octave_shift=octave_shift, max_notes=max_notes or None)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return {
        "rtttl": rtttl.encode(tune),
        "bpm": tune.bpm,
        "detected_bpm": round(detected, 1),
        "notes": sum(n.midi is not None for n in tune.notes),
        "seconds": round(tune.seconds(), 2),
    }


class RenderRequest(BaseModel):
    rtttl: str = Field(max_length=10_000)
    format: str = Field("wav", pattern="^(wav|m4r)$")
    tail: float = Field(1.0, ge=0, le=5)


@app.post("/api/render")
def render_tone(req: RenderRequest) -> Response:
    try:
        tune = rtttl.parse(req.rtttl)
    except rtttl.RtttlError as e:
        raise HTTPException(400, str(e)) from e
    if tune.seconds() > render.MAX_SECONDS:
        raise HTTPException(400, f"Ringtone is {tune.seconds():.0f}s; iPhone allows {render.MAX_SECONDS:.0f}s.")
    samples = render.synth(tune, tail=req.tail)
    stem = tune.name.replace(" ", "-") or "ringtone"
    if req.format == "m4r":
        if not shutil.which("ffmpeg"):
            raise HTTPException(500, "ffmpeg is not installed")
        body, mime = render.to_m4r(samples), "audio/mp4"
    else:
        body, mime = render.to_wav(samples), "audio/wav"
    return Response(body, media_type=mime,
                    headers={"Content-Disposition": f'attachment; filename="{stem}.{req.format}"',
                             "X-Ringtone-Seconds": f"{tune.seconds():.2f}"})


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
