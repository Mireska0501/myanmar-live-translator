"""LAN audio stream for the live subtitle server (Howard TTS rendered on the Mac)."""

from __future__ import annotations

import queue
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .tts import HowardSpeaker, SAMPLE_RATE

PAGE = """<!doctype html>
<html lang="my">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Burmese audio</title>
<style>body{background:#111;color:#fff;font:18px system-ui;display:grid;
place-items:center;height:100vh;margin:0}div{text-align:center}button{padding:12px 22px;
border-radius:10px;border:1px solid #666;background:#222;color:#fff;cursor:pointer;font-size:17px}
#status{margin-top:14px;color:#9c9;font-size:15px;min-height:22px}</style></head>
<body><div>
<button id="go">Play Burmese audio</button>
<div id="status">အသံ ဖွင့်ဖို့ ခလုတ်ကို နှိပ်ပါ</div>
</div><script>
const SR = 24000;
let ctx = null, at = 0;
async function start() {
  const go = document.getElementById('go');
  const status = document.getElementById('status');
  go.disabled = true;
  status.textContent = 'အသံ stream ရနေပြီ …';
  ctx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: SR });
  await ctx.resume();
  let response;
  try { response = await fetch('/pcm'); }
  catch (error) { status.textContent = 'server နဲ့ မဆက်သွယ်နိုင်ပါ'; go.disabled = false; return; }
  const reader = response.body.getReader();
  let carry = new Uint8Array(0);
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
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
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const count = bytes.length / 2;
    const samples = new Float32Array(count);
    for (let i = 0; i < count; i++) samples[i] = view.getInt16(i * 2, true) / 32768;
    const buffer = ctx.createBuffer(1, count, SR);
    buffer.copyToChannel(samples, 0);
    const source = ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(ctx.destination);
    const startAt = Math.max(at, ctx.currentTime + 0.03);
    source.start(startAt);
    at = startAt + buffer.duration;
  }
  status.textContent = 'stream ရပ်သွားပါပြီ';
}
document.getElementById('go').onclick = start;
</script></body></html>"""


class StreamHub:
    """Fans out generated PCM chunks to every connected browser."""

    def __init__(
        self, speed: float = 1.0, on_subscribe: Any | None = None
    ) -> None:
        self.subscribers: set[queue.Queue[bytes]] = set()
        self.lock = threading.Lock()
        self.speed = max(0.5, min(2.0, speed))
        self.on_subscribe = on_subscribe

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
        for subscriber in subscribers:
            try:
                subscriber.put_nowait(pcm)
            except queue.Full:
                pass


class StreamHandler(BaseHTTPRequestHandler):
    hub: StreamHub = StreamHub()

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _html(self, body: str) -> None:
        encoded = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in {"/", "/index.html"}:
            self._html(PAGE)
            return
        if path == "/pcm":
            self._pcm_stream()
            return
        if path == "/stream":
            self._stream()
            return
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _pcm_stream(self) -> None:
        """Low-latency path: raw s16le PCM for the browser's Web Audio queue."""
        subscriber = self.hub.subscribe()
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()

        if self.hub.speed == 1.0:
            try:
                while True:
                    pcm = subscriber.get()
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
                    pcm = subscriber.get()
                    encoder.stdin.write(pcm)
                    encoder.stdin.flush()
            except (BrokenPipeError, OSError, EOFError):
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
                    pcm = subscriber.get()
                    encoder.stdin.write(pcm)
                    encoder.stdin.flush()
            except (BrokenPipeError, OSError, EOFError):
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
) -> ThreadingHTTPServer:
    hub.speed = max(0.5, min(2.0, speed))
    handler = type("BoundHandler", (StreamHandler,), {"hub": hub})
    server = QuietHTTPServer((host, port), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True, name="audio-stream")
    thread.start()
    return server


class StreamTTSWorker:
    """Synthesizes Burmese speech and pushes it into the audio stream."""

    def __init__(self, hub: StreamHub, speaker: HowardSpeaker) -> None:
        self.hub = hub
        self.speaker = speaker
        self.queue: queue.Queue[str] = queue.Queue(maxsize=3)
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
            print(f"Stream TTS unavailable: {exc}", flush=True)
            return
        while True:
            if self._stop.is_set() and self.queue.empty():
                break
            try:
                text = self.queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                for pcm, _ in self.speaker.synthesize_stream(text):
                    self.hub.publish(pcm)
            except Exception as exc:
                print(f"Stream TTS error: {exc}", flush=True)
            finally:
                self.queue.task_done()

    def submit(self, text: str) -> None:
        if not text.strip():
            return
        self.start()
        try:
            self.queue.put_nowait(text)
        except queue.Full:
            pass

    def stop(self, wait: bool = False, timeout: float = 90.0) -> None:
        self._stop.set()
        if wait and self._thread is not None:
            self._thread.join(timeout=timeout)
