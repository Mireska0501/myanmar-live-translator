// Helpers for /avatar-config and VRM model uploads (POST /avatar-upload).

// Tier 3 poke reaction: ask the server for an in-character LLM reply to a
// poke.  Resolves to {text, emotion, url} on success or null (the viewer then
// keeps the canned reaction); never rejects.
export async function requestPokeReply(kind) {
  try {
    const response = await fetch(
      `/avatar-poke?kind=${encodeURIComponent(kind)}`,
      { method: "POST" }
    );
    if (!response.ok) return null;
    const payload = await response.json();
    if (!payload || !payload.ok || !payload.text) return null;
    return payload;
  } catch (error) {
    return null;
  }
}

export async function fetchConfig() {
  const response = await fetch("/avatar-config", { cache: "no-store" });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

export async function uploadModel(file, { overwrite = false } = {}) {
  const name = file?.name || "";
  const query = `name=${encodeURIComponent(name)}${overwrite ? "&overwrite=1" : ""}`;
  const response = await fetch(`/avatar-upload?${query}`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: file,
  });
  let payload = null;
  try {
    payload = await response.json();
  } catch (error) {
    payload = null;
  }
  if (!response.ok) {
    const failure = new Error(payload?.error || `HTTP ${response.status}`);
    failure.code = payload?.code || "http";
    failure.status = response.status;
    throw failure;
  }
  return payload;
}

export async function deleteModel(name) {
  const response = await fetch(
    `/avatar-delete?name=${encodeURIComponent(name)}`,
    { method: "POST" }
  );
  let payload = null;
  try {
    payload = await response.json();
  } catch (error) {
    payload = null;
  }
  if (!response.ok) {
    const failure = new Error(payload?.error || `HTTP ${response.status}`);
    failure.code = payload?.code || "http";
    failure.status = response.status;
    throw failure;
  }
  return payload;
}
