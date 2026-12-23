import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useAvatarStore } from "../store.js";

// Screen-space Y (px) of the top of the avatar's head, projected through the
// live camera, so the bubble always floats just above the head — whatever
// the camera framing / zoom / orbit.  Null when the model is not ready yet.
function headTopY() {
  try {
    const vrm = window.__avatarVrm;
    const cam = window.__avatarCamera;
    if (!vrm || !cam) return null;
    const head = vrm.humanoid?.getNormalizedBoneNode("head");
    if (!head) return null;
    const pos = head.position.clone();
    head.getWorldPosition(pos);
    pos.y += 0.2; // ears / top of the hair (head bone sits at the neck top)
    pos.project(cam);
    return Math.round(((1 - pos.y) / 2) * window.innerHeight);
  } catch (error) {
    return null;
  }
}

// Small speech bubble shown when the avatar is poked (head / face / body).
// Auto-hides after ~2.6 s; the viewer's Avatar.jsx drives the matching
// expression + body reaction from `reaction.kind`.  A canned line appears
// instantly; when the server's LLM reply arrives (tier 3) the bubble text is
// replaced with a new id (animation + timer restart) and styled `.poke-llm`.
export default function ReactionBubble() {
  const reaction = useAvatarStore((state) => state.reaction);
  const clearReaction = useAvatarStore((state) => state.clearReaction);
  const id = reaction?.id || null;
  const text = reaction?.text || "";
  const bubbleRef = useRef(null);
  const [top, setTop] = useState(null);

  useEffect(() => {
    if (!id) return undefined;
    const timer = window.setTimeout(() => clearReaction(id), 2600);
    return () => window.clearTimeout(timer);
  }, [id, clearReaction]);

  // Place the bubble just above the avatar's head (measured after render so
  // multi-line replies still fit); keep it there if the window is resized.
  useLayoutEffect(() => {
    if (!id) return undefined;
    const place = () => {
      const el = bubbleRef.current;
      const head = headTopY();
      if (!el || head === null) {
        setTop(null);
        return;
      }
      const height = el.offsetHeight || 44;
      setTop(Math.max(8, head - height - 14));
    };
    place();
    window.addEventListener("resize", place);
    return () => window.removeEventListener("resize", place);
  }, [id, text]);

  if (!reaction?.text) return null;
  const llm = reaction.source === "llm";
  return (
    <div
      ref={bubbleRef}
      className={`poke-bubble poke-${reaction.kind}${llm ? " poke-llm" : ""}`}
      key={reaction.id}
      role="status"
      aria-live="polite"
      style={top === null ? undefined : { top: `${top}px` }}
    >
      {reaction.text}
    </div>
  );
}
