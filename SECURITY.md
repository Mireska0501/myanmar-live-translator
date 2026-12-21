# Security Policy

## Scope

**Myanmar Live Translator** runs entirely on the local machine. No audio, text, or
telemetry is sent to any remote service; the only outbound network access is
downloading model weights from Hugging Face (see `MODELS.md`).

## Security notes

- **Gradio UI** listens on `127.0.0.1:7860` (local only) and has no login.
  Do not bind it to a public interface.
- **LAN audio stream** (`--web`, default `0.0.0.0:8765`) has **no
  authentication**. Anyone who can reach port 8765 on your network can
  listen to the translated audio and read the subtitles. Use it only on a
  trusted local network; close it when not needed. If you need it on a
  shared network, restrict access with a firewall or an authenticated proxy.
- **No credentials in the repository.** Model downloads that require a
  Hugging Face token (the gated VoxNexus-MT model) use your local
  `hf auth login` token; tokens are never stored in this repository. Do not
  commit `.env` files, tokens, or model weights.
- **Model files are untrusted input.** Only download weights from the
  official sources listed in `MODELS.md` / `MODELS_USAGE.md`. `third_party/`
  builds (e.g. `voxnexus-mt.cpp`) are compiled locally from upstream source.
- **Microphone / system audio**: the app records audio only while a session
  is running (or while the push-to-talk button is held). macOS will ask for
  microphone permission.

## Reporting a vulnerability

Please report security issues privately to the repository owner (e.g. via a
GitHub security advisory or direct message) rather than opening a public
issue with exploit details. Include steps to reproduce, affected version /
commit, and impact. We will acknowledge reports as soon as possible and
coordinate a fix and disclosure.
