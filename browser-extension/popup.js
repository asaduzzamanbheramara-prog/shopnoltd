const status = document.getElementById("s");
const say = (message) => { status.textContent = message; };
const WORKSPACE = "https://shopnoltd.dpdns.org/automation/browser";

function openWorkspace() {
  chrome.tabs.create({ url: WORKSPACE });
}
document.getElementById("workspace").onclick = openWorkspace;

document.getElementById("start").onclick = async () => {
  const prompt = document.getElementById("goal").value.trim();
  if (!prompt) { say("Write a task first. You can also open the workspace directly."); return; }
  const field = document.getElementById("goal");
  try {
    field.focus();
    field.select();
    const copied = document.execCommand("copy");
    field.setSelectionRange(prompt.length, prompt.length);
    if (!copied) throw new Error("Clipboard copy was blocked by the browser.");
    say("Prompt copied. Paste it into the Agent Workspace and press Enter to submit.");
    openWorkspace();
  } catch (error) {
    say(error.message || "Could not copy the prompt. Open the workspace and paste it manually.");
  }
};

document.getElementById("connect").onclick = openWorkspace;
document.getElementById("disconnect").onclick = () => {
  chrome.runtime.sendMessage({ type: "disconnect" }, result => say(result?.status === "disconnected" ? "Agent disconnected. Reconnect from the signed-in workspace when needed." : "Could not disconnect Agent."));
};

document.getElementById("grant").onclick = async () => {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.url) throw new Error("No active website tab.");
    const url = new URL(tab.url);
    if (!["http:", "https:"].includes(url.protocol)) throw new Error("Only normal http(s) websites are supported.");
    const granted = await chrome.permissions.request({ origins: [url.origin + "/*"] });
    say(granted ? "Site access granted locally: " + url.origin + ". Attach this tab when ready." : "Site access was not granted.");
  } catch (error) { say(error.message || "Could not request site access."); }
};

document.getElementById("attach").onclick = async () => {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.id || !tab.url || !/^https?:/.test(tab.url)) throw new Error("Open a normal website tab first.");
    const origin = new URL(tab.url).origin;
    const allowed = await chrome.permissions.contains({ origins: [origin + "/*"] });
    if (!allowed) throw new Error("Grant access to this site's origin first.");
    chrome.runtime.sendMessage({ type: "attach" }, result => {
      if (chrome.runtime.lastError) say("Could not attach this tab. Reload the extension and try again.");
      else if (result?.attached != null) say("Current tab attached: " + origin + ". Browser actions still require workspace approval.");
      else say("No active tab could be attached.");
    });
  } catch (error) { say(error.message || "Could not attach this tab."); }
};

function refreshConnectionStatus() {
  chrome.runtime.sendMessage({ type: "status" }, result => {
    if (chrome.runtime.lastError) return say("Extension installed. Open the signed-in Agent Workspace to connect.");
    if (result?.status === "connected") say("Connected to Shopno Agent · approved tabs only.");
    else if (result?.status === "connecting") say("Connecting securely to Shopno Agent…");
    else say("Extension ready · open the signed-in Agent Workspace and choose Connect Chrome / Edge.");
  });
}
refreshConnectionStatus();
const statusTimer = setInterval(refreshConnectionStatus, 3000);
window.addEventListener("unload", () => clearInterval(statusTimer));
