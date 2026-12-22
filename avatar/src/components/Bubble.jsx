import { useAvatarStore } from "../store.js";

// Bottom caption: the AI's spoken reply sits in a subtitle-style bar at the
// very bottom of the stage, while the user's heard line stays as a small
// pill just above it.  The whole subtitle system is hidden unless the user
// turns it on in ⚙️ Settings (store.settings.subtitles).  The caption is
// keyed on the text so every new reply replays the slide-in animation.
export default function Bubble() {
  const subtitles = useAvatarStore((state) => state.settings.subtitles);
  const text = useAvatarStore((state) => state.text);
  const heard = useAvatarStore((state) => state.heard);
  if (!subtitles || (!text && !heard)) return null;
  return (
    <div className="caption-wrap">
      {heard ? (
        <div className="heard-pill" title={heard}>
          <span className="heard-icon">🎙</span>
          <span className="heard-text">{heard}</span>
        </div>
      ) : null}
      {text ? (
        <div className="caption-bar" key={text}>
          <span className="caption-badge">🤖 AI</span>
          <p className="caption-text">{text}</p>
        </div>
      ) : null}
    </div>
  );
}
