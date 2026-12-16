const API = "https://devices.shopnoltd.dpdns.org";
const ALARM = "shopnoltd-browser-session-heartbeat";
const STORAGE_KEYS = ["deviceId", "sessionToken", "expiresAt", "sessionMode"];
const MAX_SESSION_SECONDS = 12 * 60 * 60;
let heartbeatInFlight = false;

async function clearSession() {
  await chrome.storage.local.remove(STORAGE_KEYS);
}

async function clearSessionIfCurrent(deviceId, sessionToken) {
  const current = await chrome.storage.local.get(["deviceId", "sessionToken"]);
  if (current.deviceId === deviceId && current.sessionToken === sessionToken) {
    await clearSession();
  }
}

async function heartbeat() {
  if (heartbeatInFlight) return;
  heartbeatInFlight = true;

  try {
    const { deviceId, sessionToken, expiresAt } = await chrome.storage.local.get(STORAGE_KEYS);
    if (!deviceId || !sessionToken || !Number.isSafeInteger(expiresAt) || Date.now() >= expiresAt) {
      await clearSessionIfCurrent(deviceId, sessionToken);
      return;
    }

    const response = await fetch(API + "/api/browser-session/heartbeat", {
      method: "POST",
      headers: {
        Authorization: "Bearer " + sessionToken,
        Accept: "application/json"
      }
    });

    if (response.status === 401 || response.status === 403) {
      await clearSessionIfCurrent(deviceId, sessionToken);
      return;
    }
    if (!response.ok) return;

    const result = await response.json().catch(() => null);
    if (
      result?.ok !== true ||
      result.device_id !== deviceId ||
      result.status !== "connected" ||
      !["fixed", "renewable"].includes(result.session_mode) ||
      !Number.isSafeInteger(result.expires_in_seconds) ||
      result.expires_in_seconds <= 0 ||
      result.expires_in_seconds > MAX_SESSION_SECONDS
    ) return;

    // A delayed response must never overwrite a replacement or disconnected session.
    const current = await chrome.storage.local.get(["deviceId", "sessionToken"]);
    if (current.deviceId !== deviceId || current.sessionToken !== sessionToken) return;

    await chrome.storage.local.set({
      expiresAt: Date.now() + result.expires_in_seconds * 1000,
      sessionMode: result.session_mode
    });
  } catch (_) {
    // Network failures are retried by the next alarm. Never log session credentials.
  } finally {
    heartbeatInFlight = false;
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
