const s = document.getElementById("s");
const send = (message) => new Promise((resolve) => {
  chrome.runtime.sendMessage(message, (response) => {
    const error = chrome.runtime.lastError;
    resolve(error ? { status: "error", message: error.message } : (response || { status: "error" }));
  });
});

async function refreshStatus() {
  const result = await send({ type: "status" });
  s.textContent = result.status === "connected"
    ? "Connected to Shopno Agent."
    : result.status === "connecting"
      ? "Connecting to Shopno Agent…"
      : "Not connected. Open Shopnoltd Agent Workspace and sign in.";
}

document.getElementById("d").onclick = async () => {
  const result = await send({ type: "disconnect" });
  s.textContent = result.status === "disconnected" ? "Disconnected." : "Could not disconnect.";
};

document.getElementById("allow").onclick = async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  let parsed = null;
  try { parsed = new URL(tab?.url || ""); } catch (_) {}
  if (!parsed || !["http:", "https:"].includes(parsed.protocol)) {
    s.textContent = "Open a normal website tab first.";
    return;
  }
  const origin = parsed.origin;
  chrome.permissions.request({ origins: [origin + "/*"] }, (granted) => {
    const error = chrome.runtime.lastError;
    s.textContent = error ? "Permission request failed." : granted
      ? "Site access granted for " + origin
      : "Site access was not granted.";
  });
};

document.getElementById("attach").onclick = async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  let origin = "";
  try { origin = new URL(tab?.url || "").origin; } catch (_) {}
  if (!origin || !await chrome.permissions.contains({ origins: [origin + "/*"] })) {
    s.textContent = "Use Allow this website first.";
    return;
  }
  const result = await send({ type: "attach" });
  s.textContent = result.attached != null ? "Current tab attached for this session." : "Could not attach this tab.";
};

document.getElementById("app").onclick = async () => {
  await chrome.storage.session.set({ manualDisconnect: false });
  chrome.tabs.create({ url: "https://shopnoltd.dpdns.org/ai" });
};
refreshStatus().catch(() => { s.textContent = "Could not read extension status."; });
