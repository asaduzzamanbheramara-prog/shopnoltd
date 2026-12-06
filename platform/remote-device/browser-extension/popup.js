const API = "https://devices.shopnoltd.dpdns.org";
const $ = (id) => document.getElementById(id);
async function showState() {
  const data = await chrome.storage.local.get(["deviceId", "expiresAt"]);
  $("device").value = data.deviceId || "";
  $("status").textContent = data.deviceId ? "Paired device: " + data.deviceId + (data.expiresAt ? " · session expires " + new Date(data.expiresAt).toLocaleString() : "") : "Not paired";
}
$("pair").addEventListener("click", async () => {
  const deviceId = $("device").value.trim();
  const pairingSecret = $("code").value.trim();
  if (!deviceId || !pairingSecret) { $("status").textContent = "Enter both the device ID and one-time pairing code."; return; }
  $("pair").disabled = true;
  $("status").textContent = "Pairing…";
  try {
    const response = await fetch(API + "/api/browser-session/consume", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ device_id: deviceId, pairing_secret: pairingSecret })
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Pairing failed");
    await chrome.storage.local.set({ deviceId: result.device_id, sessionToken: result.session_token, expiresAt: Date.now() + result.expires_in_seconds * 1000 });
    $("code").value = "";
    $("status").textContent = "Paired. Presence heartbeat is active.";
    await chrome.runtime.sendMessage({ type: "SHOPNOLTD_HEARTBEAT_NOW" }).catch(() => {});
  } catch (error) { $("status").textContent = error.message; }
  finally { $("pair").disabled = false; }
});
$("revoke").addEventListener("click", async () => {
  await chrome.storage.local.remove(["deviceId", "sessionToken", "expiresAt"]);
  $("code").value = "";
  $("status").textContent = "Disconnected locally. To revoke server-side access, use the Shopnoltd Devices dashboard.";
});
showState();
