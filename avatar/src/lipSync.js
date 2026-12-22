// Lip-sync from the existing /pcm stream (s16le mono 24 kHz TTS audio — the
// same stream the LAN page plays).  The audio is NEVER played here: no
// AudioContext, so browsers never block it behind an autoplay gesture and the
// viewer stays silent (sound still comes from the Mac speakers / LAN page).
//
// The TTS publishes whole sentences at once, so every chunk is sliced into
// 40 ms analysis frames and scheduled on the performance.now() clock; the
// avatar asks for the level of "now" on every animation frame.

const SAMPLE_RATE = 24000;
const FRAME_SEC = 0.04;
const FRAME_SAMPLES = Math.round(SAMPLE_RATE * FRAME_SEC);
const RETRY_MS = 1500;
const MAX_FRAMES = 500; // ~20 s of future audio at most

let timeline = []; // [{ start, end, level }] in performance.now() seconds
let cursor = 0;
let lastActiveAt = -1;
let stopped = false;
let controller = null;
let retryTimer = null;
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

function pushChunk(bytes) {
  const count = Math.floor(bytes.length / 2);
  if (count <= 0) return;
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const now = performance.now() / 1000;
  if (cursor < now) cursor = now; // first chunk / after a pause: start now
  for (let offset = 0; offset < count; offset += FRAME_SAMPLES) {
    const end = Math.min(count, offset + FRAME_SAMPLES);
    let sum = 0;
    for (let i = offset; i < end; i++) {
      const sample = view.getInt16(i * 2, true) / 32768;
      sum += sample * sample;
    }
    const rms = Math.sqrt(sum / Math.max(1, end - offset));
    timeline.push({ start: cursor, end: cursor + FRAME_SEC, level: rmsToLevel(rms) });
    cursor += FRAME_SEC;
  }
  if (timeline.length > MAX_FRAMES) timeline = timeline.slice(-MAX_FRAMES);
}

export function getMouthLevel() {
  const now = performance.now() / 1000;
  while (timeline.length && timeline[0].end <= now) timeline.shift();
  let level = 0;
  const head = timeline[0];
  if (head && head.start <= now) level = head.level;
  if (level > 0.035) lastActiveAt = now;
  // Handy for debugging / automated checks in the browser console.
  if (typeof window !== "undefined") window.__avatarLevel = level;
  return level;
}

export function isSpeaking() {
  return performance.now() / 1000 - lastActiveAt < 0.35;
}

async function connect() {
  debug.connects += 1;
  controller = new AbortController();
  try {
    const response = await fetch("/pcm", {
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
