import { useCallback, useEffect, useState } from "react";
import { Canvas } from "@react-three/fiber";
import Avatar from "./components/Avatar.jsx";
import Bubble from "./components/Bubble.jsx";
import CameraControls from "./components/CameraControls.jsx";
import ModelPicker from "./components/ModelPicker.jsx";
import ReactionBubble from "./components/ReactionBubble.jsx";
import Settings from "./components/Settings.jsx";
import StatusPill from "./components/StatusPill.jsx";
import { useAvatarStore, startEvents } from "./store.js";
import { startLipSync } from "./lipSync.js";
import { fetchConfig } from "./models.js";

function modelFromQuery() {
  const name = new URLSearchParams(window.location.search).get("model");
  return name || null;
}

export default function App() {
  const [config, setConfig] = useState(null);
  const [configError, setConfigError] = useState("");
  const [avatarError, setAvatarError] = useState("");
  const [loading, setLoading] = useState(true);
  const [showHint, setShowHint] = useState(true);
  const savedModel = useAvatarStore((state) => state.settings.model);

  useEffect(() => {
    const timer = window.setTimeout(() => setShowHint(false), 7000);
    return () => window.clearTimeout(timer);
  }, []);

  const applyConfig = useCallback((data) => {
    setConfig(data);
    setConfigError("");
  }, []);

  const reloadConfig = useCallback(async () => {
    try {
      applyConfig(await fetchConfig());
    } catch (error) {
      setConfigError(String(error?.message || error));
    }
  }, [applyConfig]);

  useEffect(() => {
    const stopEvents = startEvents();
    const stopLipSync = startLipSync();
    reloadConfig();
    return () => {
      stopEvents();
      stopLipSync();
    };
  }, [reloadConfig]);

  const queryModel = modelFromQuery();
  const names = (config?.models || []).map((item) => item.name);
  const chosen =
    savedModel && names.includes(savedModel) ? savedModel : config?.name || null;
  const modelName = queryModel || chosen;
  const modelUrl = modelName
    ? `/avatar-assets/${encodeURIComponent(modelName)}`
    : null;

  useEffect(() => {
    if (modelUrl) {
      setLoading(true);
      setAvatarError("");
    }
  }, [modelUrl]);

  return (
    <div className="stage">
      <Canvas
        dpr={[1, 2]}
        camera={{ position: [0, 0.24, 1.8], fov: 28 }}
        gl={{ alpha: true, antialias: true }}
      >
        <hemisphereLight args={["#e8f4ff", "#1a2230", 0.9]} />
        <directionalLight position={[1.6, 2.2, 2.4]} intensity={1.6} color="#fff4e6" />
        <directionalLight position={[-2.2, 1.2, -1.6]} intensity={1.1} color="#7fb8ff" />
        <CameraControls />
        {modelUrl ? (
          <Avatar
            key={modelUrl}
            url={modelUrl}
            voice={config?.voice}
            onReady={() => {
              setLoading(false);
              setAvatarError("");
            }}
            onError={(message) => {
              setLoading(false);
              setAvatarError(message);
            }}
          />
        ) : null}
      </Canvas>

      <StatusPill />
      <Settings config={config} onConfig={applyConfig} />
      <Bubble />
      <ReactionBubble />

      {showHint ? (
        <div className="camera-hint" aria-hidden="true">
          🖱️ ဆွဲ = လှည့်/ရွှေ့ · scroll = zoom · double-click = ပြန်ထား · avatar ကို click နှိပ်ကြည့်ပါ 👆
        </div>
      ) : null}

      {loading && modelUrl && !avatarError ? (
        <div className="loading">VRM model တင်နေတယ်…</div>
      ) : null}

      {config && !modelUrl ? (
        <div className="overlay overlay-model">
          <strong>VRM model မတွေ့သေးပါ</strong>
          <p>
            <code>.cache/avatar/</code> ထဲမှာ <code>.vrm</code> ဖိုင် မရှိသေးပါ (model ဖိုင်တွေက
            repo ထဲ မပါပါ)။ အောက်က ခလုတ်နဲ့ ကိုယ့်စက်ထဲက <code>.vrm</code> ဖိုင်ကို
            ရွေးထည့်လိုက်ရုံနဲ့ <code>.cache/avatar/</code> ထဲ သိမ်းပေးမယ်။
          </p>
          <ModelPicker config={config} onConfig={applyConfig} variant="empty" />
          <p className="overlay-hint">
            VRM ဖိုင် မရှိသေးရင် VRoid Studio / VRoid Hub စတဲ့နေရာကနေ ရနိုင်ပါတယ်။
            ဒါမှမဟုတ် <code>.cache/avatar/</code> ထဲ ကိုယ်တိုင်ထည့်ပြီး refresh
            လုပ်လည်း ရပါတယ်။
          </p>
        </div>
      ) : null}

      {avatarError ? (
        <div className="overlay">
          <strong>VRM model မတင်နိုင်ပါ</strong>
          <p>{avatarError}</p>
        </div>
      ) : null}

      {configError ? (
        <div className="overlay">
          <strong>Avatar config မဖတ်ရပါ</strong>
          <p>{configError}</p>
        </div>
      ) : null}
    </div>
  );
}
