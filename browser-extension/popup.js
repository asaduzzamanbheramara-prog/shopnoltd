const s = document.getElementById("s");
document.getElementById("c").onclick = () => {
  chrome.runtime.sendMessage({ type: "connect", token: document.getElementById("t").value }, r => s.textContent = r?.status || "error");
};
document.getElementById("d").onclick = () => chrome.runtime.sendMessage({ type: "disconnect" }, r => s.textContent = r?.status || "error");
chrome.runtime.sendMessage({ type: "status" }, r => s.textContent = r?.status || "disconnected");

document.getElementById("grant").onclick = async () => {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.url) throw new Error("No active website tab.");
    const url = new URL(tab.url);
    if (!["http:", "https:"].includes(url.protocol)) throw new Error("Only normal http(s) websites are supported.");
    const granted = await chrome.permissions.request({ origins: [url.origin + "/*"] });
    s.textContent = granted ? "Site access granted: " + url.origin : "Site access was not granted.";
  } catch (error) { s.textContent = error.message || "Could not request site access."; }
};

document.getElementById("attach").onclick = () => {
  chrome.runtime.sendMessage({ type: "attach" }, result => {
    if (chrome.runtime.lastError) { s.textContent = chrome.runtime.lastError.message; return; }
    s.textContent = result?.attached != null ? "Current tab attached to Shopno Agent." : "No active tab to attach.";
  });
};

const open = url => chrome.tabs.create({ url });
document.getElementById("app").onclick = () => open("https://shopnoltd.dpdns.org/app");
document.getElementById("ai").onclick = () => open("https://shopnoltd.dpdns.org/ai");
document.getElementById("code").onclick = () => open("https://code-isolated.shopnoltd.dpdns.org/?folder=/mnt");
