# Retro Ringtone Generator

Turn an instrumental track into an early-2000s phone ringtone, exported as an iPhone **.m4r**,
**.mp3** / **.ogg** for Android, **.wav**, **MIDI** or **RTTTL** text. The default is the classic monophonic beeper: one square-wave note at a time.
An optional poly mode adds up to two more channels of notes under the melody.

## How it works

1. Upload an instrumental song and drag a window over the waveform to pick a segment (up to 30 s).
2. The server transcribes the notes with Spotify's [Basic Pitch](https://github.com/spotify/basic-pitch)
   (its ONNX model, CPU only) and keeps the highest line as the melody, skipping the bass.
   In poly mode (Options → Channels 2 or 3), quieter notes that sound with the melody fill the
   extra channels.
3. Notes are snapped to a 16th-note grid at the song's detected tempo, then fitted to RTTTL note
   lengths and the c4–b7 range. Pitch is only moved by octaves when it falls outside that range.
4. You get editable RTTTL (one line per channel, melody first), a preview, and downloads.
   Choose the **Beeper** (square) or **Synth** (soft FM, like 2003–05 poly phones) tone.

| Download | Use |
|---|---|
| `.m4r` | iPhone ringtone (capped at iOS's 40 s) |
| `.mp3`, `.ogg` | Android and most other phones |
| `.wav` | Uncompressed audio |
| `.mid` | MIDI, one track per channel (square lead or FM piano program, by tone) |
| `.txt` | The RTTTL text |

You can also paste any existing RTTTL and render it. Use the playback tempo − / + buttons to
speed a tone up or slow it down.

> Works best on tracks where one instrument clearly carries the melody. Expect to touch up the
> RTTTL by hand on busy arrangements. Auto tempo detection can land on double or half speed;
> if it does, enter the song's tempo under Options before converting.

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

On Android, copy the `.mp3` or `.ogg` into the phone's `Ringtones` folder, then pick it in
**Settings → Sound**.

## Development

```bash
docker build --target test -t rrg:test . && docker run --rm rrg:test   # run the tests
docker build -t rrg . && docker run --rm -p 8000:8000 rrg               # run the app
```

Code layout (`app/`):

| Module | Job |
|---|---|
| `audio_io.py` | Decode and trim the upload with ffmpeg |
| `melody.py` | Transcribe notes (Basic Pitch), split into melody + extra channels (the swappable piece) |
| `quantizer.py` | Fit raw notes to RTTTL's grid, lengths and range |
| `rtttl.py` | Parse and encode RTTTL (one line per channel) |
| `render.py` | Beeper / synth tones, channel mixing; WAV, `.m4r`, MP3, OGG and MIDI output |
| `main.py` | FastAPI endpoints and the static UI |

Dependencies are pinned in `requirements*.txt`, compiled from `requirements*.in` with
`uv pip compile`. `basic-pitch` is installed separately with `--no-deps` (see the Dockerfile) because
its metadata pins an old TensorFlow that the ONNX model doesn't need. Pushes to `main` run the tests and publish the image to GHCR.

Early planning notes are in [`docs/`](docs/). This README describes the current design.

## License

MIT. See [LICENSE](LICENSE). Basic Pitch is Apache-2.0 (Spotify).
