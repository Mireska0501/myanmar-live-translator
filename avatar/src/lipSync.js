// Lip-sync from the existing /pcm stream (s16le mono 24 kHz TTS audio — the
// same stream the LAN page plays).  The audio is NEVER played here: no
// AudioContext, so browsers never block it behind an autoplay gesture and the
// viewer stays silent (sound still comes from the Mac speakers / LAN page).
//
// The TTS publishes whole sentences at once, so every chunk is sliced into
// 40 ms analysis frames and scheduled on the performance.now() clock; the
// avatar asks for the mouth shape of "now" on every animation frame.
//
// Each frame yields three values (see getMouthShape):
//   level  – loudness 0..1 (gestures, "speaking" state, debug)
//   open   – how far the mouth opens 0..1 (boosted so quiet speech still shows)
//   round  – low-band / (low + high) energy ratio: high = rounded vowels
//            (oh / ou), low = spread vowels (ee / ih), ~0.7 = neutral (aa).
//
// The viewer fetches /pcm?rate=1: the original TTS speed, matching what the
// Mac speakers / virtual mic play (the LAN player gets the sped stream from
// plain /pcm — the speed slider only applies to the browser stream).

const SAMPLE_RATE = 24000;
const FRAME_SEC = 0.04;
const FRAME_SAMPLES = Math.round(SAMPLE_RATE * FRAME_SEC);
const RETRY_MS = 1500;
const LOW_HZ = 900; // split between rounded (low) and spread (high) energy
const LOW_ALPHA = 1 - Math.exp((-2 * Math.PI * LOW_HZ) / SAMPLE_RATE);
const OPEN_REF = 0.085; // RMS that opens the mouth fully (~median speech RMS)
const NEUTRAL_ROUND = 0.72;

let timeline = []; // [{ start, end, level, open, round }] in performance.now() seconds
let cursor = 0;
let lastActiveAt = -1;
let stopped = false;
let controller = null;
let retryTimer = null;
let lowState = 0; // one-pole low-pass filter memory (continuous across chunks)
// Extra mouth level from a short reaction clip played in the browser (see
// reactionVoice.js) — merged with the /pcm level so pokes lip-sync too.
let reactionLevel = 0;
let reactionActiveAt = -1;
// Diagnostics (browser console / automated checks).
const debug = {
  connects: 0,
  chunks: 0,
  bytes: 0,
  ends: 0,
  lastError: "",
  timeline: () => timeline.length,
  cursor: () => cursor,
};
if (typeof window !== "undefined") window.__avatarLip = debug;

function rmsToLevel(rms) {
  // Speech RMS is roughly 0.01 (quiet) .. 0.25 (loud); shape it for a mouth
  // that opens naturally on vowels and closes on pauses.
  if (rms < 0.004) return 0;
  return Math.min(1, Math.pow(Math.min(1, rms * 4.5), 0.8));
}

function rmsToOpen(rms) {
  if (rms < 0.004) return 0;
  return Math.min(1, Math.pow(Math.min(1, rms / OPEN_REF), 0.62));
}

function pushChunk(bytes) {
  const count = Math.floor(bytes.length / 2);
  if (count <= 0) return;
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const now = performance.now() / 1000;
  if (cursor < now) cursor = now; // first chunk / after a pause: start now
  for (let offset = 0; offset < count; offset += FRAME_SAMPLES) {
    const end = Math.min(count, offset + FRAME_SAMPLES);
    const n = Math.max(1, end - offset);
    let sum = 0;
    let lowSum = 0;
    let highSum = 0;
    for (let i = offset; i < end; i++) {
      const sample = view.getInt16(i * 2, true) / 32768;
      lowState += (sample - lowState) * LOW_ALPHA;
      const high = sample - lowState;
      sum += sample * sample;
      lowSum += lowState * lowState;
      highSum += high * high;
    }
    const rms = Math.sqrt(sum / n);
    const low = Math.sqrt(lowSum / n);
    const high = Math.sqrt(highSum / n);
    const round = rms < 0.004 ? NEUTRAL_ROUND : low / (low + high + 1e-6);
    timeline.push({
      start: cursor,
      end: cursor + FRAME_SEC,
      level: rmsToLevel(rms),
      open: rmsToOpen(rms),
      round,
    });
    cursor += FRAME_SEC;
  }
  // Never trim future frames here: TTS (Nara) synthesizes a whole reply
  // faster than real time, so a long reply arrives as one burst of 20 s+
  // scheduled ahead of the wall clock.  Dropping the newest frames would
  // skip the beginning of the reply and make the lips look seconds late
  // (and out of sync with the speaker, which plays every chunk).  Past
  // frames are popped in getMouthShape().
}

export function setReactionLevel(level) {
  const value = Math.max(0, Math.min(1, Number(level) || 0));
  reactionLevel = value;
  if (value > 0.035) reactionActiveAt = performance.now() / 1000;
  if (typeof window !== "undefined") window.__avatarReactionLevel = value;
}

export function getMouthShape() {
  const now = performance.now() / 1000;
  while (timeline.length && timeline[0].end <= now) timeline.shift();
  let level = 0;
  let open = 0;
  let round = NEUTRAL_ROUND;
  const head = timeline[0];
  if (head && head.start <= now) {
    level = head.level;
    open = head.open;
    round = head.round;
  }
  if (reactionLevel > 0.02) {
    level = Math.max(level, reactionLevel);
    if (reactionLevel >= open) {
      open = reactionLevel;
      // No audio frames for a browser clip: vary the shape a little so the
      // lips still look like they are speaking.
      round = 0.62 + 0.28 * (0.5 + 0.5 * Math.sin(now * 16));
    }
  }
  if (open > 0.035 || level > 0.035) lastActiveAt = now;
  const shape = { level, open, round };
  // Handy for debugging / automated checks in the browser console.
  if (typeof window !== "undefined") {
    window.__avatarLevel = level;
    window.__avatarMouth = shape;
  }
  return shape;
}

export function getMouthLevel() {
  return getMouthShape().level;
}

export function isSpeaking() {
  const now = performance.now() / 1000;
  if (reactionLevel > 0.02) return true;
  if (reactionActiveAt >= 0 && now - reactionActiveAt < 0.35) return true;
  return now - lastActiveAt < 0.35;
}

async function connect() {
  debug.connects += 1;
  controller = new AbortController();
  try {
    const response = await fetch("/pcm?rate=1", {
      cache: "no-store",
      signal: controller.signal,
    });
    if (!response.ok || !response.body) throw new Error(`pcm ${response.status}`);
    const reader = response.body.getReader();
    let carry = new Uint8Array(0);
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      debug.chunks += 1;
      debug.bytes += value.length;
      let bytes = value;
      if (carry.length) {
        const merged = new Uint8Array(carry.length + bytes.length);
        merged.set(carry);
        merged.set(bytes, carry.length);
        bytes = merged;
        carry = new Uint8Array(0);
      }
      if (bytes.length % 2) {
        carry = bytes.slice(bytes.length - 1);
        bytes = bytes.slice(0, bytes.length - 1);
      }
      if (bytes.length) pushChunk(bytes);
    }
  } catch (error) {
    /* stream closed (session ended) or server restarting */
    debug.lastError = String(error?.message || error);
  }
  debug.ends += 1;
  timeline = [];
  cursor = 0;
  lowState = 0;
  if (!stopped) retryTimer = setTimeout(connect, RETRY_MS);
}

export function startLipSync() {
  stopped = false;
  connect();
  return () => {
    stopped = true;
    if (retryTimer) clearTimeout(retryTimer);
    if (controller) controller.abort();
  };
}
