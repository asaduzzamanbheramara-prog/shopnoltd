(() => {
  'use strict';

  const HOST = 'content.shopnoltd.dpdns.org';
  const ZONE_ID = '12129960';
  const POLICY_URL = 'https://shopnoltd.onrender.com/api/v1/ads/config?domain=' + encodeURIComponent(HOST);
  const CONSENT_KEY = 'shopnoltd-content-ad-consent-v1';
  const path = location.pathname.replace(/\/+$/, '') || '/';

  // This publisher integration is deliberately isolated to editorial articles.
  // This publisher integration is a manual article-only test. Require the explicit query gate.
  const testMode = new URLSearchParams(location.search).get('monetag-test') === '1';
  if (!testMode || location.hostname !== HOST || !/^\/blog\/[^/]+$/.test(path)) return;

  const root = document.querySelector('#content');
  const consentPanel = document.querySelector('#content-ad-consent');
  const status = document.querySelector('#content-ad-consent-status');
  if (!root || !consentPanel || !status) return;

  let loaded = false;
  let policyAllowed = false;

  function readConsent() {
    try { return localStorage.getItem(CONSENT_KEY) === 'accepted'; }
    catch { return false; }
  }

  function saveConsent(value) {
    try { localStorage.setItem(CONSENT_KEY, value ? 'accepted' : 'rejected'); }
    catch { /* Storage failure remains denied for this page view. */ }
  }

  function showConsent() {
    if (readConsent()) {
      consentPanel.hidden = true;
      return;
    }
    consentPanel.hidden = false;
  }

  async function checkPolicy() {
    try {
      const response = await fetch(POLICY_URL, {
        method: 'GET',
        mode: 'cors',
        credentials: 'omit',
        headers: { Accept: 'application/json' },
        cache: 'no-store'
      });
      if (!response.ok) return false;
      const policy = await response.json();
      return policy.hostname === HOST &&
        policy.enabled === true &&
        policy.networks?.monetag === true &&
        policy.placements?.blog === true &&
        Object.entries(policy.placements || {}).every(([key, value]) =>
          key === 'blog' || value === false
        );
    } catch {
      // Missing CORS, network errors, and malformed policy all fail closed.
      return false;
    }
  }

  function loadApprovedArticle() {
    if (loaded || !readConsent() || !policyAllowed || !root.querySelector('.article')) return;
    loaded = true;
    const script = document.createElement('script');
    script.dataset.zone = ZONE_ID;
    script.setAttribute('data-cfasync', 'false');
    script.src = 'https://nap5k.com/tag.min.js';
    script.async = true;
    script.onerror = () => {
      loaded = false;
      console.warn('Monetag editorial ad loader failed');
    };
    document.head.append(script);
  }

  document.querySelector('#content-ad-accept')?.addEventListener('click', () => {
    saveConsent(true);
    consentPanel.hidden = true;
    loadApprovedArticle();
  });

  document.querySelector('#content-ad-reject')?.addEventListener('click', () => {
    saveConsent(false);
    consentPanel.hidden = true;
    status.textContent = 'Optional advertising is off.';
  });

  showConsent();
  checkPolicy().then(allowed => {
    policyAllowed = allowed;
    if (readConsent() && !allowed) {
      status.textContent = 'Advertising is currently unavailable.';
      consentPanel.hidden = true;
      return;
    }
    loadApprovedArticle();
  });

  const observer = new MutationObserver(() => loadApprovedArticle());
  observer.observe(root, { childList: true, subtree: true });
})();
