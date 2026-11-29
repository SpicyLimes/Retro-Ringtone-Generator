"use strict";

const $ = (id) => document.getElementById(id);

const el = {
  file: $("file"), fileLabel: $("file-label"), editor: $("editor"), wave: $("wave"),
  play: $("play"), start: $("start"), length: $("length"), selInfo: $("sel-info"),
  bpm: $("bpm"), channels: $("channels"), octave: $("octave"), maxNotes: $("max-notes"), name: $("name"),
  convert: $("convert"), convertStatus: $("convert-status"),
  rtttl: $("rtttl"), toneVoice: $("tone-voice"), toneBpm: $("tone-bpm"), bpmDown: $("bpm-down"), bpmUp: $("bpm-up"),
  toneInfo: $("tone-info"),
  preview: $("preview"), dlM4r: $("dl-m4r"), dlFormat: $("dl-format"), dlOther: $("dl-other"),
  copy: $("copy"),
  toneStatus: $("tone-status"), player: $("player"),
};

const state = { file: null, ctx: null, buffer: null, peaks: null, start: 0, len: 30,
  source: null, playT0: 0, raf: 0 };

// ---------- helpers ----------
function setStatus(node, msg, isError = false) {
  node.textContent = msg;
  node.classList.toggle("error", isError);
}
function fmt(t) {
  const m = Math.floor(t / 60), s = (t - m * 60).toFixed(1).padStart(4, "0");
  return `${m}:${s}`;
}
async function errorText(res) {
  try {
    const body = await res.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) return body.detail.map((d) => d.msg).join("; ");
  } catch (_) { /* not JSON */ }
  return `Request failed (${res.status})`;
}
function duration() { return state.buffer ? state.buffer.duration : Infinity; }

// ---------- song loading + waveform ----------
el.file.addEventListener("change", async () => {
  const f = el.file.files[0];
  if (!f) return;
  stopPlayback();
  state.file = f;
  state.buffer = null;
  el.fileLabel.textContent = f.name;
  el.convert.disabled = false;
  el.editor.hidden = false;
  setStatus(el.convertStatus, "Loading waveform…");
  try {
    state.ctx = state.ctx || new (window.AudioContext || window.webkitAudioContext)();
    state.buffer = await state.ctx.decodeAudioData(await f.arrayBuffer());
    state.peaks = null;
    state.len = Math.min(30, Math.floor(state.buffer.duration));
    el.length.value = state.len;
    setSelection(0);
    setStatus(el.convertStatus, "");
  } catch (_) {
    setStatus(el.convertStatus,
      "This browser can't preview that file, but you can still type a start time and convert it.", true);
    drawWave();
  }
});

function computePeaks(width) {
  const data = state.buffer.getChannelData(0);
  const per = Math.max(1, Math.floor(data.length / width));
  const peaks = new Float32Array(width);
  for (let x = 0; x < width; x++) {
    let max = 0;
    const end = Math.min(data.length, (x + 1) * per);
    for (let i = x * per; i < end; i += 4) max = Math.max(max, Math.abs(data[i]));
    peaks[x] = max;
  }
  return peaks;
}

function drawWave(playhead) {
  const c = el.wave, dpr = window.devicePixelRatio || 1;
  const w = Math.round(c.clientWidth * dpr), h = Math.round(c.clientHeight * dpr);
  if (c.width !== w || c.height !== h) { c.width = w; c.height = h; state.peaks = null; }
  const g = c.getContext("2d");
  g.clearRect(0, 0, w, h);
  if (!state.buffer) return;
  if (!state.peaks || state.peaks.length !== w) state.peaks = computePeaks(w);
  const css = getComputedStyle(document.documentElement);
  const dur = state.buffer.duration;
  const x0 = (state.start / dur) * w, x1 = ((state.start + state.len) / dur) * w;
  g.fillStyle = css.getPropertyValue("--sel");
  g.fillRect(x0, 0, x1 - x0, h);
  for (let x = 0; x < w; x++) {
    const inSel = x >= x0 && x <= x1;
    g.fillStyle = inSel ? css.getPropertyValue("--accent") : css.getPropertyValue("--muted");
    const ph = Math.max(1, state.peaks[x] * h * 0.9);
    g.fillRect(x, (h - ph) / 2, 1, ph);
  }
  g.fillStyle = css.getPropertyValue("--accent");
  g.fillRect(x0, 0, 2 * dpr, h);
  g.fillRect(x1 - 2 * dpr, 0, 2 * dpr, h);
  if (playhead !== undefined) {
    g.fillStyle = "#fff";
    g.fillRect((playhead / dur) * w, 0, 1.5 * dpr, h);
  }
}

function setSelection(start) {
  const maxStart = Math.max(0, duration() - state.len);
  state.start = Math.min(Math.max(0, start), maxStart);
  el.start.value = state.start.toFixed(1);
  el.selInfo.textContent = state.buffer
    ? `${fmt(state.start)} – ${fmt(state.start + state.len)} of ${fmt(duration())}` : "";
  drawWave();
}

// Drag the window: grab inside it to slide, tap outside to centre it there.
let drag = null;
el.wave.addEventListener("pointerdown", (e) => {
  if (!state.buffer) return;
  const rect = el.wave.getBoundingClientRect();
  const t = ((e.clientX - rect.left) / rect.width) * duration();
  const inside = t >= state.start && t <= state.start + state.len;
  drag = { offset: inside ? t - state.start : state.len / 2 };
  if (!inside) setSelection(t - drag.offset);
  el.wave.setPointerCapture(e.pointerId);
  stopPlayback();
});
el.wave.addEventListener("pointermove", (e) => {
  if (!drag) return;
  const rect = el.wave.getBoundingClientRect();
  setSelection(((e.clientX - rect.left) / rect.width) * duration() - drag.offset);
});
el.wave.addEventListener("pointerup", () => { drag = null; });
el.wave.addEventListener("pointercancel", () => { drag = null; });
window.addEventListener("resize", () => drawWave());

el.start.addEventListener("change", () => setSelection(parseFloat(el.start.value) || 0));
el.length.addEventListener("change", () => {
  const cap = Math.min(30, Math.floor(duration()));
  state.len = Math.min(cap, Math.max(3, parseInt(el.length.value, 10) || 30));
  el.length.value = state.len;
  setSelection(state.start);
});

// ---------- segment playback ----------
function stopPlayback() {
  if (state.source) { try { state.source.stop(); } catch (_) { /* already stopped */ } }
  state.source = null;
  cancelAnimationFrame(state.raf);
  el.play.textContent = "▶ Play segment";
  drawWave();
}
el.play.addEventListener("click", async () => {
  if (state.source) return stopPlayback();
  if (!state.buffer) return;
  await state.ctx.resume();
  const src = state.ctx.createBufferSource();
  src.buffer = state.buffer;
  src.connect(state.ctx.destination);
  src.onended = () => { if (state.source === src) stopPlayback(); };
  src.start(0, state.start, state.len);
  state.source = src;
  state.playT0 = state.ctx.currentTime;
  el.play.textContent = "■ Stop";
  const tick = () => {
    drawWave(state.start + (state.ctx.currentTime - state.playT0));
    state.raf = requestAnimationFrame(tick);
  };
  tick();
});

// ---------- convert ----------
el.convert.addEventListener("click", async () => {
  if (!state.file) return;
  stopPlayback();
  const form = new FormData();
  form.append("file", state.file);
  form.append("start", el.start.value || "0");
  form.append("duration", String(state.len));
  form.append("bpm", el.bpm.value || "0");
  form.append("octave_shift", el.octave.value);
  form.append("max_notes", el.maxNotes.value || "0");
  form.append("name", el.name.value);
  form.append("channels", el.channels.value);
  el.convert.disabled = true;
  setStatus(el.convertStatus, "Uploading and finding the melody… this can take a minute.");
  try {
    const res = await fetch("/api/convert", { method: "POST", body: form });
    if (!res.ok) throw new Error(await errorText(res));
    const r = await res.json();
    el.rtttl.value = r.rtttl;
    syncToneBpm();
    setStatus(el.convertStatus,
      `Done: ${r.notes} notes${r.channels > 1 ? ` on ${r.channels} channels` : ""}, ` +
      `${r.seconds}s at ${r.bpm} BPM (detected ${r.detected_bpm}).`);
    el.rtttl.scrollIntoView({ behavior: "smooth", block: "center" });
  } catch (err) {
    setStatus(el.convertStatus, err.message, true);
  } finally {
    el.convert.disabled = false;
  }
});

// ---------- ringtone: tempo, preview, download ----------
// Each channel is one RTTTL line; the server plays every channel at the first line's tempo.
const BPM_RE = /^([^:\n]*:[^:\n]*\bb\s*=\s*)(\d+)/i;
const HEADER_RE = /^([^:\n]*:)([^:\n]*)(?=:)/;
function syncToneBpm() {
  const m = el.rtttl.value.trim().match(BPM_RE);
  el.toneBpm.value = m ? m[2] : "";
}
function setToneBpm(b) {
  b = Math.min(900, Math.max(20, Math.round(b)));
  if (!Number.isFinite(b)) return;
  el.toneBpm.value = String(b);
  el.rtttl.value = el.rtttl.value.split("\n").map((line) => {
    if (BPM_RE.test(line)) return line.replace(BPM_RE, `$1${b}`);
    return line.replace(HEADER_RE, (_, a, d) => `${a}${d.trim() ? d.trim() + "," : ""}b=${b}`);
  }).join("\n");
}
el.rtttl.addEventListener("input", syncToneBpm);
el.toneBpm.addEventListener("change", () => setToneBpm(parseFloat(el.toneBpm.value)));
el.bpmDown.addEventListener("click", () => setToneBpm((parseFloat(el.toneBpm.value) || 100) - 2));
el.bpmUp.addEventListener("click", () => setToneBpm((parseFloat(el.toneBpm.value) || 100) + 2));

async function renderTone(format) {
  const text = el.rtttl.value.trim();
  if (!text) { setStatus(el.toneStatus, "Convert a song or paste an RTTTL first.", true); return null; }
  setStatus(el.toneStatus, "Rendering…");
  const res = await fetch("/api/render", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rtttl: text, format, tone: el.toneVoice.value }),
  });
  if (!res.ok) { setStatus(el.toneStatus, await errorText(res), true); return null; }
  const secs = res.headers.get("X-Ringtone-Seconds");
  el.toneInfo.textContent = secs ? `${parseFloat(secs).toFixed(1)}s` : "";
  const name = (res.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/);
  setStatus(el.toneStatus, "");
  return { blob: await res.blob(), filename: name ? name[1] : `ringtone.${format}` };
}

el.preview.addEventListener("click", async () => {
  if (!el.player.paused) { el.player.pause(); el.preview.textContent = "▶ Preview"; return; }
  const r = await renderTone("wav");
  if (!r) return;
  if (el.player.src) URL.revokeObjectURL(el.player.src);
  el.player.src = URL.createObjectURL(r.blob);
  el.player.onended = () => { el.preview.textContent = "▶ Preview"; };
  await el.player.play();
  el.preview.textContent = "■ Stop";
});

async function download(format) {
  const r = await renderTone(format);
  if (!r) return;
  const a = document.createElement("a");
  a.href = URL.createObjectURL(r.blob);
  a.download = r.filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}
el.dlM4r.addEventListener("click", () => download("m4r"));
el.dlOther.addEventListener("click", () => download(el.dlFormat.value));

el.copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(el.rtttl.value);
    setStatus(el.toneStatus, "Copied.");
  } catch (_) {
    el.rtttl.select();
    setStatus(el.toneStatus, "Select-all done; copy with your keyboard.", true);
  }
});
