import { useState } from "react";
import { useAvatarStore } from "../store.js";
import ModelPicker from "./ModelPicker.jsx";

// Top-right ⚙️ settings panel:
//   💬 subtitles – AI reply caption bar + heard pill (OFF by default);
//   🎭 avatar model – pick a `.cache/avatar/*.vrm` model or upload a new one.
// Both choices are saved in localStorage.
export default function Settings({ config, onConfig }) {
  const [open, setOpen] = useState(false);
  const subtitles = useAvatarStore((state) => state.settings.subtitles);
  const setSetting = useAvatarStore((state) => state.setSetting);
  const resetCamera = useAvatarStore((state) => state.resetCamera);
  return (
    <div className="settings-wrap">
      <div className="settings-bar">
        <a
          className="donate-btn"
          href="https://donate-win.netlify.app/"
          target="_blank"
          rel="noopener noreferrer"
          title="☕ လက်ဖက်ရည်တိုက်ရန် — donate-win.netlify.app"
          aria-label="☕ လက်ဖက်ရည်တိုက်ရန် (Donate)"
        >
          ☕ <span>လက်ဖက်ရည်တိုက်ရန်</span>
        </a>
        <button
          type="button"
          className={`settings-btn${open ? " open" : ""}`}
          onClick={() => setOpen((value) => !value)}
          aria-label="Settings"
          aria-expanded={open}
          title="Settings / ဆက်တင်"
        >
          ⚙️
        </button>
      </div>
      {open ? (
        <div className="settings-panel" role="dialog" aria-label="Settings">
          <div className="settings-title">ဆက်တင် · Settings</div>
          <div className="settings-row">
            <span className="settings-label">
              💬 စာတန်း
              <small>Show subtitles</small>
            </span>
            <button
              type="button"
              role="switch"
              aria-checked={subtitles}
              aria-label="Show subtitles"
              className={`switch${subtitles ? " on" : ""}`}
              onClick={() => setSetting("subtitles", !subtitles)}
            >
              <span className="switch-knob" />
            </button>
          </div>
          <div className="settings-divider" />
          <div className="settings-label">
            🎭 Avatar model
            <small>cache/avatar/*.vrm — ရွေး / အသစ်ထည့်</small>
          </div>
          <ModelPicker config={config} onConfig={onConfig} />
          <div className="settings-divider" />
          <div className="settings-label">
            🎥 ကြည့်ပုံ / Camera
            <small>
              ဘယ်ခလုရှိပ် ဆွဲ = လှည့်ကြည့် · ညာခလုရှိပ် ဆွဲ = ရွှေ့ · scroll = zoom
            </small>
          </div>
          <button
            type="button"
            className="model-upload-btn"
            onClick={() => resetCamera()}
          >
            ⟲ ကြည့်ပုံ ပြန်ထားရန် (Reset view)
          </button>
          <div className="settings-divider" />
          <div className="settings-label">
            ☕ ပံ့ပိုးရန် / Support
            <small>ပံ့ပိုးတာက လုံးဝ ဆန္ဒအလျောက်ပါ — app နဲ့ feature အားလုံး အခမဲ့ပါ</small>
          </div>
          <a
            className="model-upload-btn donate-link"
            href="https://donate-win.netlify.app/"
            target="_blank"
            rel="noopener noreferrer"
          >
            ☕ လက်ဖက်ရည်တိုက်ရန် — donate-win.netlify.app ↗
          </a>
        </div>
      ) : null}
    </div>
  );
}
