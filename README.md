# Retro Ringtone Generator

Turn an instrumental track into a monophonic, early-2000s phone-beeper ringtone: one square-wave
note at a time, exported as **RTTTL** text and an iPhone **.m4r**.

## How it works

1. Upload an instrumental song and drag a window over the waveform to pick a segment (up to 30 s).
2. The server isolates the harmonic content, tracks the dominant pitch (pYIN), and cuts it into notes.
3. Notes are snapped to a 16th-note grid, RTTTL note lengths, a standard RTTTL tempo, and the
   c4–b7 range.
4. You get editable RTTTL, a preview, and `.m4r` / `.wav` downloads.

You can also paste any existing RTTTL and render it. Changing the tempo is one dropdown.

> Works best on tracks where one instrument clearly carries the melody. Expect to touch up the
> RTTTL by hand on busy arrangements. Auto tempo detection can land on double or half speed;
> pick the tempo yourself if it sounds off.

## Run it

```bash
docker compose up -d
# open http://localhost:8000
```

`compose.yaml` pulls `ghcr.io/spicylimes/retro-ringtone-generator:latest`. In Portainer, create a
stack and paste the same file. Change the host port on the left of `8000:8000` if needed.

| Variable | Default | Purpose |
|---|---|---|
| `MAX_UPLOAD_MB` | `60` | Largest upload accepted |
| `MAX_CONCURRENT_CONVERSIONS` | `1` | Conversions are CPU-heavy; extra requests wait |

The compose file caps the container at 2 CPUs and 2 GB of RAM. A 30-second segment takes roughly
10–20 seconds on a modest 4-core CPU. No GPU is needed.

## Set it as an iPhone ringtone

Download the `.m4r`, save it to Files, open it in GarageBand and choose **Share → Ringtone**.
iOS limits ringtones to 40 seconds.

## Development

```bash
docker build --target test -t rrg:test . && docker run --rm rrg:test   # run the tests
docker build -t rrg . && docker run --rm -p 8000:8000 rrg               # run the app
```

Code layout (`app/`):

| Module | Job |
|---|---|
| `audio_io.py` | Decode and trim the upload with ffmpeg |
| `melody.py` | Find the melody line (the swappable piece) |
| `quantizer.py` | Fit raw notes to RTTTL's grid, lengths and range |
| `rtttl.py` | Parse and encode RTTTL |
| `render.py` | Square-wave synth, WAV and `.m4r` output |
| `main.py` | FastAPI endpoints and the static UI |

Dependencies are pinned in `requirements*.txt`, compiled from `requirements*.in` with
`uv pip compile`. Pushes to `main` run the tests and publish the image to GHCR.

Early planning notes are in [`docs/`](docs/). This README describes the current design.

## License

MIT. See [LICENSE](LICENSE).
