// Helpers for /avatar-config and VRM model uploads (POST /avatar-upload).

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
