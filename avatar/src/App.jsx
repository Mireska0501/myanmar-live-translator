import { useEffect, useState } from "react";
import { Canvas } from "@react-three/fiber";
import Avatar from "./components/Avatar.jsx";
import Bubble from "./components/Bubble.jsx";
import StatusPill from "./components/StatusPill.jsx";
import { startEvents } from "./store.js";
import { startLipSync } from "./lipSync.js";

function modelFromQuery() {
  const name = new URLSearchParams(window.location.search).get("model");
  return name ? `/avatar-assets/${encodeURIComponent(name)}` : null;
}

export default function App() {
  const [config, setConfig] = useState(null);
  const [configError, setConfigError] = useState("");
  const [avatarError, setAvatarError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const stopEvents = startEvents();
    const stopLipSync = startLipSync();
    return () => {
      stopEvents();
      stopLipSync();
    };
  }, []);

  useEffect(() => {
    let alive = true;
    fetch("/avatar-config", { cache: "no-store" })
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json();
      })
      .then((data) => {
        if (alive) setConfig(data);
      })
      .catch((error) => {
        if (alive) setConfigError(String(error?.message || error));
      });
    return () => {
      alive = false;
    };
  }, []);

  const modelUrl = modelFromQuery() || config?.model || null;

  return (
    <div className="stage">
      <Canvas
        dpr={[1, 2]}
        camera={{ position: [0, 0.3, 2.35], fov: 28 }}
        gl={{ alpha: true, antialias: true }}
      >
        <hemisphereLight args={["#e8f4ff", "#1a2230", 0.9]} />
        <directionalLight position={[1.6, 2.2, 2.4]} intensity={1.6} color="#fff4e6" />
        <directionalLight position={[-2.2, 1.2, -1.6]} intensity={1.1} color="#7fb8ff" />
        {modelUrl ? (
          <Avatar
            url={modelUrl}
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
      <Bubble />

      {loading && modelUrl && !avatarError ? (
        <div className="loading">VRM model တင်နေတယ်…</div>
      ) : null}

      {config && !modelUrl ? (
        <div className="overlay">
          <strong>VRM model မတွေ့ပါ</strong>
          <p>
            <code>.cache/avatar/</code> ထဲမှာ <code>.vrm</code> file ထည့်ပါ (ဥပမာ{" "}
            <code>default.vrm</code>) ပြီး ဒီ page ကို refresh လုပ်ပါ။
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
