# Retro Ringtone Generator — Feasibility & Design Spec

**Date:** 2026-06-24
**Status:** Feasibility scoping (pre-implementation)
**Goal of this document:** Map the complexity of converting an uploaded instrumental song into a
monophonic, Nokia-style ringtone, and define a low-risk build order to a working prototype.

---

## 1. Summary

Convert an uploaded audio file (ideally an instrumental or melody-isolated track) into a
monophonic, "retro phone" ringtone in the era-appropriate formats (RTTTL, monophonic MIDI,
and a renderable `.m4r` for iPhone).

The pipeline is a five-stage sequence whose difficulty is **very unevenly distributed**. The
plumbing (decode, encode, render) is trivial-to-easy with mature libraries. The entire risk and
~80% of the effort live in **one stage: extracting a single clean melody line from polyphonic
audio.** This document's central conclusion is that *project difficulty is almost entirely a
function of how clean the input to the pitch tracker is* — which is what motivates accepting
instrumental uploads and, optionally, AI stem separation.

---

## 2. Pipeline & Complexity Map

| Stage | Description | Difficulty | Notes |
|-------|-------------|------------|-------|
| 1 | Load / decode / trim to ~30s | 🟢 Trivial | `pydub` + `ffmpeg`. Hours of work. |
| 2 | **Extract melody (mono note line)** | 🔴 **Hard** | The whole project. Polyphonic → monophonic is unsolved in general. |
| 3 | Quantize to retro constraints | 🟡 Moderate | Snap to scale + timing grid, reduce to ~8–16 notes. Tuning-heavy. |
| 4 | Encode to MIDI / RTTTL | 🟢 Easy | `pretty_midi`, `mido`; RTTTL is a text format. |
| 5 | Render to audio / `.m4r` | 🟢 Easy | Square-wave synth + `ffmpeg`. |
| (6) | Web UI wrapper | 🟢 Easy, deferred | Bolt on last, only after audio output is good. |

### Why Stage 2 is the crux

A song is many simultaneous notes (chords, bass, drums, vocals); a monophonic ringtone is one
note at a time. Two sub-problems:

1. **Which instrument carries the tune?** Usually the vocal/lead melody. This is why accepting
   instrumentals or performing stem separation matters so much — it answers this question for you.
2. **Pitch + note boundaries over time.** Monophonic pitch tracking (`librosa.pyin`, CREPE) is
   reasonably reliable on a *clean isolated melody* and quite unreliable on a *full mix*.

**Key insight:** Stage 2's difficulty collapses when the input is clean. Stem separation and
"upload an instrumental" are both strategies to make Stage 2 easy rather than hard.

---

## 3. Approaches Considered

- **Approach 1 — Dominant melody from full mix.** Lowest effort; worst and least predictable
  quality. Full mixes confuse pitch trackers. Good for *cheap concept validation*, not for final
  quality.
- **Approach 2 — AI stem separation first (Demucs / Spleeter) → vocal/lead stem → pitch track.**
  Higher upfront effort (heavyweight ML dependency, large model, slow on CPU) but the path that
  actually works. The same pitch-tracking code from Approach 1 is reused on a cleaner input.
- **Approach 3 — "Retro generator."** Not a distinct approach; it is Approach 1 or 2 **plus** the
  Stage 3 retro-quantization step, which is wanted regardless.

**Recommendation:** Treat Stage 3 quantization as always-on. Choose between Approach 1 and 2
*empirically*, based on the quality you observe in Milestone 1 on your own songs.

---

## 4. Recommended Build Order (de-risked)

The build order front-loads the shared, low-risk plumbing and gets a fast go/no-go signal on the
risky melody-extraction step before investing in heavy dependencies.

### Milestone 0 — Plumbing skeleton (~½–1 day)
Load → trim 30s → **hardcoded** note sequence → export MIDI + RTTTL → render `.m4r`.
Proves the entire *output* half end-to-end with zero melody-extraction risk. Build first
regardless of chosen approach; Stages 4–5 are shared by everything.

### Milestone 1 — Naive melody from full mix (~1–2 days on top of M0)
`librosa.pyin` on the trimmed audio → quantize → feed the skeleton. First true "working
prototype" by ~day 2–3. Expect output to be recognizable maybe 30–50% of the time on real
polyphonic songs. Purpose: **cheapest possible validation** and a map of where quality breaks.

### Milestone 2 — Stem separation first (~2–4 days on top of M1)
Mostly environment wrestling, not code. Demucs: large model download, slow on CPU (minutes/song),
fast on GPU. Code is a few lines — separate stems, take vocal/lead, run the **same** pitch tracker
from M1. Quality jumps from "sometimes recognizable" to "usually recognizable." May be skippable
when the user uploads an already-isolated instrumental/melody.

### Milestone 3 — Retro quantization polish (~2–4 days, open-ended)
Snap to musical key, pick the catchiest segment (chorus detection), reduce to 8–16 notes, clean
octave jumps. This is where "technically works" becomes "sounds like a Nokia ringtone of the
song." Tuning work — an afternoon to a month depending on taste.

### Deferred — Web UI
Bolt on last, only once the audio pipeline produces something good. A UI around a bad melody
extractor is wasted effort.

### Effort summary

| Path | Time to first working output | Time to "sounds good" |
|------|------------------------------|------------------------|
| Plumbing only (M0) | ½–1 day | n/a |
| Full-mix melody (M0+M1) | 2–3 days | rarely alone |
| Stem-sep melody (M0+M1+M2) | 4–7 days | + M3 tuning |
| Full retro polish | — | 2–3 weeks part-time |

---

## 5. Proposed Component Boundaries

Each unit has one purpose, a clear interface, and is independently testable:

- **`audio_io`** — decode/trim. In: file path. Out: normalized mono waveform + sample rate.
- **`melody_extractor`** — the hard part, isolated behind one interface. In: waveform. Out: list
  of `(pitch_hz, start_s, duration_s)`. Swap implementations (full-mix pyin vs. stem-sep) without
  touching anything downstream.
- **`stem_separator`** (optional) — In: waveform. Out: isolated melody-bearing waveform. Feeds
  `melody_extractor`. Kept separate so it can be skipped for instrumental uploads.
- **`retro_quantizer`** — In: raw note list. Out: scale/grid-snapped, length-reduced note list.
- **`encoders`** — `to_midi`, `to_rtttl`. In: quantized notes. Out: bytes/text.
- **`renderer`** — In: MIDI or notes. Out: rendered audio → `.m4r` via ffmpeg.
- **`ui`** (deferred) — thin wrapper over the above.

The `melody_extractor` interface is the seam that lets Approach 1 and Approach 2 coexist and be
A/B compared.

---

## 6. Error Handling & Failure Modes

- **Garbage melody from full mix** — expected, not a crash. Mitigation: prefer instrumental
  uploads; offer stem separation; let users preview before export.
- **Pitch tracker octave errors / spurious notes** — clean in `retro_quantizer` (median
  smoothing, octave snapping, minimum note duration).
- **Unsupported / corrupt audio** — validate decode early in `audio_io`; clear error to user.
- **Demucs runtime cost** — make stem separation opt-in; cache results; document GPU vs. CPU.
- **Empty/silent segments** — detect and skip; fall back to a different 30s window.

---

## 7. Testing Strategy

- **Plumbing (Stages 1, 4, 5):** deterministic unit tests with known inputs/outputs (a fixed note
  list must produce a known RTTTL string and a valid MIDI/`.m4r`).
- **Quantizer (Stage 3):** property tests — output notes are in-scale, on-grid, count ≤ limit.
- **Melody extraction (Stage 2):** can't unit-test "sounds right." Use a small fixture set of
  songs with known melodies and **subjective listening review** plus simple sanity metrics
  (note count, pitch range). This is evaluation, not pass/fail testing.

---

## 8. Open Questions (for the implementation-planning stage)

- Target output priority: RTTTL vs. monophonic MIDI vs. `.m4r` first?
- Default to full-mix (Approach 1) or require/encourage instrumental uploads from day one?
- Is Demucs in scope for the first build, or a later add-on after M1 evaluation?
- Deployment target if/when a UI is added: simple local app vs. hosted web (affects whether heavy
  ML deps are acceptable).

---

## 9. Feasibility Verdict

**Feasible and well-bounded.** A *working* prototype is a few days; a prototype that reliably
makes ringtones you'd be proud to demo is a few weeks, with effort concentrated in Stages 2–3.
There is no hidden swamp beyond melody extraction — every other stage is supported by mature
libraries. Recommended next action: build **M0 → M1**, evaluate on real songs, and let the
observed quality decide whether to invest in stem separation (M2).
