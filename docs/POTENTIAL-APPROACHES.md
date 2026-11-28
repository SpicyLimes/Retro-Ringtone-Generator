## Workflow

> *Note:* Users should be directed to upload an instrumental version of the song track they wish to convert to make it easier to parse.

1. Load audio file (`.wav`, `.mp3`, `.flac`, etc.)
2. Trim to 30 seconds
3. Analyze pitch
4. Generate monophonic note sequence
5. Export as MIDI
6. Convert to iPhone ringtone (`.m4r`)
7. Package into a web UI

Python libraries:

- `librosa`
- `pretty_midi`
- `mido`
- `ffmpeg`
- `pydub`

## Three Possible Approaches

### Approach 1: Dominant Melody Extraction

Use a library to detect the strongest melody line.

Input:

```
MP3
```

Output:

```
MIDI melody
```

---

### Approach 2: AI Stem Separation First

Use:

- [Demucs](https://github.com/facebookresearch/demucs?utm_source=chatgpt.com)
- [Spleeter](https://github.com/deezer/spleeter?utm_source=chatgpt.com)

Workflow:

```
Song 
↓
Separate stems 
↓
Vocals 
↓
Pitch detection 
↓
MIDI 
↓
Monophonic ringtone
```

---

### Approach 3: Retro Nokia-Style Generator

Workflow:

```
Song 
↓
Extract chorus 
↓
Detect dominant melody 
↓
Reduce to 8-16 notes 
↓
Export RTTTL 
↓
Export MIDI 
↓
Export M4R
```

---

## iPhone Compatibility

### Option A: Audio-Based Ringtone

Generate the monophonic melody as audio:

```
beep beep beep
```

Export as:

```
.m4r
```

### Option B: MIDI + Audio Render

Generate MIDI:

```
song.mid
```

Then render it using a simple square-wave synth:

```
song.m4r
```