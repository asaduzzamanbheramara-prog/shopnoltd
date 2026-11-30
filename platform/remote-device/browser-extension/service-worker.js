const ALLOWED_ORIGINS = new Set([
  'https://shopnoltd.dpdns.org',
  'https://devices.shopnoltd.dpdns.org',
]);
const BROKER_HOST = 'devices.shopnoltd.dpdns.org';
const COMMANDS = new Set([
  'status', 'tabs.list', 'screen.capture', 'tab.activate',
  'tab.click', 'tab.type', 'tab.navigate',
]);
let brokerSocket = null;
let brokerSessionId = null;

async function isEnabled() {
  const value = await chrome.storage.local.get('enabled');
  return value.enabled === true;
}

async function requireTabPermission(tab) {
  if (!tab?.url) throw new Error('The active tab has no web URL.');
  const url = new URL(tab.url);
  if (!['http:', 'https:'].includes(url.protocol)) throw new Error('Only HTTP and HTTPS tabs are supported.');
  const allowed = await chrome.permissions.contains({ origins: [url.origin + '/*'] });
  if (!allowed) throw new Error('This website has not been allowed in the extension popup. Open the target site and grant access there first.');
  return tab;
}

function safeUrl(value) {
  try {
    const u = new URL(value);
    return ['http:', 'https:'].includes(u.protocol) ? u.href : null;
  } catch {
    return null;
  }
}

async function activeTab() {
  const tabs = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  return tabs[0] || null;
}

async function executeOnActiveTab(func, args = []) {
  const tab = await requireTabPermission(await activeTab());
  if (!tab?.id) throw new Error('No active tab is available.');
  const results = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func, args });
  return results?.[0]?.result ?? null;
}

async function executeCommand(message) {
  if (!await isEnabled()) throw new Error('Browser control is disabled. Enable it from the extension popup first.');
  if (!message || typeof message.type !== 'string' || !COMMANDS.has(message.type)) throw new Error('Unsupported browser command.');
  if (message.type === 'status') return { enabled: true, browser: navigator.userAgent, brokerSessionId };
  if (message.type === 'tabs.list') {
    const tabs = await chrome.tabs.query({});
    const visible = [];
    for (const tab of tabs) {
      try {
        const url = new URL(tab.url || '');
        if (['http:', 'https:'].includes(url.protocol) && await chrome.permissions.contains({ origins: [url.origin + '/*'] })) {
          visible.push({ id: tab.id, title: tab.title || 'Untitled', url: tab.url || '', active: !!tab.active });
        }
      } catch {}
    }
    return { tabs: visible };
  }
  if (message.type === 'tab.activate') {
    const id = Number(message.tabId);
    if (!Number.isInteger(id)) throw new Error('A valid tab ID is required.');
    const tab = await chrome.tabs.get(id);
    await requireTabPermission(tab);
    await chrome.tabs.update(id, { active: true });
    return { activated: true, tabId: id };
  }
  if (message.type === 'screen.capture') {
    const tab = await requireTabPermission(await activeTab());
    if (!tab?.id) throw new Error('No active tab.');
    return { tab: { id: tab.id, title: tab.title || '', url: tab.url || '' }, dataUrl: await chrome.tabs.captureVisibleTab(tab.windowId, { format: 'jpeg', quality: 65 }) };
  }
  if (message.type === 'tab.click') {
    const selector = String(message.selector || '').slice(0, 500);
    if (!selector) throw new Error('A CSS selector is required.');
    return await executeOnActiveTab((s) => {
      const el = document.querySelector(s);
      if (!el) throw new Error('Element not found.');
      el.click();
      return { clicked: true, tag: el.tagName };
    }, [selector]);
  }
  if (message.type === 'tab.type') {
    const selector = String(message.selector || '').slice(0, 500);
    const value = String(message.value ?? '').slice(0, 4000);
    if (!selector) throw new Error('A CSS selector is required.');
    return await executeOnActiveTab((s, v) => {
      const el = document.querySelector(s);
      if (!el) throw new Error('Element not found.');
      if (!('value' in el) && !el.isContentEditable) throw new Error('Target is not editable.');
      el.focus();
      if (el.isContentEditable) el.textContent = v;
      else {
        const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')?.set;
        if (setter) setter.call(el, v);
        else el.value = v;
      }
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
      return { typed: true };
    }, [selector, value]);
  }
  if (message.type === 'tab.navigate') {
    const url = safeUrl(message.url);
    if (!url) throw new Error('Only HTTP and HTTPS navigation is allowed.');
    const tab = await requireTabPermission(await activeTab());
    const target = new URL(url);
    const targetAllowed = await chrome.permissions.contains({ origins: [target.origin + '/*'] });
    if (!targetAllowed) throw new Error('Grant access to the destination website from its tab before navigating there.');
    if (!tab?.id) throw new Error('No active tab.');
    await chrome.tabs.update(tab.id, { url });
    return { navigated: true };
  }
  throw new Error('Unsupported browser command.');
}

async function connectBroker(message) {
  if (!await isEnabled()) throw new Error('Enable browser control from the extension popup before connecting.');
  const url = new URL(String(message.gatewayUrl || ''));
  if (url.protocol !== 'wss:' || url.hostname !== BROKER_HOST) throw new Error('Only the Shopnoltd secure browser gateway is allowed.');
  if (!message.sessionId || !message.agentToken) throw new Error('A browser session and one-time device token are required.');
  if (brokerSocket && brokerSocket.readyState < WebSocket.CLOSING) brokerSocket.close(1000, 'replaced');
  const socket = new WebSocket(url.href, ['shopnoltd-device', String(message.agentToken)]);
  brokerSocket = socket;
  brokerSessionId = String(message.sessionId);
  await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(new Error('Browser gateway connection timed out.')), 10000);
    socket.addEventListener('open', () => { clearTimeout(timeout); resolve(); }, { once: true });
    socket.addEventListener('error', () => { clearTimeout(timeout); reject(new Error('Could not connect to the Shopnoltd browser gateway.')); }, { once: true });
  });
  socket.addEventListener('message', async (event) => {
    let message;
    try { message = JSON.parse(event.data); } catch { return; }
    if (message.type === 'session.closed') {
      socket.close(1000, 'session revoked');
      brokerSessionId = null;
      return;
    }
    if (!COMMANDS.has(message.type)) {
      socket.send(JSON.stringify({ type: 'error', request_id: message.request_id || null, error: 'Unsupported browser command.' }));
      return;
    }
    try {
      const result = await executeCommand(message);
      socket.send(JSON.stringify({ type: 'command.result', request_id: message.request_id || null, command_type: message.type, result }));
    } catch (error) {
      socket.send(JSON.stringify({ type: 'error', request_id: message.request_id || null, error: String(error.message || error) }));
    }
  });
  socket.addEventListener('close', () => { if (brokerSocket === socket) { brokerSocket = null; brokerSessionId = null; } });
  return { connected: true, sessionId: brokerSessionId };
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message?.type === 'browser.disable') {
    if (brokerSocket) brokerSocket.close(1000, 'local user disabled browser control');
    brokerSocket = null;
    brokerSessionId = null;
    sendResponse({ disconnected: true });
    return false;
  }
  if (message?.type === 'browser.status') {
    sendResponse({ connected: !!brokerSocket && brokerSocket.readyState === WebSocket.OPEN, sessionId: brokerSessionId });
    return false;
  }
  return false;
});

chrome.runtime.onMessageExternal.addListener((message, sender, sendResponse) => {
  (async () => {
    try {
      const origin = sender.url ? new URL(sender.url).origin : '';
      if (!ALLOWED_ORIGINS.has(origin)) throw new Error('Untrusted Shopnoltd origin.');
      if (!message || typeof message.type !== 'string') throw new Error('Invalid request.');
      if (message.type === 'broker.connect') return await connectBroker(message);
      if (message.type === 'broker.disconnect') {
        if (brokerSocket) brokerSocket.close(1000, 'user disconnected');
        brokerSocket = null;
        brokerSessionId = null;
        return { disconnected: true };
      }
      return await executeCommand(message);
    } catch (error) {
      return { error: String(error.message || error) };
    }
  })().then(sendResponse);
  return true;
});
