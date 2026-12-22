import { useAvatarStore } from "../store.js";

const MODE_LABEL = {
  idle: "🤖 အသင့်",
  listening: "🎙 နားထောင်နေတယ်",
  thinking: "⏳ စဉ်းစားနေတယ်",
  speaking: "🔊 ပြောနေတယ်",
};

export default function StatusPill() {
  const connected = useAvatarStore((state) => state.connected);
  const enabled = useAvatarStore((state) => state.enabled);
  const mode = useAvatarStore((state) => state.mode);
  const speaking = useAvatarStore((state) => state.speaking);
  const effective = enabled ? (speaking ? "speaking" : mode) : "idle";
  const label = enabled
    ? MODE_LABEL[effective] || MODE_LABEL.idle
    : "🤖 My Robots ကို Start လုပ်ပါ";
  return (
    <div className="status-wrap">
      <div className={`status-pill mode-${effective}${enabled ? "" : " disabled"}`}>
        <span className="dot" />
        {label}
      </div>
      <div className={`conn ${connected ? "ok" : "bad"}`}>
        {connected ? "● live" : "○ ပြန်ချိတ်နေတယ်…"}
      </div>
    </div>
  );
}
