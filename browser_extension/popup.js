const DEFAULT_PORT = 51839;
const OPTIONAL_SITES = [
  { label: 'Spotify', origin: 'https://open.spotify.com/*' },
  { label: 'Deezer', origin: 'https://www.deezer.com/*' },
  { label: 'SoundCloud', origin: 'https://soundcloud.com/*' },
  { label: 'Apple Music', origin: 'https://music.apple.com/*' },
  { label: 'Twitch', origin: 'https://www.twitch.tv/*' },
  { label: 'Tidal', origin: 'https://listen.tidal.com/*' }
];

const status = document.getElementById('status');
const message = (key) => {
  try {
    return chrome.i18n?.getMessage?.(key) || key;
  } catch {
    return key;
  }
};
for (const e of document.querySelectorAll('[data-message]')) {
  e.textContent = message(e.dataset.message);
}
for (const e of document.querySelectorAll('[data-message-aria]')) {
  e.setAttribute('aria-label', message(e.dataset.messageAria));
}
document.documentElement.lang = chrome.i18n?.getUILanguage?.() || 'en';
const tokenInput = document.getElementById('token');
if (tokenInput) {
  tokenInput.placeholder = message('codePlaceholder');
  tokenInput.setAttribute('aria-label', message('codePlaceholder'));
}

const setStatus = (key) => {
  if (status) status.textContent = message(key);
};

function notifyBadge(state) {
  try {
    const p = chrome.runtime?.sendMessage?.({ type: 'nathud-badge', state });
    if (p && typeof p.catch === 'function') p.catch(() => {});
  } catch {}
}

function validPort(port) {
  return Number.isInteger(port) && port >= 1024 && port <= 65535;
}

function bridgeUrl(pair, path) {
  return `http://127.0.0.1:${validPort(pair?.port) ? pair.port : DEFAULT_PORT}${path}`;
}

async function setPrefs(patch) {
  try {
    await chrome.storage?.local?.set?.(patch);
  } catch {}
}

async function getPrefs() {
  try {
    const r = await chrome.storage?.local?.get?.(['mode', 'autoPaused']);
    return { mode: r?.mode === 'pin' ? 'pin' : 'auto', autoPaused: r?.autoPaused === true };
  } catch {
    return { mode: 'auto', autoPaused: false };
  }
}

async function disconnect(pair) {
  if (!pair) return true;
  try {
    const r = await fetch(bridgeUrl(pair, '/disconnect'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + pair.token },
      body: JSON.stringify({ epoch: pair.epoch }),
      signal: AbortSignal.timeout(1200),
      redirect: 'error',
      credentials: 'omit'
    });
    return r.ok;
  } catch {
    return false;
  }
}

const pairButton = document.getElementById('pair');
const stopButton = document.getElementById('stop');
const modeAutoBtn = document.getElementById('modeAuto');
const modePinBtn = document.getElementById('modePin');
const nativeSetupBtn = document.getElementById('nativeSetupBtn');

function renderMode(mode, autoPaused = false) {
  if (!modeAutoBtn || !modePinBtn) return;
  modeAutoBtn.classList?.toggle?.('active', mode !== 'pin' && !autoPaused);
  modePinBtn.classList?.toggle?.('active', mode === 'pin');
}

function updateStatusCard({ state, port, mode, pairedTab, nativePerm, forceShowBanner = false }) {
  const dot = document.getElementById('statusDot');
  if (dot && dot.classList) {
    dot.classList.toggle('is-on', state === 'connected');
    dot.classList.toggle('is-warn', state === 'paired');
  }
  const pill = document.getElementById('statusPill');
  if (pill) {
    const modeLabel = message(mode === 'pin' ? 'modePin' : 'modeAuto');
    pill.textContent = `${modeLabel} · :${validPort(port) ? port : DEFAULT_PORT}`;
  }
  const tabInfo = document.getElementById('pairedTabInfo');
  if (tabInfo) {
    if (pairedTab?.title) {
      tabInfo.textContent = pairedTab.host ? `${pairedTab.title} (${pairedTab.host})` : pairedTab.title;
      tabInfo.hidden = false;
    } else if (state === 'paired') {
      tabInfo.textContent = message('hudNotRunning');
      tabInfo.hidden = false;
    } else {
      tabInfo.textContent = '';
      tabInfo.hidden = true;
    }
  }
  const banner = document.getElementById('nativeBanner');
  if (banner) {
    banner.hidden = !(forceShowBanner || (nativePerm === false && state !== 'connected'));
  }
}

async function refreshStatusCard(forceShowBanner = false, forceStatusText = false) {
  const prefs = await getPrefs();
  renderMode(prefs.mode, prefs.autoPaused);
  let summary = null;
  try {
    summary = await chrome.runtime?.sendMessage?.({ type: 'nathud-status' });
  } catch {}
  if (summary && typeof summary.state === 'string') {
    const resolvedMode = summary.mode || prefs.mode;
    const resolvedPaused = typeof summary.autoPaused === 'boolean' ? summary.autoPaused : prefs.autoPaused;
    renderMode(resolvedMode, resolvedPaused);
    if (!status.textContent || forceStatusText) {
      setStatus(summary.state === 'connected' ? 'connected' : (summary.state === 'paired' ? 'paired' : 'statusDisconnected'));
    }
    updateStatusCard({
      state: summary.state,
      port: summary.port,
      mode: resolvedMode,
      pairedTab: summary.pairedTab || null,
      nativePerm: summary.nativePerm,
      forceShowBanner
    });
    return;
  }
  let pair = null;
  try {
    pair = (await chrome.storage?.session?.get?.('pair'))?.pair || null;
  } catch {}
  const st = pair ? (pair.connected === true ? 'connected' : 'paired') : 'off';
  if ((pair && !status.textContent) || forceStatusText) {
    setStatus(st === 'off' ? 'statusDisconnected' : st);
    notifyBadge(st);
  }
  updateStatusCard({
    state: st,
    port: pair?.port || DEFAULT_PORT,
    mode: prefs.mode,
    pairedTab: null,
    nativePerm: undefined,
    forceShowBanner
  });
}

if (modeAutoBtn) {
  modeAutoBtn.onclick = async () => {
    await setPrefs({ mode: 'auto', autoPaused: false });
    renderMode('auto', false);
    try {
      await chrome.runtime?.sendMessage?.({ type: 'nathud-auto-resume' });
    } catch {}
    void refreshStatusCard(false, true);
    void renderMediaTabs();
  };
}
if (modePinBtn) {
  modePinBtn.onclick = async () => {
    await setPrefs({ mode: 'pin' });
    renderMode('pin', false);
    void refreshStatusCard();
  };
}

let operationInProgress = false;
async function exclusive(action) {
  if (operationInProgress) return;
  operationInProgress = true;
  if (pairButton) pairButton.disabled = true;
  if (stopButton) stopButton.disabled = true;
  if (nativeSetupBtn) nativeSetupBtn.disabled = true;
  try {
    await action();
  } finally {
    operationInProgress = false;
    if (pairButton) pairButton.disabled = false;
    if (stopButton) stopButton.disabled = false;
    if (nativeSetupBtn) nativeSetupBtn.disabled = false;
  }
}

async function pairTab(explicitTab = null) {
  let epoch = null;
  let token = null;
  let port = DEFAULT_PORT;
  let nativePair = false;
  let stored = false;
  try {
    const rawInput = (document.getElementById('token')?.value || '').trim();
    const wantsNative = !rawInput;
    if (!wantsNative) {
      const manualMatch = /^([A-Za-z0-9_-]{43})(?::(\d{4,5}))?$/.exec(rawInput);
      if (!manualMatch || (manualMatch[2] && !validPort(Number(manualMatch[2])))) {
        setStatus('invalidCode');
        return;
      }
      token = manualMatch[1];
      if (manualMatch[2]) port = Number(manualMatch[2]);
    }
    // Synchronously initiate a single combined permission request during user gesture before any await.
    const permReq = {};
    if (wantsNative) {
      permReq.permissions = ['nativeMessaging'];
    }
    if (explicitTab?.url && /^https:\/\//.test(explicitTab.url)) {
      try {
        const explicitOrigin = new URL(explicitTab.url);
        if (!['www.youtube.com', 'music.youtube.com'].includes(explicitOrigin.hostname)) {
          permReq.origins = [explicitOrigin.origin + '/*'];
        }
      } catch {}
    }
    const permPromise = (permReq.permissions || permReq.origins) && chrome.permissions?.request
      ? chrome.permissions.request(permReq).catch(() => false)
      : Promise.resolve(true);

    await setPrefs({ autoPaused: false });
    let tab = explicitTab;
    if (!tab) {
      const q = await chrome.tabs.query({ active: true, currentWindow: true });
      tab = q?.[0];
    }
    if (!await permPromise) {
      if (wantsNative) {
        setStatus('nativePermission');
        void refreshStatusCard(true);
      } else {
        setStatus('pairFailed');
      }
      return;
    }
    if (!tab?.id || !/^https:\/\//.test(tab.url || '')) {
      setStatus('invalidCode');
      return;
    }
    const url = new URL(tab.url);
    if (url.username || url.password || url.protocol !== 'https:') {
      throw new Error('invalid origin');
    }

    // Prove the top-level document before redeeming a grant that would retire
    // the previous session. Injecting tick.js is idempotent, including tabs
    // opened before installation/update of the extension.
    const [proof] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: () => location.origin });
    if (proof?.result !== url.origin || !proof.documentId) throw new Error('document changed');
    await chrome.scripting.executeScript({ target: { tabId: tab.id, documentIds: [proof.documentId] }, files: ['tick.js'] });
    if (!explicitTab) {
      const [current] = await chrome.tabs.query({ active: true, currentWindow: true });
      if (current?.id !== tab.id || current?.url !== tab.url) throw new Error('tab changed');
    }
    epoch = crypto.randomUUID();
    if (wantsNative) {
      const request = { op: 'pair', version: 2, epoch };
      const send = () => chrome.runtime.sendNativeMessage('ua.od.nat.nathud', request).catch(() => null);
      let native = await send();
      // The host may read a grant just as it expires or is redeemed. Retry
      // only an explicit not-ready response, never a lost/ambiguous reply.
      if (native?.error === 'bridge_not_ready') {
        await new Promise((resolve) => setTimeout(resolve, 250));
        native = await send();
      }
      token = native?.ok ? native.token : '';
      if (validPort(native?.port)) port = native.port;
      nativePair = /^[A-Za-z0-9_-]{43}$/.test(token);
      if (!nativePair) {
        setStatus('nativeNotReady');
        void refreshStatusCard(true);
        return;
      }
    }
    if (!explicitTab) {
      const [after] = await chrome.tabs.query({ active: true, currentWindow: true });
      if (after?.id !== tab.id || after?.url !== tab.url) throw new Error('tab changed');
    }
    const expiresAt = Date.now() + 24 * 60 * 60 * 1000;
    const paired = { tab: tab.id, token, epoch, expiresAt };
    if (port !== DEFAULT_PORT) paired.port = port;
    if (!['www.youtube.com', 'music.youtube.com'].includes(url.hostname)) {
      Object.assign(paired, { kind: 'html', origin: url.origin, document: proof.documentId });
    }
    await chrome.storage.session.set({ pair: paired });
    stored = true;
    const started = await chrome.tabs.sendMessage(tab.id, { type: 'nathud-start' }, { documentId: proof.documentId });
    if (started?.paired !== true) throw new Error('pairing not acknowledged');
    if (started?.connected === true) {
      paired.connected = true;
      await chrome.storage.session.set({ pair: paired });
    }
    const tokEl = document.getElementById('token');
    if (tokEl) tokEl.value = '';
    const st = started?.connected === true ? 'connected' : 'paired';
    setStatus(st);
    notifyBadge(st);
    await refreshStatusCard(false);
    void renderMediaTabs();
  } catch {
    if (epoch) {
      try {
        const { pair } = await chrome.storage.session.get('pair');
        if (pair?.epoch === epoch) await chrome.storage.session.remove('pair');
      } catch {}
    }
    if (nativePair || stored) await disconnect({ token, epoch, port });
    setStatus('pairFailed');
    notifyBadge('off');
    void refreshStatusCard();
  }
}

async function renderMediaTabs() {
  const box = document.getElementById('mediaTabs');
  if (!box || typeof document.createElement !== 'function') return;
  box.textContent = '';
  try {
    const resp = await chrome.runtime?.sendMessage?.({ type: 'nathud-list-media-tabs' });
    const tabs = Array.isArray(resp?.tabs) ? resp.tabs : [];
    if (!tabs.length) {
      const empty = document.createElement('p');
      empty.className = 'hint';
      empty.textContent = message('noMediaTabs');
      box.appendChild(empty);
      return;
    }
    for (const t of tabs) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'tab-item' + (t.paired ? ' active' : '');
      const title = document.createElement('span');
      title.className = 'tab-title';
      title.textContent = (t.audible ? '🔊 ' : '') + t.title;
      const host = document.createElement('span');
      host.className = 'tab-host';
      host.textContent = t.host;
      btn.appendChild(title);
      btn.appendChild(host);
      btn.onclick = () => exclusive(() => pairTab({ id: t.id, url: t.url }));
      box.appendChild(btn);
    }
  } catch {}
}

async function renderSitePermissions() {
  const box = document.getElementById('sitePerms');
  if (!box || typeof document.createElement !== 'function' || !chrome.permissions?.contains) return;
  box.textContent = '';
  const states = await Promise.all(
    OPTIONAL_SITES.map(async (item) => {
      try {
        return await chrome.permissions.contains({ origins: [item.origin] }) === true;
      } catch {
        return false;
      }
    })
  );
  OPTIONAL_SITES.forEach((item, idx) => {
    const lbl = document.createElement('label');
    lbl.className = 'site-toggle';
    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.checked = Boolean(states[idx]);
    cb.onchange = async () => {
      try {
        if (cb.checked) {
          const ok = await chrome.permissions.request({ origins: [item.origin] });
          if (!ok) cb.checked = false;
        } else {
          await chrome.permissions.remove?.({ origins: [item.origin] });
        }
      } catch {
        cb.checked = false;
      }
      void renderMediaTabs();
    };
    const span = document.createElement('span');
    span.textContent = item.label;
    lbl.appendChild(cb);
    lbl.appendChild(span);
    box.appendChild(lbl);
  });
}

function initCwsRateLink() {
  try {
    const mf = chrome.runtime?.getManifest?.();
    const verEl = document.getElementById('versionLabel');
    if (verEl && mf?.version) verEl.textContent = mf.version;
  } catch {}
  const rateLink = document.getElementById('rateLink');
  if (!rateLink) return;
  try {
    const mf = chrome.runtime?.getManifest?.();
    if (mf && mf.update_url && chrome.runtime?.id) {
      rateLink.href = `https://chromewebstore.google.com/detail/${chrome.runtime.id}/reviews`;
      rateLink.textContent = message('rateLabel');
      rateLink.title = message('rateTitle');
      rateLink.hidden = false;
    }
  } catch {}
}

if (pairButton) pairButton.onclick = () => exclusive(() => pairTab(null));
if (nativeSetupBtn) nativeSetupBtn.onclick = () => exclusive(() => pairTab(null));
if (stopButton) {
  stopButton.onclick = () => exclusive(async () => {
    await setPrefs({ autoPaused: true });
    const { pair } = await chrome.storage.session.get('pair');
    await chrome.storage.session.remove('pair');
    setStatus(await disconnect(pair) ? 'disconnected' : 'disconnectLocal');
    notifyBadge('off');
    await refreshStatusCard(false);
    void renderMediaTabs();
  });
}

(async () => {
  initCwsRateLink();
  await refreshStatusCard(false);
  void renderMediaTabs();
  void renderSitePermissions();
})();
