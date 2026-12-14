// Injected only into the signed-in Shopnoltd Devices origin.
const SHOPNOLTD_ORIGIN = "https://devices.shopnoltd.dpdns.org";
window.addEventListener("message", async (event) => {
  if (event.source !== window || event.origin !== SHOPNOLTD_ORIGIN) return;
  const data = event.data;
  if (!data || data.type !== "SHOPNOLTD_BROWSER_PAIR_REQUEST") return;
  if (
    typeof data.requestId !== "string" || !/^[0-9a-f-]{36}$/i.test(data.requestId) ||
    typeof data.deviceId !== "string" || !/^[A-Za-z0-9_-]{10,100}$/.test(data.deviceId) ||
    typeof data.pairingSecret !== "string" || data.pairingSecret.length < 32 || data.pairingSecret.length > 200 ||
    !["fixed", "renewable"].includes(data.sessionMode)
  ) return;
  let result;
  try {
    result = await chrome.runtime.sendMessage({
      type: "SHOPNOLTD_PAIR_BROWSER_SESSION",
      deviceId: data.deviceId,
      pairingSecret: data.pairingSecret,
      sessionMode: data.sessionMode
    });
  } catch (_) {
    result = { ok: false, message: "Shopnoltd extension service is unavailable. Reload the extension and try again." };
  }
  window.postMessage({
    type: "SHOPNOLTD_BROWSER_PAIR_RESULT",
    requestId: data.requestId,
    ok: result?.ok === true,
    message: typeof result?.message === "string" ? result.message : ""
  }, SHOPNOLTD_ORIGIN);
}, false);
