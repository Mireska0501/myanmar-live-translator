import { useRef, useState } from "react";
import { useAvatarStore } from "../store.js";
import { uploadModel } from "../models.js";

// 🎭 Avatar model picker: choose among `.cache/avatar/*.vrm` models (the
// choice is remembered in this browser) and upload a new `.vrm` from disk
// (stored in `.cache/avatar` on the Mac, shared with the GUI selector).
export default function ModelPicker({ config, onConfig, variant = "panel" }) {
  const savedModel = useAvatarStore((state) => state.settings.model);
  const setSetting = useAvatarStore((state) => state.setSetting);
  const inputRef = useRef(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState(false);

  const models = config?.models || [];
  const names = models.map((item) => item.name);
  const current = savedModel && names.includes(savedModel) ? savedModel : config?.name || "";

  const handlePick = (event) => {
    const value = event.target.value;
    setMessage("");
    setError(false);
    setSetting("model", value || null);
  };

  const handleUpload = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setMessage("⏳ တင်နေတယ်…");
    setError(false);
    try {
      let payload;
      try {
        payload = await uploadModel(file);
      } catch (failure) {
        if (failure.code !== "exists") throw failure;
        const replace = window.confirm(
          `"${file.name}" ရှိပြီးသား — အစားထိုးမလား?`
        );
        if (!replace) {
          setMessage("");
          return;
        }
        payload = await uploadModel(file, { overwrite: true });
      }
      setSetting("model", payload.name);
      if (payload.config) {
        onConfig?.(payload.config);
      } else {
        const fresh = await fetch("/avatar-config", { cache: "no-store" }).then((r) => r.json());
        onConfig?.(fresh);
      }
      setMessage(`✅ ${payload.name} ထည့်ပြီး`);
    } catch (failure) {
      setError(true);
      setMessage(`⚠️ ${failure?.message || failure}`);
    } finally {
      setBusy(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  return (
    <div className={`model-picker${variant === "empty" ? " model-picker-empty" : ""}`}>
      {names.length > 0 ? (
        <select
          className="model-select"
          aria-label="Avatar model"
          value={current}
          onChange={handlePick}
          disabled={busy}
        >
          {names.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      ) : (
        <div className="model-empty">.vrm model မရှိသေးပါ</div>
      )}
      <input
        ref={inputRef}
        type="file"
        accept=".vrm,model/gltf-binary"
        className="model-file"
        onChange={handleUpload}
      />
      <button
        type="button"
        className="model-upload-btn"
        onClick={() => inputRef.current?.click()}
        disabled={busy}
      >
        📁 .vrm ဖိုင် ရွေးထည့်
      </button>
      {message ? (
        <div className={`model-msg${error ? " bad" : ""}`}>{message}</div>
      ) : null}
    </div>
  );
}
