import { useRef, useState } from "react";
import { useAvatarStore } from "../store.js";
import { deleteModel, uploadModel } from "../models.js";

// 🎭 Avatar model picker: choose among `.cache/avatar/*.vrm` models (the
// choice is remembered in this browser), upload a new `.vrm` from disk
// (stored in `.cache/avatar` on the Mac, shared with the GUI selector), and
// delete a model you no longer want (with a confirm dialog).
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

  const refreshConfig = async (payload) => {
    if (payload?.config) {
      onConfig?.(payload.config);
    } else {
      const fresh = await fetch("/avatar-config", { cache: "no-store" }).then((r) => r.json());
      onConfig?.(fresh);
    }
  };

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
      await refreshConfig(payload);
      setMessage(`✅ ${payload.name} ထည့်ပြီး`);
    } catch (failure) {
      setError(true);
      setMessage(`⚠️ ${failure?.message || failure}`);
    } finally {
      setBusy(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  const handleDelete = async () => {
    const target = current;
    if (!target) return;
    const confirmed = window.confirm(
      `"${target}" ကို ဖျက်မလား?\n(.cache/avatar/ ထဲက ဖိုင်ကို အပြီးဖျက်ပါမယ်)`
    );
    if (!confirmed) return;
    setBusy(true);
    setMessage("⏳ ဖျက်နေတယ်…");
    setError(false);
    try {
      const payload = await deleteModel(target);
      if (savedModel === target) setSetting("model", null);
      await refreshConfig(payload);
      setMessage(`🗑 ${target} ဖျက်ပြီး`);
    } catch (failure) {
      setError(true);
      setMessage(`⚠️ ${failure?.message || failure}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={`model-picker${variant === "empty" ? " model-picker-empty" : ""}`}>
      <div className="model-row">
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
        {names.length > 0 ? (
          <button
            type="button"
            className="model-delete-btn"
            onClick={handleDelete}
            disabled={busy}
            aria-label="Delete model"
            title="ရွေးထားတဲ့ model ဖျက်ရန်"
          >
            🗑
          </button>
        ) : null}
      </div>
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
