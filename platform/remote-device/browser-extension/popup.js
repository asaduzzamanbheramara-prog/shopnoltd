const API = "https://devices.shopnoltd.dpdns.org";
const $ = (id) => document.getElementById(id);
const STORAGE_KEYS = ["deviceId", "sessionToken", "expiresAt", "sessionMode"];
const MAX_SESSION_SECONDS = 12 * 60 * 60;

function setStatus(message, state = "info") {
  $("status").textContent = message;
  $("status").dataset.state = state;
}

async function showState() {
  const data = await chrome.storage.local.get(["deviceId", "sessionToken", "expiresAt", "sessionMode"]);
  $("device").value = data.deviceId || "";
  if (!data.deviceId) {
    setStatus("Not paired");
    return;
  }
  if (
    typeof data.sessionToken !== "string" ||
    data.sessionToken.length < 40 ||
    !["fixed", "renewable"].includes(data.sessionMode)
  ) {
    setStatus("Stored session is incomplete. Disconnect and pair this browser again.", "error");
    return;
  }
  if (!Number.isSafeInteger(data.expiresAt) || Date.now() >= data.expiresAt) {
    setStatus("Session expired. Pair this browser again.", "error");
    return;
  }
  const duration = data.sessionMode === "renewable"
    ? " · auto-renewing while active"
    : " · expires " + new Date(data.expiresAt).toLocaleString();
  setStatus("Paired device: " + data.deviceId + duration, "success");
}

$("pair").addEventListener("click", async () => {
  const deviceId = $("device").value.trim();
  const pairingSecret = $("code").value.trim();
  if (!deviceId || !pairingSecret) {
    setStatus("Enter both the device ID and one-time pairing code.", "error");
    return;
  }

  $("pair").disabled = true;
  $("revoke").disabled = true;
  setStatus("Pairing…");
  try {
    const response = await fetch(API + "/api/browser-session/consume", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ device_id: deviceId, pairing_secret: pairingSecret })
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = typeof result.detail === "string" ? result.detail : "Pairing failed. Check the device ID and one-time code.";
      throw new Error(detail);
    }

    if (
      result.ok !== true ||
      typeof result.device_id !== "string" ||
      result.device_id !== deviceId ||
      typeof result.session_token !== "string" ||
      result.session_token.length < 40 ||
      !["fixed", "renewable"].includes(result.session_mode) ||
      !Number.isSafeInteger(result.expires_in_seconds) ||
      result.expires_in_seconds <= 0 ||
      result.expires_in_seconds > MAX_SESSION_SECONDS
    ) {
      throw new Error("The server returned an invalid pairing response. Please try again.");
    }

    await chrome.storage.local.set({
      deviceId: result.device_id,
      sessionToken: result.session_token,
      expiresAt: Date.now() + result.expires_in_seconds * 1000,
      sessionMode: result.session_mode
    });
    $("code").value = "";
    setStatus("Paired. Presence heartbeat is scheduled.", "success");
    await chrome.runtime.sendMessage({ type: "SHOPNOLTD_HEARTBEAT_NOW" }).catch(() => {});
  } catch (error) {
    $("code").value = "";
    setStatus(error instanceof Error ? error.message : "Pairing failed. Please try again.", "error");
  } finally {
    $("pair").disabled = false;
    $("revoke").disabled = false;
  }
});

$("revoke").addEventListener("click", async () => {
  $("pair").disabled = true;
  $("revoke").disabled = true;
  try {
    await chrome.storage.local.remove(STORAGE_KEYS);
    $("code").value = "";
    setStatus("Disconnected locally. To revoke server-side access, use the Shopnoltd Devices dashboard.", "success");
    $("device").value = "";
  } finally {
    $("pair").disabled = false;
    $("revoke").disabled = false;
  }
});

showState().catch(() => setStatus("Could not read the local browser session.", "error"));
