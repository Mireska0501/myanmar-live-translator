import { useAvatarStore } from "../store.js";

export default function Bubble() {
  const text = useAvatarStore((state) => state.text);
  const heard = useAvatarStore((state) => state.heard);
  if (!text && !heard) return null;
  return (
    <div className="bubble-wrap">
      {heard ? <div className="bubble-heard">🎙 {heard}</div> : null}
      {text ? <div className="bubble-reply">{text}</div> : null}
    </div>
  );
}
