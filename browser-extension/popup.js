const status = document.getElementById("s");
const say = (message) => { status.textContent = message; };

document.getElementById("disconnect").onclick = () => {
  chrome.runtime.sendMessage({ type: "disconnect" }, result => say(result?.status === "disconnected" ? "Agent disconnected." : "Could not disconnect Agent."));
};

document.getElementById("workspace").onclick = () => {
  chrome.tabs.create({ url: "https://shopnoltd.dpdns.org/automation/browser" });
};

document.getElementById("grant").onclick = async () => {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.url) throw new Error("No active website tab.");
    const url = new URL(tab.url);
    if (!["http:", "https:"].includes(url.protocol)) throw new Error("Only normal http(s) websites are supported.");
    const granted = await chrome.permissions.request({ origins: [url.origin + "/*"] });
    say(granted ? "Site access granted locally: " + url.origin + ". Agent authentication is still unavailable." : "Site access was not granted.");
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
      else if (result?.attached != null) say("Current tab attached to Shopno Agent: " + origin);
      else say("No active tab could be attached.");
    });
  } catch (error) { say(error.message || "Could not attach this tab."); }
};

chrome.runtime.sendMessage({ type: "status" }, result => {
  if (chrome.runtime.lastError) return say("Extension ready · reload it, then connect from the signed-in Shopnoltd Agent Workspace.");
  if (result?.status === "connected") say("Connected");
  else if (result?.status === "connecting") say("Connecting · waiting for Shopnoltd Agent service…");
  else say("Not connected · use Connect Chrome / Edge in the signed-in Shopnoltd Agent Workspace.");
});