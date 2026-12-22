import { create } from "zustand";

// State pushed by the Python side over /events (server-sent events).
//   enabled  – a My Robots session is running
//   mode     – "idle" | "listening" | "thinking"
//   emotion  – "neutral" | "happy" | "sad" | "angry" | "surprised" | "relaxed"
//   text     – the robot's Burmese reply (bubble)
//   heard    – what the user said / typed (small bubble line)
// `speaking` is derived locally from the /pcm audio (see lipSync.js).
export const useAvatarStore = create((set) => ({
  connected: false,
  enabled: false,
  mode: "idle",
  emotion: "neutral",
  text: "",
  heard: "",
  speaking: false,
  setSpeaking: (speaking) => set({ speaking }),
  setConnected: (connected) => set({ connected }),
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
