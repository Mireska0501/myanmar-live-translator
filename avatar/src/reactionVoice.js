// Short reaction clips (poke replies) played right in the browser — unlike
// the robot's own TTS (which goes to the Mac speakers / LAN stream), these
// tiny cached WAVs play through the viewer so the avatar can react to a
// click on any device.  The clip's loudness feeds lipSync.js as an external
// mouth level so the lips move with the reaction voice.
import { setReactionLevel } from "./lipSync.js";

const debug = { plays: 0, lastUrl: "", lastError: "" };
if (typeof window !== "undefined") window.__avatarReactionAudio = debug;

let context = null;
let raf = 0;
let currentAudio = null;

export function unlockAudio() {
  try {
    const Ctor = window.AudioContext || window.webkitAudioContext;
    if (!Ctor) return null;
    if (!context) context = new Ctor();
    if (context.state === "suspended") context.resume().catch(() => {});
    return context;
  } catch (error) {
    debug.lastError = String(error?.message || error);
    return null;
  }
}

export function stopReactionVoice() {
  if (raf) cancelAnimationFrame(raf);
  raf = 0;
  if (currentAudio) {
    try {
      currentAudio.pause();
    } catch (error) {
      /* ignore */
    }
    currentAudio = null;
  }
  setReactionLevel(0);
}

// No voice clip available (e.g. LLM reply when TTS is off): move the mouth
// for a short while so the bubble text still looks "spoken".
export function flutterReaction(seconds = 1.2) {
  stopReactionVoice();
  const startedAt = performance.now() / 1000;
  const tick = () => {
    const t = performance.now() / 1000 - startedAt;
    if (t >= seconds) {
      raf = 0;
      setReactionLevel(0);
      return;
    }
    setReactionLevel(0.45 + 0.3 * Math.abs(Math.sin(t * 14)));
    raf = requestAnimationFrame(tick);
  };
  raf = requestAnimationFrame(tick);
}

export async function playReaction(url) {
  if (!url) return false;
  stopReactionVoice();
  const audio = new Audio(url);
  audio.preload = "auto";
  currentAudio = audio;
  debug.lastUrl = url;

  let analyser = null;
  let data = null;
  const ctx = unlockAudio();
  if (ctx) {
    try {
      const source = ctx.createMediaElementSource(audio);
      analyser = ctx.createAnalyser();
      analyser.fftSize = 512;
      data = new Uint8Array(analyser.fftSize);
      source.connect(analyser);
      analyser.connect(ctx.destination);
    } catch (error) {
      analyser = null;
      debug.lastError = String(error?.message || error);
    }
  }

  const stop = () => {
    if (raf) cancelAnimationFrame(raf);
    raf = 0;
    setReactionLevel(0);
    if (currentAudio === audio) currentAudio = null;
  };
  audio.onended = stop;
  audio.onerror = () => {
    debug.lastError = `audio error: ${url}`;
    stop();
  };

  try {
    await audio.play();
  } catch (error) {
    debug.lastError = String(error?.message || error);
    stop();
    return false;
  }
  debug.plays += 1;
  debug.lastError = "";

  const startedAt = performance.now() / 1000;
  const tick = () => {
    if (audio.paused || audio.ended) {
      stop();
      return;
    }
    if (analyser) {
      analyser.getByteTimeDomainData(data);
      let sum = 0;
      for (let i = 0; i < data.length; i++) {
        const v = (data[i] - 128) / 128;
        sum += v * v;
      }
      const rms = Math.sqrt(sum / data.length);
      const level = rms < 0.004 ? 0 : Math.min(1, Math.pow(Math.min(1, rms * 4.5), 0.8));
      setReactionLevel(level);
    } else {
      // No WebAudio analyser: fall back to a gentle synthetic flutter.
      const t = performance.now() / 1000 - startedAt;
      setReactionLevel(0.45 + 0.3 * Math.abs(Math.sin(t * 14)));
    }
    raf = requestAnimationFrame(tick);
  };
  raf = requestAnimationFrame(tick);
  return true;
}
