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
    chrome.storage.session.set({ agentAuthToken: authToken });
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
  const saved = await chrome.storage.session.get("agentAuthToken");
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
      const clicked = await inPage(tabId, (sel) => {
        const el = document.querySelector(sel); if (!el) return false; el.click(); return true;
      }, [String(cmd.selector).slice(0, 500)]);
      const image = await capturePreview(tabId);
      await log({ action: "click", host, selector: String(cmd.selector).slice(0, 100), ok: clicked });
      return { clicked, url: tab.url, title: tab.title || "", image };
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

// ---------- authenticated website-to-extension handoff ----------
// Only the Shopnoltd main website may request a connection, and only after
// the signed-in user explicitly presses the Connect browser button. The access
// token is kept in extension session storage and is never written to logs.
chrome.runtime.onMessageExternal.addListener((message, sender, reply) => {
  let origin = "";
  try { origin = new URL(sender.url || "").origin; } catch (_) {}
  if (origin !== "https://shopnoltd.dpdns.org") {
    reply({ status: "rejected", reason: "untrusted website origin" });
    return false;
  }
  if (message?.type !== "SHOPNOLTD_AGENT_CONNECT") return false;
  const token = typeof message.token === "string" ? message.token : "";
  const parts = token.split(".");
  if (token.length > 8192 || parts.length !== 3 || parts.some(part => !part)) {
    reply({ status: "rejected", reason: "invalid session token" });
    return false;
  }
  try {
    const payload = JSON.parse(atob(parts[1].replace(/-/g, "+").replace(/_/g, "/")));
    if (!Number.isFinite(payload.exp) || payload.exp * 1000 <= Date.now()) {
      reply({ status: "rejected", reason: "session token expired" });
      return false;
    }
  } catch (_) {
    reply({ status: "rejected", reason: "invalid session token" });
    return false;
  }
  connect(token);
  reply({ status: "connecting" });
  return false;
});

// ---------- messages from the popup only ----------
chrome.runtime.onMessage.addListener((m, sender, reply) => {
  if (sender.id !== chrome.runtime.id) return;
  if (m.type === "connect") { connect(m.token); reply({ status: "connecting" }); }
  else if (m.type === "disconnect") {
    manualDisconnect = true;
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
