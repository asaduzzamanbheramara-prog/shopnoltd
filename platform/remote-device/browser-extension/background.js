const API = "https://devices.shopnoltd.dpdns.org";
const ALARM = "shopnoltd-browser-session-heartbeat";
const STORAGE_KEYS = ["deviceId", "sessionToken", "expiresAt", "sessionMode"];

async function clearSession() {
  await chrome.storage.local.remove(STORAGE_KEYS);
}

async function heartbeat() {
  const { deviceId, sessionToken, expiresAt } = await chrome.storage.local.get(STORAGE_KEYS);
  if (!deviceId || !sessionToken || !Number.isFinite(expiresAt) || Date.now() >= expiresAt) {
    await clearSession();
    return;
  }

  try {
    const response = await fetch(API + "/api/browser-session/heartbeat", {
      method: "POST",
      headers: {
        Authorization: "Bearer " + sessionToken,
        Accept: "application/json"
      }
    });

    if (response.status === 401 || response.status === 403) {
      await clearSession();
      return;
    }
    if (!response.ok) return;

    const result = await response.json().catch(() => null);
    if (Number.isFinite(result?.expires_in_seconds) && result.expires_in_seconds > 0) {
      await chrome.storage.local.set({
        expiresAt: Date.now() + result.expires_in_seconds * 1000,
        sessionMode: result.session_mode === "renewable" ? "renewable" : "fixed"
      });
    }
  } catch (_) {
    // Network failures are retried by the next alarm. Never log session credentials.
  }
}

async function ensureHeartbeatAlarm() {
  await chrome.alarms.create(ALARM, { periodInMinutes: 1 });
}

chrome.runtime.onInstalled.addListener(() => {
  ensureHeartbeatAlarm();
  heartbeat();
});
chrome.runtime.onStartup.addListener(() => {
  ensureHeartbeatAlarm();
  heartbeat();
});
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === ALARM) heartbeat();
});
chrome.runtime.onMessage.addListener((message) => {
  if (message?.type === "SHOPNOLTD_HEARTBEAT_NOW") heartbeat();
});
