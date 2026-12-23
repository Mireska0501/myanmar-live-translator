import { create } from "zustand";

// Viewer settings live in localStorage (browser-local, survive reloads).
//   subtitles – show the bottom caption (AI reply bar + heard pill);
//               OFF by default — turn it on from the ⚙️ Settings panel.
//   model     – VRM file name picked in ⚙️ Settings (null = server default).
const SETTINGS_KEY = "avatar_settings_v1";
const DEFAULT_SETTINGS = { subtitles: false, model: null };

function loadSettings() {
  try {
    const raw = localStorage.getItem(SETTINGS_KEY);
    if (!raw) return { ...DEFAULT_SETTINGS };
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return { ...DEFAULT_SETTINGS };
    return {
      ...DEFAULT_SETTINGS,
      subtitles: Boolean(parsed.subtitles),
      model: typeof parsed.model === "string" && parsed.model ? parsed.model : null,
    };
  } catch (error) {
    return { ...DEFAULT_SETTINGS };
  }
}

function saveSettings(settings) {
  try {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  } catch (error) {
    /* private mode / storage blocked: keep the in-memory value */
  }
}

// State pushed by the Python side over /events (server-sent events).
//   enabled  – a My Robots session is running
//   mode     – "idle" | "listening" | "thinking"
//   emotion  – "neutral" | "happy" | "sad" | "angry" | "surprised" | "relaxed"
//   text     – the robot's Burmese reply (subtitle caption)
//   heard    – what the user said / typed (small pill above the caption)
// `speaking` is derived locally from the /pcm audio (see lipSync.js).
export const useAvatarStore = create((set) => ({
  connected: false,
  enabled: false,
  mode: "idle",
  emotion: "neutral",
  text: "",
  heard: "",
  speaking: false,
  settings: loadSettings(),
  reaction: null,
  cameraResetSeq: 0,
  resetCamera: () => set((state) => ({ cameraResetSeq: state.cameraResetSeq + 1 })),
  // Poke reaction: speech-bubble text (+ optional voice clip URL). The viewer
  // drives the expression/gesture from `reaction.kind` for ~1.8 s; `emotion`
  // (from the LLM's mood tag, tier 3) overrides the expression when set, and
  // `source` is "canned" (instant line) or "llm" (server-written reply).
  // Returns the new reaction id so async replies can detect a newer poke.
  triggerReaction: (kind, text, url, extra = {}) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    set({
      reaction: {
        id,
        kind: String(kind || "body"),
        text: String(text || ""),
        url: url || null,
        emotion: typeof extra.emotion === "string" ? extra.emotion : "",
        source: extra.source === "llm" ? "llm" : "canned",
      },
    });
    return id;
  },
  clearReaction: (id) =>
    set((state) =>
      state.reaction && state.reaction.id === id ? { reaction: null } : state
    ),
  setSpeaking: (speaking) => set({ speaking }),
  setConnected: (connected) => set({ connected }),
  setSetting: (key, value) =>
    set((state) => {
      if (!(key in DEFAULT_SETTINGS)) return state;
      const next = key === "model" ? (value ? String(value) : null) : Boolean(value);
      const settings = { ...state.settings, [key]: next };
      saveSettings(settings);
      return { settings };
    }),
  apply: (msg) =>
    set({
      enabled: Boolean(msg.enabled),
      mode: typeof msg.mode === "string" ? msg.mode : "idle",
      emotion: typeof msg.emotion === "string" ? msg.emotion : "neutral",
      text: typeof msg.text === "string" ? msg.text : "",
      heard: typeof msg.heard === "string" ? msg.heard : "",
    }),
}));

export function startEvents() {
  let source = null;
  let closed = false;

  const connect = () => {
    if (closed) return;
    source = new EventSource("/events");
    source.onopen = () => useAvatarStore.getState().setConnected(true);
    source.onmessage = (event) => {
      try {
        useAvatarStore.getState().apply(JSON.parse(event.data));
      } catch (error) {
        /* ignore malformed event */
      }
    };
    source.onerror = () => {
      // EventSource reconnects on its own; just reflect the state.
      useAvatarStore.getState().setConnected(false);
    };
  };

  connect();
  return () => {
    closed = true;
    if (source) source.close();
  };
}
