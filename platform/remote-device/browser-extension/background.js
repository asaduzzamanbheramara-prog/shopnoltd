const API = "https://devices.shopnoltd.dpdns.org";
const ALARM = "shopnoltd-browser-session-heartbeat";

async function heartbeat() {
  const { deviceId, sessionToken, expiresAt } = await chrome.storage.local.get(["deviceId", "sessionToken", "expiresAt"]);
  if (!deviceId || !sessionToken || !expiresAt || Date.now() >= expiresAt) {
    await chrome.storage.local.remove(["deviceId", "sessionToken", "expiresAt"]);
    return;
  }
  try {
    const response = await fetch(API + "/api/browser-session/heartbeat", {
      method: "POST",
      headers: { Authorization: "Bearer " + sessionToken, Accept: "application/json" }
    });
    if (response.status === 401 || response.status === 403) {
      await chrome.storage.local.remove(["deviceId", "sessionToken", "expiresAt", "sessionMode"]);
      return;
    }
    if (response.ok) {
      const result = await response.json();
      if (Number.isFinite(result.expires_in_seconds) && result.expires_in_seconds > 0) {
        await chrome.storage.local.set({ expiresAt: Date.now() + result.expires_in_seconds * 1000, sessionMode: result.session_mode || "fixed" });
      }
    }
  } catch (_) {
    // A transient network error is retried on the next alarm. Never log session tokens.
  }
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create(ALARM, { periodInMinutes: 1 });
  heartbeat();
});
chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create(ALARM, { periodInMinutes: 1 });
  heartbeat();
});
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === ALARM) heartbeat();
});

chrome.runtime.onMessage.addListener((message) => {
  if (message?.type === "SHOPNOLTD_HEARTBEAT_NOW") heartbeat();
});
