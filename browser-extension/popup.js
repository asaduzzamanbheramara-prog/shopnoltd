const status = document.getElementById("s");
const presenceStatus = document.getElementById("presence");
const say = (message) => { status.textContent = message; };
const sayPresence = (message) => { presenceStatus.textContent = message; };

function send(message) {
  return new Promise((resolve, reject) => {
    chrome.runtime.sendMessage(message, result => {
      if (chrome.runtime.lastError) reject(new Error(chrome.runtime.lastError.message));
      else resolve(result);
    });
  });
}

document.getElementById("disconnect").onclick = async () => {
  try {
    const result = await send({ type: "disconnect" });
    say(result?.status === "disconnected" ? "Agent disconnected. Reconnect from the signed-in workspace." : "Could not disconnect Agent.");
  } catch (error) { say(error.message); }
};

document.getElementById("workspace").onclick = () => {
  chrome.tabs.create({ url: "https://shopnoltd.dpdns.org/automation/browser" });
};

let popupActiveTab = null;
const grantButton = document.getElementById("grant");
grantButton.disabled = true;
chrome.tabs.query({ active: true, currentWindow: true }).then(([tab]) => {
  popupActiveTab = tab || null;
  grantButton.disabled = false;
}).catch(() => {
  say("Could not identify the active tab. Reopen the extension popup and try again.");
});

grantButton.onclick = () => {
  try {
    // Invoke permissions.request directly in the click handler so Chrome sees
    // the user gesture; do not await tabs.query before requesting permission.
    if (!popupActiveTab?.url) throw new Error("No active website tab. Reopen this popup.");
    const url = new URL(popupActiveTab.url);
    if (!["http:", "https:"].includes(url.protocol)) throw new Error("Only normal http(s) websites are supported.");
    const origin = url.origin;
    chrome.permissions.request({ origins: [origin + "/*"] }).then(granted => {
      say(granted ? "Site access granted locally: " + origin : "Site access was not granted.");
    }).catch(error => say(error.message || "Could not request site access."));
  } catch (error) { say(error.message || "Could not request site access."); }
};

document.getElementById("attach").onclick = async () => {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.id || !tab.url || !/^https?:/.test(tab.url)) throw new Error("Open a normal website tab first.");
    const origin = new URL(tab.url).origin;
    if (!(await chrome.permissions.contains({ origins: [origin + "/*"] }))) throw new Error("Grant access to this site's origin first.");
    const result = await send({ type: "attach", tabId: tab.id });
    if (result?.attached == null) throw new Error(result?.error || "No tab could be attached.");
    say("Selected tab attached: " + origin + ". Browser actions still require workspace approval.");
  } catch (error) { say(error.message || "Could not attach this tab."); }
};

document.getElementById("pair").onclick = async () => {
  const deviceId = document.getElementById("device").value.trim();
  const pairingSecret = document.getElementById("code").value.trim();
  const button = document.getElementById("pair");
  if (!deviceId || !pairingSecret) return sayPresence("Enter the Browser Profile device ID and one-time pairing code.");
  button.disabled = true;
  sayPresence("Pairing browser profile securely…");
  try {
    const result = await send({ type: "pair_presence", deviceId, pairingSecret });
    document.getElementById("code").value = "";
    if (!result?.ok) throw new Error(result?.error || "Pairing failed.");
    sayPresence(result.heartbeatOk ? "Browser profile paired; presence heartbeat confirmed. Tab control remains a separate permission." : "Pairing accepted; first heartbeat is pending. Check Devices status before relying on presence.");
    await refreshConnectionStatus();
  } catch (error) {
    document.getElementById("code").value = "";
    sayPresence(error.message || "Pairing failed.");
  } finally { button.disabled = false; }
};

document.getElementById("unpair").onclick = async () => {
  try {
    await send({ type: "disconnect_presence" });
    sayPresence("Browser profile disconnected locally. Revoke server-side access in Shopnoltd Devices.");
  } catch (error) { sayPresence(error.message || "Could not disconnect profile."); }
};

async function refreshConnectionStatus() {
  try {
    const result = await send({ type: "status" });
    if (result?.status === "connected") say("Shopno Agent connected · approved tabs only.");
    else if (result?.status === "connecting") say("Connecting securely to Shopno Agent…");
    else say("Agent ready · open the signed-in workspace and choose Connect Chrome / Edge.");
    if (result?.presence?.status === "connected") {
      const mode = result.presence.mode === "renewable" ? "auto-renewing while active" : "fixed session";
      sayPresence("Profile connected · heartbeat recently confirmed: " + result.presence.deviceId + " · " + mode + ".");
      document.getElementById("device").value = result.presence.deviceId;
    } else if (result?.presence?.status === "pending") {
      sayPresence("Profile is paired, but its heartbeat is not recently confirmed. Check network and Devices status.");
      document.getElementById("device").value = result.presence.deviceId;
    } else {
      sayPresence("No browser profile paired in this extension.");
    }
  } catch (error) {
    // A failed runtime message means the service worker did not answer; do not
    // report the extension as installed or ready when its state is unknown.
    say("Could not reach the Shopnoltd extension service worker. Reload the extension in your browser and try again.");
    sayPresence("Browser profile status is unavailable until the extension service worker responds.");
  }
}

refreshConnectionStatus();
const statusTimer = setInterval(refreshConnectionStatus, 5000);
window.addEventListener("unload", () => clearInterval(statusTimer));
