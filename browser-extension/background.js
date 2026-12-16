// Service worker: keeps a WebSocket to the agent service and executes browser commands.
// Safety model:
//  - The agent can only operate tabs IT opened (or tabs you attach from the popup), never your other tabs.
//  - Every command re-checks that you granted this extension access to the tab's site.
//  - Only http(s) URLs. Password fields are never typed into. Typed text is not logged.
//  - Every action is logged to chrome.storage.local ("log", last 200).
const AGENT_WS = "wss://agent.shopnoltd.dpdns.org/ws/ext";
const MAX_LOG = 200;
let ws = null;
let authed = false;
let keepAlive = null;
let reconnectTimer = null;
let reconnectAttempt = 0;
let authToken = null;
let manualDisconnect = false;
let connectionGeneration = 0;

// ---------- agent tab registry (survives service-worker restarts) ----------
async function agentTabs() {
  const { tabs = [] } = await chrome.storage.session.get("tabs");
  return tabs;
}
async function addAgentTab(id) {
  const tabs = await agentTabs();
  if (!tabs.includes(id)) tabs.push(id);
  await chrome.storage.session.set({ tabs, last: id });
}
chrome.tabs.onRemoved.addListener(async (id) => {
  const tabs = (await agentTabs()).filter((t) => t !== id);
  const { last } = await chrome.storage.session.get("last");
  await chrome.storage.session.set({ tabs, last: last === id ? tabs[tabs.length - 1] : last });
});

// ---------- log ----------
async function log(entry) {
  const { log = [] } = await chrome.storage.local.get("log");
  log.push({ t: Date.now(), ...entry });
  await chrome.storage.local.set({ log: log.slice(-MAX_LOG) });
}

// ---------- connection ----------
function scheduleReconnect() {
  if (manualDisconnect || !authToken || reconnectTimer) return;
  const delay = Math.min(30000, 1000 * (2 ** Math.min(reconnectAttempt, 5)));
  reconnectAttempt += 1;
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null;
    connect(authToken);
  }, delay);
}

function connect(token) {
  if (typeof token === "string" && token.trim()) {
    authToken = token.trim();
    // Session storage survives MV3 service-worker restarts but clears with the
    // browser session. It is not exposed to content scripts.
    manualDisconnect = false;
    chrome.storage.session.set({ agentAuthToken: authToken, manualDisconnect: false });
  }
  if (!authToken) return;
  manualDisconnect = false;
  if (reconnectTimer) clearTimeout(reconnectTimer);
  reconnectTimer = null;
  const generation = ++connectionGeneration;
  const previous = ws;
  ws = null;
  if (previous) previous.close();
  authed = false;
  if (keepAlive) clearInterval(keepAlive);

  const socket = new WebSocket(AGENT_WS);
  ws = socket;
  socket.onopen = () => {
    if (ws === socket) socket.send(JSON.stringify({ type: "auth", token: authToken }));
  };
  socket.onmessage = async (e) => {
    if (ws !== socket) return;
    let cmd;
    try { cmd = JSON.parse(e.data); } catch { return; }
    if (cmd.type === "auth_ok") { authed = true; reconnectAttempt = 0; return; }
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
      authToken = null;
      chrome.storage.session.remove("agentAuthToken");
      return;
    }
    scheduleReconnect();
  };
  socket.onerror = () => {};
  keepAlive = setInterval(() => {
    if (ws === socket && socket.readyState === 1) socket.send(JSON.stringify({ ping: 1 }));
  }, 20000);
}

async function restoreConnection() {
  const saved = await chrome.storage.session.get(["agentAuthToken", "manualDisconnect"]);
  manualDisconnect = saved.manualDisconnect === true;
  if (saved.agentAuthToken && !manualDisconnect) connect(saved.agentAuthToken);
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
    if (t.status === "complete") return;
    await new Promise((r) => setTimeout(r, 300));
  }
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
    const siteAccessGranted = await siteAllowed(t2.url || cmd.url);
    await log({ action: "open", host: new URL(t2.url || cmd.url).host, ok: true, site_access_granted: siteAccessGranted });
    return {
      tabId: t.id,
      url: t2.url,
      title: t2.title || "",
      image,
      site_access_granted: siteAccessGranted,
      note: siteAccessGranted ? "Site permission is active." : "Open the Shopno Agent extension popup on this tab and choose Allow this website before page reading or interaction."
    };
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
    case "get_text": {
      const text = await inPage(tabId, () => document.body.innerText.slice(0, 20000), []);
      const image = await capturePreview(tabId);
      await log({ action: "get_text", host, ok: true });
      return { url: tab.url, title: tab.title || "", text, image };
    }
    case "click": {
      const clicked = await inPage(tabId, (sel) => {
        const el = document.querySelector(sel); if (!el) return false; el.click(); return true;
      }, [String(cmd.selector).slice(0, 500)]);
      const image = await capturePreview(tabId);
      await log({ action: "click", host, selector: String(cmd.selector).slice(0, 100), ok: clicked });
      return { clicked, url: tab.url, title: tab.title || "", image };
    }
    case "type": {
      const r = await inPage(tabId, (sel, txt) => {
        const el = document.querySelector(sel); if (!el) return "not_found";
        if (el.type === "password") return "password_blocked";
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

// ---------- messages from the popup only ----------
// Only the signed-in Shopnoltd portal may hand the current access token to this extension.
chrome.runtime.onMessageExternal.addListener((message, sender, reply) => {
  let origin = "";
  try { origin = new URL(sender.url || "").origin; } catch (_) {}
  if (origin !== "https://shopnoltd.dpdns.org") {
    reply({ status: "forbidden" });
    return false;
  }
  if (message?.type !== "SHOPNOLTD_AGENT_CONNECT" || typeof message.token !== "string") {
    reply({ status: "unsupported" });
    return false;
  }
  const token = message.token.trim();
  if (!/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(token) || token.length > 12000) {
    reply({ status: "invalid_token" });
    return false;
  }
  chrome.storage.session.get("manualDisconnect").then(({ manualDisconnect: disabled }) => {
    if (disabled === true) {
      reply({ status: "disconnected" });
      return;
    }
    connect(token);
    reply({ status: "connecting" });
  });
  return true;
});

chrome.runtime.onMessage.addListener((m, sender, reply) => {
  if (sender.id !== chrome.runtime.id) return;
  if (m.type === "connect") { connect(m.token); reply({ status: "connecting" }); }
  else if (m.type === "disconnect") {
    manualDisconnect = true;
    chrome.storage.session.set({ manualDisconnect: true });
    authToken = null;
    if (reconnectTimer) clearTimeout(reconnectTimer);
    reconnectTimer = null;
    chrome.storage.session.remove("agentAuthToken");
    const socket = ws;
    ws = null;
    authed = false;
    if (keepAlive) clearInterval(keepAlive);
    keepAlive = null;
    if (socket) socket.close();
    reply({ status: "disconnected" });
  }
  else if (m.type === "status") reply({ status: ws && ws.readyState === 1 && authed ? "connected" : (ws ? "connecting" : "disconnected") });
  else if (m.type === "attach") {   // popup: let the agent work in the tab you are looking at
    chrome.tabs.query({ active: true, currentWindow: true }).then(async ([t]) => {
      if (t) await addAgentTab(t.id);
      reply({ attached: t ? t.id : null });
    });
    return true;
  }
  else if (m.type === "log") chrome.storage.local.get("log").then((r) => reply({ log: r.log || [] })), true;
  return true;
});


// Restore the authenticated connection after a Manifest V3 worker restart.
chrome.runtime.onStartup.addListener(restoreConnection);
restoreConnection();
