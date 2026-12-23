"""LAN audio stream for the live subtitle server (Howard TTS rendered on the Mac)."""

from __future__ import annotations

import json
import queue
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote

from . import avatar, avatar_poke, metrics
from .tts import HowardSpeaker, SAMPLE_RATE

# Content types for the avatar viewer (``/avatar/...``) and its model files
# (``/avatar-assets/...``).
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".wasm": "application/wasm",
    ".map": "application/json; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".woff2": "font/woff2",
    ".vrm": "model/gltf-binary",
    ".vrma": "model/gltf-binary",
    ".glb": "model/gltf-binary",
    ".gltf": "model/gltf+json",
    ".bin": "application/octet-stream",
    ".fbx": "application/octet-stream",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
}
AVATAR_ASSET_SUFFIXES = frozenset(
    {".vrm", ".vrma", ".glb", ".gltf", ".bin", ".fbx", ".png", ".jpg", ".jpeg", ".webp"}
)

AVATAR_NOT_BUILT_PAGE = """<!doctype html>
<html lang="my"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>3D Avatar</title>
<style>body{margin:0;background:#10151c;color:#e8eef6;font:16px/1.65 system-ui,"Myanmar Sans Pro",sans-serif;
display:flex;align-items:center;justify-content:center;min-height:100vh;padding:24px;box-sizing:border-box}
main{max-width:560px}h2{margin:0 0 12px}code{background:#1d2733;padding:2px 6px;border-radius:6px}
pre{background:#1d2733;padding:12px 14px;border-radius:10px;overflow:auto}</style></head>
<body><main><h2>🎭 3D Avatar viewer မတည်ဆောက်ရသေးပါ</h2>
<p>Viewer ကို တစ်ခါတည်း build လုပ်ရန် (Node.js / npm လိုတယ်):</p>
<pre>cd avatar &amp;&amp; npm install &amp;&amp; npm run build</pre>
<p>ပြီးရင် ဒီ page ကို refresh လုပ်ပါ (သို့) <code>./run.sh --gui</code> ကို ပြန်စပါ —
run.sh က အလိုလို build လုပ်ပေးတယ်။</p></main></body></html>"""

PAGE = """<!doctype html>
<html lang="my">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Burmese audio</title>
<style>html,body{margin:0;height:100%;background:#111;color:#fff;font:18px system-ui;overflow:hidden}
#subtitle{position:fixed;inset:0;display:flex;flex-direction:column;align-items:center;
justify-content:center;gap:10px;padding:5vh 5vw;box-sizing:border-box;text-align:center;
pointer-events:none}
#sub-english{font-family:system-ui,sans-serif;font-size:16px;font-weight:500;line-height:1.4;
color:#ffd54a;text-shadow:0 2px 6px #000;white-space:pre-wrap;overflow-wrap:anywhere}
#sub-burmese{font-family:"Myanmar Sans Pro",system-ui,sans-serif;font-size:30px;font-weight:500;line-height:1.55;
color:#fff;text-shadow:0 2px 8px #000;white-space:pre-wrap;overflow-wrap:anywhere}
body.mode-my2en #sub-english{font-size:30px;line-height:1.55;color:#fff;text-shadow:0 2px 8px #000}
body.mode-my2en #sub-burmese{font-size:16px;line-height:1.4;color:#ffd54a;text-shadow:0 2px 6px #000}
#controls{position:fixed;left:0;right:0;bottom:20px;display:flex;flex-direction:column;
align-items:center;gap:8px;z-index:2}
#status{color:#9c9;font-size:14px;min-height:18px;opacity:.8;text-align:center}
#reconnect{position:fixed;top:12px;right:12px;z-index:3;padding:8px 12px;border-radius:9px;
border:1px solid #555;background:rgba(34,34,34,.75);color:#ddd;font-size:13px;cursor:pointer;opacity:.7}</style></head>
<body class="mode-__MODE__"><div id="subtitle"><div id="sub-english"></div><div id="sub-burmese"></div></div>
<button id="reconnect" title="Restart audio connection">↻ Restart connection</button>
<div id="controls"><div id="status"></div></div>
<script>
const SR = 24000;
const statusEl = document.getElementById('status');
const subEnglish = document.getElementById('sub-english');
const subBurmese = document.getElementById('sub-burmese');
let ctx = null, at = 0, running = false, retryTimer = null, generation = 0, streamAbort = null;
let pendingSources = [];
const MAX_BACKLOG_SEC = 4;

function dropBacklog(audio) {
  // TTS produced far more audio than realtime playback: stop the queued
  // nodes so the browser does not hold minutes of scheduled audio in RAM.
  for (const source of pendingSources) {
    try { source.stop(); } catch (error) {}
    try { source.disconnect(); } catch (error) {}
  }
  pendingSources = [];
  at = audio.currentTime + 0.03;
  try { fetch('/drop', {method: 'POST', headers: {'Content-Type': 'text/plain'}, body: 'browser_backlog'}); } catch (error) {}
}

async function start(force) {
  if (running && !force) return;
  generation += 1;
  const myGen = generation;
  if (retryTimer) { clearTimeout(retryTimer); retryTimer = null; }
  if (streamAbort) { try { streamAbort.abort(); } catch (error) {} streamAbort = null; }
  const oldCtx = ctx; ctx = null;
  pendingSources = [];
  if (oldCtx) { try { await oldCtx.close(); } catch (error) {} }
  running = true;
  statusEl.textContent = '';
  const controller = new AbortController();
  streamAbort = controller;
  const audio = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: SR });
  ctx = audio;
  audio.resume().catch(() => {});
  // Browsers only let audio start from a user gesture; give resume() a moment.
  await new Promise((resolve) => setTimeout(resolve, 200));
  if (myGen !== generation) return;
  if (audio.state !== 'running') {
    running = false;
    try { await audio.close(); } catch (error) {}
    if (ctx === audio) ctx = null;
    statusEl.textContent = 'မျက်နှာပြင်ကို တစ်ချက်တို့ပါ — အသံ စပါမယ်';
    return;
  }
  at = 0;
  keepAwake();
  let response;
  try { response = await fetch('/pcm', {cache: 'no-store', signal: controller.signal}); }
  catch (error) { if (myGen === generation) { running = false; scheduleRetry(myGen); } return; }
  if (myGen !== generation) return;
  const reader = response.body.getReader();
  let carry = new Uint8Array(0);
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      if (myGen !== generation) return;
      let bytes = value;
      if (carry.length) {
        const merged = new Uint8Array(carry.length + bytes.length);
        merged.set(carry); merged.set(bytes, carry.length);
        bytes = merged; carry = new Uint8Array(0);
      }
      if (bytes.length % 2) {
        carry = bytes.slice(bytes.length - 1);
        bytes = bytes.slice(0, bytes.length - 1);
      }
      if (!bytes.length) continue;
      if (at - audio.currentTime > MAX_BACKLOG_SEC) dropBacklog(audio);
      const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
      const count = bytes.length / 2;
      const samples = new Float32Array(count);
      for (let i = 0; i < count; i++) samples[i] = view.getInt16(i * 2, true) / 32768;
      const buffer = audio.createBuffer(1, count, SR);
      buffer.copyToChannel(samples, 0);
      const source = audio.createBufferSource();
      source.buffer = buffer;
      source.connect(audio.destination);
      source.onended = () => {
        try { source.disconnect(); } catch (error) {}
        pendingSources = pendingSources.filter((item) => item !== source);
      };
      pendingSources.push(source);
      const startAt = Math.max(at, audio.currentTime + 0.03);
      source.start(startAt);
      at = startAt + buffer.duration;
    }
  } catch (error) {}
  if (myGen !== generation) return;
  running = false;
  scheduleRetry(myGen);
}

function scheduleRetry(myGen) {
  if (myGen !== generation) return;
  statusEl.textContent = 'stream ပြန်ချိတ်နေတယ် …';
  if (retryTimer) clearTimeout(retryTimer);
  retryTimer = setTimeout(() => { retryTimer = null; start(false); }, 1500);
}

function restartConnection() {
  keepAwake();
  start(true);
}

document.getElementById('reconnect').addEventListener('click', (event) => {
  event.stopPropagation();
  restartConnection();
});
document.addEventListener('pointerdown', (event) => {
  if (event.target && event.target.closest && event.target.closest('#reconnect')) return;
  keepAwake();
  if (!running) start(false);
});
document.addEventListener('keydown', () => { keepAwake(); if (!running) start(false); });
document.addEventListener('touchstart', (event) => {
  if (event.target && event.target.closest && event.target.closest('#reconnect')) return;
  keepAwake();
  if (!running) start(false);
}, {passive: true});

// Keep the listening device awake while this page is open: Screen Wake Lock
// where available (https/localhost), else a tiny hidden looping video (works
// on LAN http too, where wakeLock is unavailable).
let wakeLock = null, awakeVideo = null;
async function keepAwake() {
  try {
    if ('wakeLock' in navigator) {
      if (!wakeLock) {
        wakeLock = await navigator.wakeLock.request('screen');
        wakeLock.addEventListener('release', () => { wakeLock = null; });
      }
      return;
    }
  } catch (error) {}
  try {
    if (awakeVideo) {
      if (awakeVideo.paused) awakeVideo.play().catch(() => {});
      return;
    }
    const canvas = document.createElement('canvas');
    canvas.width = 2; canvas.height = 2;
    const painter = canvas.getContext('2d');
    painter.fillStyle = '#000'; painter.fillRect(0, 0, 2, 2);
    setInterval(() => {
      painter.fillStyle = painter.fillStyle === '#000' ? '#010101' : '#000';
      painter.fillRect(0, 0, 2, 2);
    }, 500);
    const video = document.createElement('video');
    video.muted = true; video.playsInline = true; video.loop = true; video.autoplay = true;
    video.setAttribute('muted', ''); video.setAttribute('playsinline', '');
    video.style.cssText = 'position:fixed;left:0;bottom:0;width:1px;height:1px;opacity:0.01;pointer-events:none';
    if (canvas.captureStream) video.srcObject = canvas.captureStream(2);
    document.body.appendChild(video);
    const played = video.play();
    if (played && played.catch) played.catch(() => {});
    awakeVideo = video;
  } catch (error) {}
}
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible') {
    keepAwake();
    pollSubtitle();
    if (ctx && ctx.state === 'suspended' && running) ctx.resume().catch(() => {});
  }
});

// Show the Burmese sentence TTS is currently speaking, centered on screen.
let subtitleSeq = -1;
async function pollSubtitle() {
  try {
    const response = await fetch('/subtitle', {cache: 'no-store'});
    if (!response.ok) return;
    const data = await response.json();
    if (data.seq !== subtitleSeq) {
      subtitleSeq = data.seq;
      const english = data.english || '';
      subEnglish.textContent = english;
      subEnglish.style.display = english ? 'block' : 'none';
      subBurmese.textContent = data.text || '';
    }
  } catch (error) {}
}
setInterval(pollSubtitle, 200);
pollSubtitle();
keepAwake();
start(false);
</script></body></html>"""


class StreamHub:
    """Fans out generated PCM chunks to every connected browser."""

    def __init__(
        self,
        speed: float = 1.0,
        on_subscribe: Any | None = None,
        mode: str = "en2my",
    ) -> None:
        self.subscribers: set[queue.Queue[bytes]] = set()
        self.lock = threading.Lock()
        self.speed = max(0.5, min(2.0, speed))
        self.on_subscribe = on_subscribe
        self.mode = "my2en" if mode == "my2en" else "en2my"
        self.text = ""
        self.english = ""
        self.text_seq = 0
        self.closed = False

    def set_text(self, text: str, english: str = "") -> None:
        """Remember the sentence TTS is currently speaking (Burmese + English)."""
        with self.lock:
            self.text = text
            self.english = english
            self.text_seq += 1

    def snapshot_text(self) -> tuple[str, int]:
        with self.lock:
            return self.text, self.text_seq

    def snapshot_subtitle(self) -> dict[str, Any]:
        with self.lock:
            return {"text": self.text, "english": self.english, "seq": self.text_seq}

    def subscribe(self) -> queue.Queue[bytes]:
        subscriber: queue.Queue[bytes] = queue.Queue(maxsize=20)
        with self.lock:
            self.subscribers.add(subscriber)
        if self.on_subscribe is not None:
            self.on_subscribe()
        subscriber.put(b"\x00\x00" * int(0.3 * SAMPLE_RATE))
        return subscriber

    def unsubscribe(self, subscriber: queue.Queue[bytes]) -> None:
        with self.lock:
            self.subscribers.discard(subscriber)

    def publish(self, pcm: bytes) -> None:
        with self.lock:
            subscribers = list(self.subscribers)
        dropped = False
        depth = 0
        for subscriber in subscribers:
            try:
                subscriber.put_nowait(pcm)
                depth = max(depth, subscriber.qsize())
            except queue.Full:
                dropped = True
        metrics.set_gauge("browser_queue", depth)
        if dropped:
            metrics.count_drop("web_subscriber_full")

    def next_chunk(self, subscriber: queue.Queue[bytes]) -> bytes | None:
        """Wait up to 0.5 s for the next chunk; None means the hub was closed."""
        while not self.closed:
            try:
                return subscriber.get(timeout=0.5)
            except queue.Empty:
                continue
        return None

    def close(self) -> None:
        """End every active stream so browsers reconnect to the next session."""
        with self.lock:
            self.closed = True
            self.subscribers.clear()


class StreamHandler(BaseHTTPRequestHandler):
    hub: StreamHub = StreamHub()

    def log_message(self, format: str, *args: Any) -> None:
        return

    def do_POST(self) -> None:
        """Receive client-side audio backlog drop reports + VRM model uploads."""
        path, _, query = self.path.partition("?")
        if path == "/avatar-upload":
            self._avatar_upload(query)
            return
        if path == "/avatar-delete":
            self._avatar_delete(query)
            return
        if path == "/avatar-poke":
            self._avatar_poke(query)
            return
        length = 0
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        body = self.rfile.read(min(length, 128)).decode("utf-8", "replace").strip()
        if path == "/drop" and body in metrics.DROP_LABELS:
            metrics.count_drop(body)
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _avatar_upload(self, query: str) -> None:
        """POST /avatar-upload?name=<file.vrm>[&overwrite=1] — raw VRM body."""
        params = parse_qs(query)
        name = (params.get("name") or [""])[0]
        overwrite = (params.get("overwrite") or ["0"])[0].lower() in {"1", "true", "yes"}
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0:
            self._json_status(
                400,
                {"ok": False, "code": "empty", "error": "ဖိုင် ဗလာဖြစ်နေပါတယ်"},
            )
            return
        if length > avatar.AVATAR_UPLOAD_MAX_BYTES:
            limit_mb = avatar.AVATAR_UPLOAD_MAX_BYTES // (1024 * 1024)
            self.close_connection = True
            self._json_status(
                413,
                {
                    "ok": False,
                    "code": "too_large",
                    "error": f"ဖိုင်ကြီးလွန်းပါတယ် — {limit_mb} MB အောက်ပဲ ရပါတယ်",
                },
            )
            return
        data = self.rfile.read(length)
        try:
            model = avatar.add_avatar_model(name, data, overwrite=overwrite)
        except avatar.AvatarUploadError as exc:
            status = {
                "bad_name": 400,
                "bad_type": 400,
                "bad_data": 400,
                "empty": 400,
                "exists": 409,
                "too_large": 413,
                "write_failed": 500,
            }.get(exc.code, 400)
            self._json_status(
                status, {"ok": False, "code": exc.code, "error": exc.message}
            )
            return
        self._json({"ok": True, **model, "config": avatar.avatar_config()})

    def _avatar_delete(self, query: str) -> None:
        """POST /avatar-delete?name=<file.vrm> — remove a model from .cache/avatar."""
        params = parse_qs(query)
        name = (params.get("name") or [""])[0]
        try:
            removed = avatar.delete_avatar_model(name)
        except avatar.AvatarUploadError as exc:
            status = {
                "bad_name": 400,
                "bad_type": 400,
                "missing": 404,
                "write_failed": 500,
            }.get(exc.code, 400)
            self._json_status(
                status, {"ok": False, "code": exc.code, "error": exc.message}
            )
            return
        self._json({"ok": True, "name": removed, "config": avatar.avatar_config()})

    def _avatar_poke(self, query: str) -> None:
        """POST /avatar-poke?kind=<head|face|body> — in-character LLM reaction.

        Tier 3 of the viewer's poke reactions: the viewer shows the canned
        bubble + clip at once and asks here for a smarter reply; the Ollama
        model from the My Robots settings writes one short Burmese sentence
        (optionally with a cached TTS voice clip).  Soft failures return
        HTTP 200 with ``{"ok": false, "code": ...}`` so the viewer keeps the
        canned reaction; while the robot is thinking the poke is skipped so
        it never competes with the robot's own LLM turn.
        """
        kind = ((parse_qs(query).get("kind") or [""])[0]).strip().lower()
        if kind not in avatar_poke.POKE_KINDS:
            self._json_status(
                400,
                {"ok": False, "code": "bad_kind", "error": "unknown poke kind"},
            )
            return
        if avatar.avatar_state.snapshot().get("mode") == "thinking":
            self._json({"ok": False, "code": "busy", "error": "robot is thinking"})
            return
        try:
            result = avatar_poke.poke_reply(kind)
        except Exception as exc:  # noqa: BLE001 - never break the server
            result = {"ok": False, "code": "error", "error": str(exc)}
        self._json(result)

    def _html(self, body: str) -> None:
        encoded = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(encoded)

    def _json(self, payload: dict[str, Any]) -> None:
        self._json_status(200, payload)

    def _json_status(self, status: int, payload: dict[str, Any]) -> None:
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def _not_found(self) -> None:
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _text(self, status: int, body: str) -> None:
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def _redirect(self, location: str) -> None:
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send_file(self, base: Path, relative: str, cache: str) -> bool:
        """Stream a file inside ``base`` (no traversal); False when missing."""
        try:
            root = base.resolve()
            candidate = (root / relative).resolve()
            candidate.relative_to(root)
        except (OSError, ValueError):
            return False
        if not candidate.is_file():
            return False
        try:
            size = candidate.stat().st_size
            handle = candidate.open("rb")
        except OSError:
            return False
        content_type = CONTENT_TYPES.get(
            candidate.suffix.lower(), "application/octet-stream"
        )
        with handle:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(size))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            try:
                while True:
                    chunk = handle.read(64 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
        return True

    def _avatar_static(self, relative: str) -> None:
        """Built avatar viewer (Vite ``avatar/dist``) under ``/avatar/``."""
        dist = avatar.AVATAR_DIST
        if not (dist / "index.html").is_file():
            self._text(503, AVATAR_NOT_BUILT_PAGE)
            return
        relative = unquote(relative) or "index.html"
        if relative == "index.html":
            cache = "no-cache"
        elif relative.startswith("assets/"):
            cache = "public, max-age=31536000, immutable"
        else:
            cache = "no-cache"
        if not self._send_file(dist, relative, cache):
            self._not_found()

    def _avatar_asset(self, relative: str) -> None:
        """User-supplied VRM models / assets from ``.cache/avatar``."""
        name = unquote(relative)
        suffix = Path(name).suffix.lower()
        if (
            suffix not in AVATAR_ASSET_SUFFIXES
            or "/" in name
            or "\\" in name
            or name in {"", ".", ".."}
        ):
            self._not_found()
            return
        if not self._send_file(avatar.AVATAR_ASSETS, name, "no-cache"):
            self._not_found()

    def _avatar_voice(self, relative: str) -> None:
        """Generated reaction voice clips from ``.cache/avatar/voice``."""
        name = unquote(relative)
        suffix = Path(name).suffix.lower()
        if (
            suffix not in avatar.AVATAR_VOICE_SUFFIXES
            or "/" in name
            or "\\" in name
            or name in {"", ".", ".."}
            or name.startswith(".")
        ):
            self._not_found()
            return
        if not self._send_file(avatar.avatar_voice_dir(), name, "no-cache"):
            self._not_found()

    def _events(self) -> None:
        """Server-sent events: the avatar state, pushed on every change."""
        subscriber = avatar.avatar_state.subscribe()
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        last_write = time.monotonic()

        def send(payload: dict[str, Any]) -> None:
            nonlocal last_write
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.wfile.write(b"data: " + data + b"\n\n")
            self.wfile.flush()
            last_write = time.monotonic()

        try:
            send(avatar.avatar_state.snapshot())
            while not self.hub.closed:
                try:
                    state = subscriber.get(timeout=1.0)
                except queue.Empty:
                    if time.monotonic() - last_write >= 15.0:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                        last_write = time.monotonic()
                    continue
                send(state)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            avatar.avatar_state.unsubscribe(subscriber)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in {"/", "/index.html"}:
            mode = "my2en" if getattr(self.hub, "mode", "en2my") == "my2en" else "en2my"
            self._html(PAGE.replace("__MODE__", mode))
            return
        if path == "/subtitle":
            self._json(self.hub.snapshot_subtitle())
            return
        if path == "/pcm":
            self._pcm_stream()
            return
        if path == "/stream":
            self._stream()
            return
        if path == "/avatar":
            self._redirect("/avatar/")
            return
        if path.startswith("/avatar/"):
            self._avatar_static(path[len("/avatar/") :])
            return
        if path == "/avatar-config":
            self._json(avatar.avatar_config())
            return
        if path.startswith("/avatar-assets/"):
            self._avatar_asset(path[len("/avatar-assets/") :])
            return
        if path.startswith("/avatar-voice/"):
            self._avatar_voice(path[len("/avatar-voice/") :])
            return
        if path == "/events":
            self._events()
            return
        self._not_found()

    def _pcm_stream(self) -> None:
        """Low-latency path: raw s16le PCM for the browser's Web Audio queue.

        ``?rate=1`` skips the speed (``atempo``) stage.  The avatar viewer's
        silent lip-sync uses it so the mouth follows the original-speed TTS
        that the Mac speakers / virtual mic play — plain ``/pcm`` stays sped
        up for the LAN player (``speed`` slider).
        """
        query = self.path.split("?", 1)[1] if "?" in self.path else ""
        original_rate = (parse_qs(query).get("rate") or [""])[0].strip().lower() in {
            "1",
            "raw",
            "original",
            "true",
        }
        subscriber = self.hub.subscribe()
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()

        if self.hub.speed == 1.0 or original_rate:
            try:
                while True:
                    pcm = self.hub.next_chunk(subscriber)
                    if pcm is None:
                        break
                    self.wfile.write(pcm)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                self.hub.unsubscribe(subscriber)
            return

        command = [
            "ffmpeg", "-v", "error",
            "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1", "-i", "pipe:0",
            "-af", f"atempo={self.hub.speed:.3f}",
            "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1", "-",
        ]
        try:
            encoder = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except FileNotFoundError:
            self.hub.unsubscribe(subscriber)
            return
        assert encoder.stdin is not None and encoder.stdout is not None

        def feed() -> None:
            try:
                while True:
                    pcm = self.hub.next_chunk(subscriber)
                    if pcm is None:
                        break
                    encoder.stdin.write(pcm)
                    encoder.stdin.flush()
            except (BrokenPipeError, OSError, EOFError):
                pass
            finally:
                try:
                    encoder.stdin.close()
                except OSError:
                    pass

        threading.Thread(target=feed, daemon=True, name="pcm-feeder").start()
        try:
            while True:
                chunk = encoder.stdout.read1(4096)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            try:
                encoder.stdin.close()
            except OSError:
                pass
            encoder.terminate()
            self.hub.unsubscribe(subscriber)

    def _stream(self) -> None:
        subscriber = self.hub.subscribe()
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        command = [
            "ffmpeg", "-v", "error",
            "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1", "-i", "pipe:0",
        ]
        if self.hub.speed != 1.0:
            command += ["-af", f"atempo={self.hub.speed:.3f}"]
        command += ["-f", "mp3", "-write_xing", "0", "-id3v2_version", "0", "-"]
        try:
            encoder = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except FileNotFoundError:
            self.hub.unsubscribe(subscriber)
            return
        assert encoder.stdin is not None and encoder.stdout is not None

        def feed() -> None:
            try:
                while True:
                    pcm = self.hub.next_chunk(subscriber)
                    if pcm is None:
                        break
                    encoder.stdin.write(pcm)
                    encoder.stdin.flush()
            except (BrokenPipeError, OSError, EOFError):
                pass
            finally:
                try:
                    encoder.stdin.close()
                except OSError:
                    pass

        feeder = threading.Thread(target=feed, daemon=True, name="stream-feeder")
        feeder.start()
        try:
            while True:
                chunk = encoder.stdout.read1(4096)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            try:
                encoder.stdin.close()
            except OSError:
                pass
            encoder.terminate()
            self.hub.unsubscribe(subscriber)


class QuietHTTPServer(ThreadingHTTPServer):
    """Browsers often open a socket then close it before sending a request."""

    def handle_error(self, request: Any, client_address: Any) -> None:
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, BrokenPipeError, TimeoutError, OSError)):
            return
        super().handle_error(request, client_address)


def start_server(
    hub: StreamHub,
    host: str = "0.0.0.0",
    port: int = 8765,
    speed: float = 1.0,
    mode: str = "en2my",
) -> ThreadingHTTPServer:
    hub.speed = max(0.5, min(2.0, speed))
    hub.mode = "my2en" if mode == "my2en" else "en2my"
    handler = type("BoundHandler", (StreamHandler,), {"hub": hub})
    server = QuietHTTPServer((host, port), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True, name="audio-stream")
    thread.start()
    return server


class StreamTTSWorker:
    """Synthesizes Burmese speech and pushes it into the audio stream and/or local speakers."""

    def __init__(
        self,
        hub: StreamHub | None,
        speaker: HowardSpeaker,
        local: Any | None = None,
    ) -> None:
        self.hub = hub
        self.speaker = speaker
        self.local = local
        self.queue: queue.Queue[tuple[str, str]] = queue.Queue(maxsize=3)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, daemon=True, name="stream-tts")
        self._thread.start()

    def warm(self) -> None:
        """Load the model as soon as ASR is ready, before the first sentence."""
        self.start()

    def _run(self) -> None:
        try:
            self.speaker.load()
        except Exception as exc:
            metrics.count_error("tts")
            print(f"Stream TTS unavailable: {exc}", flush=True)
            return
        while True:
            if self._stop.is_set() and self.queue.empty():
                break
            try:
                item = self.queue.get(timeout=0.2)
            except queue.Empty:
                continue
            text, english = item if isinstance(item, tuple) else (item, "")
            metrics.set_gauge("tts_queue", self.queue.qsize())
            try:
                spoken = False
                started = time.perf_counter()
                for pcm, rate in self.speaker.synthesize_stream(text):
                    if not spoken:
                        # First audio chunk of this sentence: show its text (and the
                        # English original above it) on the web audio page.
                        if self.hub is not None:
                            self.hub.set_text(text, english)
                        spoken = True
                        metrics.record_stage("tts", time.perf_counter() - started)
                    if self.hub is not None:
                        self.hub.publish(pcm)
                    if self.local is not None:
                        self.local.write(pcm, rate)
            except Exception as exc:
                metrics.count_error("tts")
                print(f"Stream TTS error: {exc}", flush=True)
            finally:
                self.queue.task_done()

    def submit(self, text: str, english: str = "") -> None:
        if not text.strip():
            return
        self.start()
        try:
            self.queue.put_nowait((text, english))
            metrics.set_gauge("tts_queue", self.queue.qsize())
        except queue.Full:
            metrics.count_drop("tts_queue_full")
            metrics.set_gauge("tts_queue", self.queue.qsize())

    def stop(
        self, wait: bool = False, timeout: float = 90.0, drain: bool = True
    ) -> None:
        self._stop.set()
        if self.local is not None:
            try:
                self.local.close(drain=drain)
            except TypeError:
                self.local.close()
        if wait and self._thread is not None:
            self._thread.join(timeout=timeout)
