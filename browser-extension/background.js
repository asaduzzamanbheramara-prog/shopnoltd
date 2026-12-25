// Service worker: keeps a WebSocket to the agent service and executes browser commands.
// Safety model:
//  - The agent can only operate tabs IT opened (or tabs you attach from the popup), never your other tabs.
//  - Every command re-checks that you granted this extension access to the tab's site.
//  - Only http(s) URLs. Password fields are never typed into. Typed text is not logged.
//  - Every action is logged to chrome.storage.local ("log", last 200).
const AGENT_WS = "wss://agent.shopnoltd.dpdns.org/ws/ext";
const DEVICE_API = "https://devices.shopnoltd.dpdns.org";
const PRESENCE_ALARM = "shopnoltd-unified-presence-heartbeat";
const PRESENCE_KEYS = ["presenceDeviceId", "presenceToken", "presenceExpiresAt", "presenceMode", "presenceLastHeartbeatAt", "presenceHeartbeatToken"];
const MAX_PRESENCE_SECONDS = 12 * 60 * 60;
let presenceHeartbeatInFlight = false;

async function clearPresenceIfCurrent(deviceId, sessionToken) {
  const current = await chrome.storage.local.get(["presenceDeviceId", "presenceToken"]);
  if (current.presenceDeviceId === deviceId && current.presenceToken === sessionToken) {
    await chrome.storage.local.remove(PRESENCE_KEYS);
  }
}

async function presenceHeartbeat() {
  if (presenceHeartbeatInFlight) return false;
  presenceHeartbeatInFlight = true;
  try {
  const current = await chrome.storage.local.get(PRESENCE_KEYS);
  const { presenceDeviceId: deviceId, presenceToken: sessionToken, presenceExpiresAt: expiresAt } = current;
  if (!deviceId || !sessionToken) return false;
  if (!Number.isSafeInteger(expiresAt) || Date.now() >= expiresAt) {
    await clearPresenceIfCurrent(deviceId, sessionToken);
    return false;
  }
    const response = await fetch(DEVICE_API + "/api/browser-session/heartbeat", {
      method: "POST",
      headers: { Authorization: "Bearer " + sessionToken, Accept: "application/json" }
    });
    if (response.status === 401 || response.status === 403) {
      await clearPresenceIfCurrent(deviceId, sessionToken);
      return false;
    }
    if (!response.ok) return false;
    const result = await response.json().catch(() => null);
    if (result?.ok !== true || result.device_id !== deviceId ||
        result.status !== "connected" ||
        !["fixed", "renewable"].includes(result.session_mode) ||
        !Number.isSafeInteger(result.expires_in_seconds) ||
        result.expires_in_seconds <= 0 ||
        result.expires_in_seconds > MAX_PRESENCE_SECONDS) return false;
    const latest = await chrome.storage.local.get(["presenceDeviceId", "presenceToken"]);
    if (latest.presenceDeviceId !== deviceId || latest.presenceToken !== sessionToken) return false;
    await chrome.storage.local.set({
      presenceExpiresAt: Date.now() + result.expires_in_seconds * 1000,
      presenceMode: result.session_mode,
      presenceLastHeartbeatAt: Date.now(),
      presenceHeartbeatToken: sessionToken
    });
    return true;
  } catch (_) {
    // Retry on the next alarm; never log browser-session credentials.
    return false;
  } finally {
    presenceHeartbeatInFlight = false;
  }
}

async function ensurePresenceAlarm() {
  await chrome.alarms.create(PRESENCE_ALARM, { periodInMinutes: 1 });
}
chrome.runtime.onInstalled.addListener(() => { ensurePresenceAlarm(); presenceHeartbeat(); });
chrome.runtime.onStartup.addListener(() => { ensurePresenceAlarm(); presenceHeartbeat(); });
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === PRESENCE_ALARM) presenceHeartbeat();
});

const MAX_LOG = 200;
let ws = null;
let authed = false;
let keepAlive = null;
let manualDisconnect = true;
let connectionGeneration = 0;

// ---------- agent tab registry (survives service-worker restarts) ----------
// Serialize read-modify-write operations so concurrent opens, attaches, and
// tab-close events cannot overwrite each other's session registry updates.
let agentTabsMutation = Promise.resolve();
async function readAgentTabs() {
  const { tabs = [] } = await chrome.storage.session.get("tabs");
  return tabs;
}
async function agentTabs() {
  await agentTabsMutation;
  return readAgentTabs();
}
function mutateAgentTabs(mutator) {
  const operation = agentTabsMutation.then(async () => {
    const tabs = await readAgentTabs();
    const { last } = await chrome.storage.session.get("last");
    const next = mutator(tabs, last);
    await chrome.storage.session.set({ tabs: next.tabs, last: next.last });
    return next;
  });
  agentTabsMutation = operation.catch(() => {});
  return operation;
}
async function addAgentTab(id) {
  return mutateAgentTabs((tabs) => {
    if (!tabs.includes(id)) tabs.push(id);
    return { tabs, last: id };
  });
}
chrome.tabs.onRemoved.addListener((id) => {
  mutateAgentTabs((tabs, last) => {
    const remaining = tabs.filter((tabId) => tabId !== id);
    return { tabs: remaining, last: last === id ? remaining[remaining.length - 1] : last };
  }).catch(() => {});
});

// ---------- log ----------
async function log(entry) {
  const { log = [] } = await chrome.storage.local.get("log");
  log.push({ t: Date.now(), ...entry });
  await chrome.storage.local.set({ log: log.slice(-MAX_LOG) });
}

// ---------- connection ----------
function connect(grant) {
  if (typeof grant !== "string" || grant.length < 40 || grant.length > 64) return;
  // Grants are single-use and memory-only. Reconnect requires a fresh owner-authorized grant.
  manualDisconnect = false;
  const generation = ++connectionGeneration;
  const previous = ws;
  ws = null;
  if (previous) previous.close();
  authed = false;
  if (keepAlive) clearInterval(keepAlive);

  const socket = new WebSocket(AGENT_WS);
  ws = socket;
  socket.onopen = () => {
    if (ws === socket) socket.send(JSON.stringify({ type: "auth", grant }));
  };
  socket.onmessage = async (e) => {
    if (ws !== socket) return;
    let cmd;
    try { cmd = JSON.parse(e.data); } catch { return; }
    if (cmd.type === "auth_ok") { authed = true; return; }
    if (!authed || !cmd.id) return;
    let out;
    try { out = { id: cmd.id, ok: true, ...(await run(cmd)) }; }
    catch (err) {
      await log({ action: cmd.action, ok: false, error: String(err).slice(0, 200) });
      out = { id: cmd.id, ok: false, error: String(err) };
    }
    if (ws === socket && socket.readyState === 1) socket.send(JSON.stringify(out));
  };
  socket.onclose = (event) => {
    if (generation !== connectionGeneration) return;
    ws = null;
    authed = false;
    if (keepAlive) clearInterval(keepAlive);
    keepAlive = null;
    if (event.code === 4401 || event.code === 4403) {
      return;
    }
  };
  socket.onerror = () => {};
  keepAlive = setInterval(() => {
    if (ws === socket && socket.readyState === 1) socket.send(JSON.stringify({ ping: 1 }));
  }, 20000);
}

// ---------- helpers ----------
function isHttp(url) {
  try { return /^https?:$/.test(new URL(url).protocol); } catch { return false; }
}
async function siteAllowed(url) {
  try {
    const u = new URL(url);
    if (!/^https?:$/.test(u.protocol)) return false;
    return await chrome.permissions.contains({ origins: [u.origin + "/*"] });
  } catch { return false; }
}
async function waitLoad(tabId, ms = 15000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const t = await chrome.tabs.get(tabId);
    if (t.status === "complete") return true;
    await new Promise((r) => setTimeout(r, 300));
  }
  throw new Error("page load timed out; tab remains open and can be inspected with snapshot");
}
// Watch navigation before dispatching a click so fast redirects are not missed.
// SPA clicks fall back quickly; real navigations wait for the tab's complete event.
function watchTabNavigation(tabId, startTimeoutMs = 500, completeTimeoutMs = 15000) {
  let started = false;
  let timer;
  let resolvePromise;
  let rejectPromise;
  const promise = new Promise((resolve, reject) => {
    resolvePromise = resolve;
    rejectPromise = reject;
  });
  const finish = (navigated) => {
    clearTimeout(timer);
    chrome.tabs.onUpdated.removeListener(onUpdated);
    resolvePromise(navigated);
  };
  const fail = (message) => {
    clearTimeout(timer);
    chrome.tabs.onUpdated.removeListener(onUpdated);
    rejectPromise(new Error(message));
  };
  const onUpdated = (updatedTabId, changeInfo) => {
    if (updatedTabId !== tabId) return;
    if (changeInfo.status === "loading" || changeInfo.url) {
      if (!started) {
        started = true;
        clearTimeout(timer);
        timer = setTimeout(
          () => fail("navigation started but did not complete; inspect the tab before retrying"),
          completeTimeoutMs
        );
      }
    }
    if (started && changeInfo.status === "complete") finish(true);
  };
  chrome.tabs.onUpdated.addListener(onUpdated);
  timer = setTimeout(() => finish(false), startTimeoutMs);
  return { promise, cancel: () => finish(false) };
}

async function inPage(tabId, fn, args) {
  const [r] = await chrome.scripting.executeScript({ target: { tabId }, func: fn, args });
  return r.result;
}

async function capturePreview(tabId) {
  const tab = await chrome.tabs.get(tabId);
  // Never steal focus to capture another tab. Preview only the agent tab if it is
  // already the user's active tab and site access is still granted.
  if (!tab.active || !(await siteAllowed(tab.url))) return null;
  // A browser may deny visible-tab capture even when page scripting is allowed
  // (for example, a temporary activeTab grant is unavailable). Preview is
  // optional: never turn a successful navigation/click/type into a failed action.
  try {
    return await chrome.tabs.captureVisibleTab(tab.windowId, { format: "jpeg", quality: 45 });
  } catch {
    return null;
  }
}

async function waitVisible(tabId, selector, ms = 15000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const visible = await inPage(tabId, (sel) => {
      const element = document.querySelector(sel);
      return !!element && !!(element.offsetWidth || element.offsetHeight || element.getClientRects().length);
    }, [selector]);
    if (visible) return true;
    await new Promise(resolve => setTimeout(resolve, 300));
  }
  return false;
}

async function run(cmd) {
  if (cmd.action === "open") {
    if (!isHttp(cmd.url)) throw new Error("only http(s) URLs");
    const t = await chrome.tabs.create({ url: cmd.url });
    await addAgentTab(t.id);
    await waitLoad(t.id);
    const t2 = await chrome.tabs.get(t.id);
    const image = await capturePreview(t.id);
    await log({ action: "open", host: new URL(t2.url || cmd.url).host, ok: true });
    return { tabId: t.id, url: t2.url, title: t2.title || "", image };
  }

  const { last } = await chrome.storage.session.get("last");
  const tabId = cmd.tabId ?? last;
  if (tabId == null) throw new Error("no agent tab: use open first");
  if (!(await agentTabs()).includes(tabId)) throw new Error("not an agent tab");
  const tab = await chrome.tabs.get(tabId);   // throws if closed
  if (!(await siteAllowed(tab.url))) {
    throw new Error("site not approved: ask the user to grant this extension access to " + new URL(tab.url).origin);
  }
  const host = new URL(tab.url).host;

  switch (cmd.action) {
    case "snapshot": {
      const snapshot = await inPage(tabId, () => {
        const visible = el => !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
        const selectorFor = el => {
          if (el.id) return "#" + CSS.escape(el.id);
          const name = el.getAttribute("name");
          if (name) return el.tagName.toLowerCase() + '[name="' + name.replace(/"/g, '\\"') + '"]';
          const path = [];
          let node = el;
          while (node && node.nodeType === 1 && path.length < 5) {
            const tag = node.tagName.toLowerCase();
            let index = 1, sibling = node;
            while ((sibling = sibling.previousElementSibling)) if (sibling.tagName === node.tagName) index++;
            path.unshift(tag + ":nth-of-type(" + index + ")");
            node = node.parentElement;
          }
          return path.join(" > ");
        };
        const controls = [...document.querySelectorAll('a[href],button,input:not([type="password"]),textarea,select,[role="button"],[contenteditable="true"]')]
          .filter(visible).slice(0, 120).map((el, index) => {
            const tag = el.tagName.toLowerCase();
            const label = el.labels?.[0]?.innerText || el.getAttribute("aria-label") || el.getAttribute("placeholder") || el.innerText || el.textContent || "";
            return { ref: "c" + (index + 1), role: el.getAttribute("role") || (tag === "a" ? "link" : tag === "button" ? "button" : tag),
              label: String(label).trim().slice(0, 180), type: el.getAttribute("type") || "", selector: selectorFor(el) };
          });
        return { headings: [...document.querySelectorAll("h1,h2,h3")].filter(visible).slice(0, 30).map(x => x.innerText.trim().slice(0, 180)),
          controls, text: document.body.innerText.slice(0, 12000) };
      }, []);
      const image = await capturePreview(tabId);
      await log({ action: "snapshot", host, controls: snapshot.controls.length, ok: true });
      return { url: tab.url, title: tab.title || "", snapshot, image };
    }
    case "get_text": {
      const text = await inPage(tabId, () => document.body.innerText.slice(0, 20000), []);
      const image = await capturePreview(tabId);
      await log({ action: "get_text", host, ok: true });
      return { url: tab.url, title: tab.title || "", text, image };
    }
    case "click": {
      const navigation = watchTabNavigation(tabId);
      let clicked;
      try {
        clicked = await inPage(tabId, (sel) => {
          const el = document.querySelector(sel); if (!el) return false; el.click(); return true;
        }, [String(cmd.selector).slice(0, 500)]);
      } catch (error) {
        navigation.cancel();
        throw error;
      }
      if (clicked) await navigation.promise;
      else navigation.cancel();
      // Read the tab after any navigation event rather than returning stale metadata.
      const currentTab = await chrome.tabs.get(tabId);
      const image = await capturePreview(tabId);
      await log({ action: "click", host, selector: String(cmd.selector).slice(0, 100), ok: clicked });
      return { clicked, url: currentTab.url, title: currentTab.title || "", image };
    }
    case "select": {
      const r = await inPage(tabId, (sel, value) => {
        const el = document.querySelector(sel);
        if (!(el instanceof HTMLSelectElement)) return "not_a_select";
        const option = [...el.options].find(item => item.value === value || item.label === value || item.textContent.trim() === value);
        if (!option || option.disabled) return "option_not_found";
        const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value")?.set;
        if (!setter) return "not_selectable";
        setter.call(el, option.value);
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.dispatchEvent(new Event("change", { bubbles: true }));
        return "ok";
      }, [String(cmd.selector).slice(0, 500), String(cmd.value).slice(0, 1000)]);
      if (r !== "ok") throw new Error("select failed: " + r);
      const image = await capturePreview(tabId);
      await log({ action: "select", host, selector: String(cmd.selector).slice(0, 100), ok: true });
      return { selected: true, url: tab.url, title: tab.title || "", image };
    }
    case "check":
    case "uncheck": {
      const desired = cmd.action === "check";
      const r = await inPage(tabId, (sel, checked) => {
        const el = document.querySelector(sel);
        if (!(el instanceof HTMLInputElement) || !["checkbox", "radio"].includes(el.type)) return "not_a_checkbox_or_radio";
        if (el.disabled) return "disabled";
        if (el.checked !== checked) {
          const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "checked")?.set;
          if (!setter) return "not_checkable";
          setter.call(el, checked);
          el.dispatchEvent(new Event("input", { bubbles: true }));
          el.dispatchEvent(new Event("change", { bubbles: true }));
        }
        return "ok";
      }, [String(cmd.selector).slice(0, 500), desired]);
      if (r !== "ok") throw new Error(cmd.action + " failed: " + r);
      const image = await capturePreview(tabId);
      await log({ action: cmd.action, host, selector: String(cmd.selector).slice(0, 100), ok: true });
      return { [cmd.action + "ed"]: true, url: tab.url, title: tab.title || "", image };
    }
    case "type": {
      const r = await inPage(tabId, (sel, txt) => {
        const el = document.querySelector(sel); if (!el) return "not_found";
        const autocomplete = String(el.getAttribute("autocomplete") || "").toLowerCase();
        const fieldName = [el.name, el.id, el.getAttribute("aria-label")].join(" ").toLowerCase();
        if (el.type === "password" || ["current-password", "new-password", "one-time-code", "cc-number", "cc-csc", "cc-exp", "cc-exp-month", "cc-exp-year"].includes(autocomplete) || /(password|passcode|otp|one.?time|card.?number|cvv|cvc|security.?code)/.test(fieldName)) return "sensitive_field_blocked";
        if (el.disabled || el.readOnly || !(el.offsetWidth || el.offsetHeight || el.getClientRects().length)) return "field_not_editable";
        el.focus();
        if (el.isContentEditable) {
          el.textContent = txt;
          el.dispatchEvent(new InputEvent("input", { bubbles: true }));
          return "ok";
        }
        const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
        const setter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
        if (!setter) return "not_typable";
        setter.call(el, txt);                       // works with React/Vue controlled inputs
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.dispatchEvent(new Event("change", { bubbles: true }));
        return "ok";
      }, [String(cmd.selector).slice(0, 500), String(cmd.text).slice(0, 5000)]);
      await log({ action: "type", host, selector: String(cmd.selector).slice(0, 100), chars: String(cmd.text).length, ok: r === "ok" });
      if (r !== "ok") throw new Error("type failed: " + r);
      const image = await capturePreview(tabId);
      return { typed: true, url: tab.url, title: tab.title || "", image };
    }
    case "scroll": {
      await inPage(tabId, () => window.scrollBy(0, window.innerHeight * 0.8), []);
      const image = await capturePreview(tabId);
      await log({ action: "scroll", host, ok: true });
      return { scrolled: true, url: tab.url, title: tab.title || "", image };
    }
    case "wait_for": {
      const selector = String(cmd.selector).slice(0, 500);
      const visible = await waitVisible(tabId, selector);
      if (!visible) throw new Error("wait_for timed out: selector not visible");
      const image = await capturePreview(tabId);
      await log({ action: "wait_for", host, selector: selector.slice(0, 100), ok: true });
      return { visible: true, url: tab.url, title: tab.title || "", image };
    }
    case "screenshot": {
      const image = await capturePreview(tabId);
      if (!image) throw new Error("activate the approved Agent tab to capture its preview");
      await log({ action: "screenshot", host, ok: true });
      return { image, url: tab.url, title: tab.title || "" };
    }
    default:
      throw new Error("unknown action");
  }
}

// ---------- messages from the extension popup only ----------
chrome.runtime.onMessage.addListener((m, sender, reply) => {
  if (sender.id !== chrome.runtime.id) return;
  if (m.type === "disconnect") {
    manualDisconnect = true;
    const socket = ws;
    ws = null;
    authed = false;
    if (keepAlive) clearInterval(keepAlive);
    keepAlive = null;
    if (socket) socket.close();
    reply({ status: "disconnected" });
  } else if (m.type === "status") {
    Promise.all([chrome.storage.local.get(PRESENCE_KEYS)]).then(([presence]) => {
      reply({
        status: ws && ws.readyState === 1 && authed ? "connected" : (ws ? "connecting" : "disconnected"),
        presence: presence.presenceDeviceId && presence.presenceToken &&
          Number.isSafeInteger(presence.presenceExpiresAt) && Date.now() < presence.presenceExpiresAt
          ? {
              status: presence.presenceHeartbeatToken === presence.presenceToken &&
                Number.isSafeInteger(presence.presenceLastHeartbeatAt) &&
                Date.now() - presence.presenceLastHeartbeatAt < 180000 ? "connected" : "pending",
              deviceId: presence.presenceDeviceId,
              mode: presence.presenceMode,
              expiresAt: presence.presenceExpiresAt,
              lastHeartbeatAt: presence.presenceLastHeartbeatAt || null
            }
          : { status: "disconnected" }
      });
    });
    return true;
  } else if (m.type === "pair_presence") {
    (async () => {
      const deviceId = String(m.deviceId || "").trim();
      const pairingSecret = String(m.pairingSecret || "").trim();
      if (!deviceId || !pairingSecret) throw new Error("Device ID and one-time pairing code are required.");
      const response = await fetch(DEVICE_API + "/api/browser-session/consume", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ device_id: deviceId, pairing_secret: pairingSecret })
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Browser pairing failed.");
      if (result.ok !== true || result.device_id !== deviceId ||
          typeof result.session_token !== "string" || result.session_token.length < 40 ||
          !["fixed", "renewable"].includes(result.session_mode) ||
          !Number.isSafeInteger(result.expires_in_seconds) || result.expires_in_seconds <= 0 ||
          result.expires_in_seconds > MAX_PRESENCE_SECONDS) {
        throw new Error("The server returned an invalid pairing response.");
      }
      await chrome.storage.local.set({
        presenceDeviceId: deviceId,
        presenceToken: result.session_token,
        presenceExpiresAt: Date.now() + result.expires_in_seconds * 1000,
        presenceMode: result.session_mode,
        presenceLastHeartbeatAt: null,
        presenceHeartbeatToken: null
      });
      const heartbeatOk = await presenceHeartbeat();
      return { ok: true, heartbeatOk };
    })().then(reply).catch(error => reply({ ok: false, error: error.message || "Pairing failed." }));
    return true;
  } else if (m.type === "disconnect_presence") {
    chrome.storage.local.remove(PRESENCE_KEYS).then(() => reply({ ok: true }));
    return true;
  } else if (m.type === "attach") {
    (async () => {
      if (!Number.isInteger(m.tabId) || m.tabId < 0) throw new Error("A valid tab ID is required.");
      const tab = await chrome.tabs.get(m.tabId);
      if (!tab || !isHttp(tab.url)) throw new Error("Only normal http(s) website tabs can be attached.");
      if (!(await siteAllowed(tab.url))) throw new Error("Grant this site's origin before attaching the tab.");
      await addAgentTab(tab.id);
      return { attached: tab.id };
    })().then(reply).catch(error => reply({ attached: null, error: error.message || "Could not attach tab." }));
    return true;
  } else if (m.type === "log") {
    chrome.storage.local.get("log").then((result) => reply({ log: result.log || [] }));
    return true;
  }
  return true;
});

// ---------- signed-in Shopnoltd website -> extension one-time grant bridge ----------
chrome.runtime.onMessageExternal.addListener((message, sender, reply) => {
  let origin = "";
  try { origin = new URL(sender.url || "").origin; } catch {}
  if (origin !== "https://shopnoltd.dpdns.org") {
    reply({ ok: false, error: "Untrusted website origin." });
    return false;
  }
  if (message?.type !== "connect_with_grant" || typeof message.grant !== "string") {
    reply({ ok: false, error: "Unsupported connection request." });
    return false;
  }
  if (message.grant.length < 40 || message.grant.length > 64) {
    reply({ ok: false, error: "Invalid one-time connection grant." });
    return false;
  }
  try {
    manualDisconnect = false;
    connect(message.grant);
    reply({ ok: true, status: "connecting" });
  } catch {
    reply({ ok: false, error: "Could not start the authenticated connection." });
  }
  return false;
});
