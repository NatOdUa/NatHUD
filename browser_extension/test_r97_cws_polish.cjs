// CWS v1.0.0 polish tests: muted-preview pickMedia, permission-gated handoff, permission lifecycle, SW badge restore, popup status card & rate link.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const extDir = __dirname;
const workerCode = fs.readFileSync(path.join(extDir, 'worker.js'), 'utf8');
const popupCode = fs.readFileSync(path.join(extDir, 'popup.js'), 'utf8');
const tickCode = fs.readFileSync(path.join(extDir, 'tick.js'), 'utf8');

let checks = 0;
const eq = (a, b, msg) => {
  assert.equal(a, b, msg);
  checks++;
};
const ok = (cond, msg) => {
  assert.ok(cond, msg);
  checks++;
};

// 1. Static checks: zero .then(, zero inline handlers, 12 locales identical keys
for (const name of ['worker.js', 'popup.js', 'tick.js']) {
  const txt = fs.readFileSync(path.join(extDir, name), 'utf8');
  eq(txt.includes('.then('), false, `${name} must not use .then(`);
}
const enKeys = Object.keys(JSON.parse(fs.readFileSync(path.join(extDir, '_locales', 'en', 'messages.json'), 'utf8'))).sort();
const locales = fs.readdirSync(path.join(extDir, '_locales')).sort();
eq(locales.length, 12, 'expected 12 locales');
for (const loc of locales) {
  const obj = JSON.parse(fs.readFileSync(path.join(extDir, '_locales', loc, 'messages.json'), 'utf8'));
  assert.deepEqual(Object.keys(obj).sort(), enKeys, `locale ${loc} key mismatch`);
  checks++;
}

// 2. genericPageOp disambiguates decorative muted preview video vs real player
{
  const preview = {
    isConnected: true, readyState: 4, currentSrc: 'https://example.test/preview.mp4',
    paused: false, ended: false, defaultMuted: true, muted: true, volume: 0,
    loop: true, playbackRate: 1, duration: 15, currentTime: 2, seeking: false,
    seekable: { length: 1, start: () => 0, end: () => 15 }
  };
  const mainPlayer = {
    isConnected: true, readyState: 4, currentSrc: 'https://example.test/main.mp4',
    paused: false, ended: false, defaultMuted: false, muted: false, volume: 0.8,
    loop: false, playbackRate: 1, duration: 240, currentTime: 30, seeking: false,
    seekable: { length: 1, start: () => 0, end: () => 240 },
    play: async () => { mainPlayer.paused = false; },
    pause: () => { mainPlayer.paused = true; }
  };
  let mediaList = [preview, mainPlayer];
  const ctx = {
    chrome: { runtime: { onMessage: { addListener() {} } } },
    location: { protocol: 'https:', hostname: 'example.test', href: 'https://example.test/' },
    document: { title: 'Video Page', querySelectorAll: s => (s === 'audio,video' ? mediaList : []), querySelector: () => null },
    navigator: { mediaSession: { metadata: { title: 'Main Feature' } } },
    Date, URL, Math, Array, Set, Number, String, JSON, WeakMap, globalThis: {}, setTimeout
  };
  vm.createContext(ctx);
  vm.runInContext(workerCode, ctx);
  const st = ctx.genericPageOp(null);
  ok(st && st.title === 'Main Feature', 'picks primary unmuted player over muted preview');
  preview.defaultMuted = false;
  preview.muted = false;
  preview.volume = 0.5;
  eq(ctx.genericPageOp(null), null, 'two audible players stay ambiguous');
}

// 3. pageOp Shorts active video selector fallback
{
  const shortsVideo = {
    volume: 0.9, muted: false, paused: false, loop: false, playbackRate: 1, duration: 40, currentTime: 5,
    play: async () => {}, pause: () => {}
  };
  const doc = {
    title: 'Short',
    querySelector: s => (String(s).includes('ytd-reel-video-renderer[is-active]') ? shortsVideo : null),
    getElementById: () => null,
    querySelectorAll: () => []
  };
  const ctx = {
    chrome: { runtime: { onMessage: { addListener() {} } } },
    location: { hostname: 'www.youtube.com', href: 'https://www.youtube.com/shorts/shortId1', pathname: '/shorts/shortId1' },
    document: doc, navigator: {}, URL, setTimeout
  };
  vm.createContext(ctx);
  vm.runInContext(workerCode, ctx);
  const st = ctx.pageOp(null);
  ok(st && st.site === 'youtube' && st.volume === 90, 'Shorts active video recognized');
}

(async () => {
  // 4. Worker: permission-gated onRemoved handoff, permissions.onAdded/onRemoved, onStartup badge sync, nathud-status
  let pair = { tab: 1, token: 'A'.repeat(43), epoch: 'ep-1', port: 54321, connected: true, expiresAt: Date.now() + 60000 };
  const badges = [];
  const fetches = [];
  const listeners = {};
  const grantedOrigins = new Set();
  let seq = 0;

  const tabsPool = [
    { id: 2, url: 'https://open.spotify.com/', title: 'Spotify Web', audible: true },
    { id: 3, url: 'https://www.youtube.com/watch?v=yt3', title: 'YouTube Track', audible: true },
  ];

  const chrome = {
    action: {
      setBadgeText: o => badges.push(o.text),
      setBadgeBackgroundColor: () => {},
    },
    permissions: {
      contains: async ({ permissions, origins }) => {
        if (permissions?.includes('nativeMessaging')) return true;
        if (origins?.length) return origins.every(o => grantedOrigins.has(o));
        return false;
      },
      onAdded: { addListener: fn => { listeners.permAdded = fn; } },
      onRemoved: { addListener: fn => { listeners.permRemoved = fn; } },
    },
    storage: {
      local: { get: async () => ({ mode: 'auto', autoPaused: false }), set: async () => {} },
      session: {
        get: async () => ({ pair }),
        set: async x => { pair = x.pair; },
        remove: async () => { pair = undefined; },
      },
    },
    runtime: {
      sendNativeMessage: async () => ({ ok: true, token: 'N'.repeat(43), port: 55111 }),
      onMessage: { addListener: fn => { listeners.msg = fn; } },
      onStartup: { addListener: fn => { listeners.startup = fn; } },
      onInstalled: { addListener: fn => { listeners.installed = fn; } },
    },
    tabs: {
      query: async q => (q?.audible ? tabsPool.filter(t => t.audible) : tabsPool),
      sendMessage: async () => ({ paired: true, connected: true }),
      onUpdated: { addListener: fn => { listeners.tabUpdated = fn; } },
      onRemoved: { addListener: fn => { listeners.tabRemoved = fn; } },
    },
    scripting: {
      executeScript: async ({ target, func }) => {
        const t = tabsPool.find(x => x.id === target.tabId);
        return func ? [{ result: new URL(t.url).origin, documentId: 'doc-' + t.id }] : [{}];
      },
    },
  };

  const ctx = {
    chrome, URL, Date, Math, Set, Map, Array, Promise, JSON, Number, String, Error,
    AbortSignal: { timeout: () => undefined },
    crypto: { randomUUID: () => `12345678-1234-4234-8234-${String(++seq).padStart(12, '0')}` },
    performance: { now: () => 100 },
    fetch: async (url, opts) => { fetches.push({ url, opts }); return { ok: true, status: 200, json: async () => ({}) }; },
    setTimeout, clearTimeout,
  };
  vm.createContext(ctx);
  vm.runInContext(workerCode, ctx);

  // Startup restores badge
  await listeners.startup();
  await new Promise(r => setImmediate(r));
  eq(badges[badges.length - 1], 'ON', 'onStartup restores ON badge from session');

  // nathud-status reports port and mode, and rejects tab content-script senders
  const stSummary = await new Promise(res => listeners.msg({ type: 'nathud-status' }, {}, res));
  eq(stSummary.state, 'connected');
  eq(stSummary.port, 54321);
  eq(stSummary.nativePerm, true);
  eq(listeners.msg({ type: 'nathud-status' }, { tab: { id: 99 } }, () => {}), false, 'content script rejected for nathud-status');
  eq(listeners.msg({ type: 'nathud-badge', state: 'off' }, { tab: { id: 99 } }, () => {}), false, 'content script rejected for nathud-badge');
  eq(listeners.msg({ type: 'nathud-auto-resume' }, { tab: { id: 99 } }, () => {}), false, 'content script rejected for nathud-auto-resume');

  // Removing tab 1 skips unpermitted Spotify tab 2 and pairs permitted YouTube tab 3
  await listeners.tabRemoved(1);
  eq(pair.tab, 3, 'handed off to permitted YouTube tab');

  // Granting Spotify optional permission auto-pairs audible Spotify tab 2
  grantedOrigins.add('https://open.spotify.com/*');
  await listeners.permAdded({ origins: ['https://open.spotify.com/*'] });
  eq(pair.tab, 2, 'permissions.onAdded auto-paired Spotify');
  eq(pair.kind, 'html');
  eq(pair.origin, 'https://open.spotify.com');

  // Revoking Spotify permission disconnects active pair
  grantedOrigins.delete('https://open.spotify.com/*');
  await listeners.permRemoved({ origins: ['https://open.spotify.com/*'] });
  eq(pair, undefined, 'permissions.onRemoved cleared Spotify pair');
  eq(badges[badges.length - 1], '', 'badge cleared after permission revocation');

  // 5. Popup UI: rateLink hidden when unpacked, visible on CWS, status card updates
  for (const hasUpdateUrl of [false, true]) {
    const els = {};
    for (const k of ['status', 'statusDot', 'statusPill', 'pairedTabInfo', 'nativeBanner', 'nativeSetupBtn', 'token', 'pair', 'stop', 'modeAuto', 'modePin', 'rateLink']) {
      els[k] = {
        value: '', textContent: '', href: '', title: '', hidden: k === 'rateLink' || k === 'nativeBanner' || k === 'pairedTabInfo',
        disabled: false, classList: { toggle() {} }, setAttribute() {}
      };
    }
    const pCtx = {
      chrome: {
        i18n: { getMessage: k => k, getUILanguage: () => 'en' },
        runtime: {
          id: 'cwsid12345',
          getManifest: () => (hasUpdateUrl ? { version: '1.0.0', update_url: 'https://clients2.google.com/service/update2/crx' } : { version: '1.0.0' }),
          sendMessage: async m => m.type === 'nathud-status'
            ? { state: 'paired', port: 54321, mode: 'auto', autoPaused: false, nativePerm: false, pairedTab: null }
            : { tabs: [] },
        },
        storage: {
          local: { get: async () => ({ mode: 'auto', autoPaused: false }), set: async () => {} },
          session: { get: async () => ({ pair: null }) },
        },
      },
      document: { getElementById: k => els[k] || null, querySelectorAll: () => [], documentElement: {} },
      URL, Date, AbortSignal,
    };
    vm.createContext(pCtx);
    vm.runInContext(popupCode, pCtx);
    await new Promise(r => setImmediate(r));
    eq(els.rateLink.hidden, !hasUpdateUrl, `rateLink visibility when update_url=${hasUpdateUrl}`);
    if (hasUpdateUrl) {
      eq(els.rateLink.href, 'https://chromewebstore.google.com/detail/cwsid12345/reviews');
    }
    eq(els.nativeBanner.hidden, false, 'nativeBanner shown when nativePerm=false');
    eq(els.statusPill.textContent, 'modeAuto · :54321');
    eq(els.pairedTabInfo.textContent, 'hudNotRunning');
  }

  const mf = JSON.parse(fs.readFileSync(path.join(extDir, 'manifest.json'), 'utf8'));
  const popupHtml = fs.readFileSync(path.join(extDir, 'popup.html'), 'utf8');
  ok(popupHtml.includes('<meta name="color-scheme" content="dark light">'), 'popup declares adaptive color-scheme');
  ok(mf.minimum_chrome_version === '116', 'MV3 min Chrome 116');
  ok(workerCode.includes('ariaFallbacks'), 'worker includes ARIA selector fallbacks');
  ok(workerCode.includes('pickVisibleBtn'), 'worker checks visibility for ARIA fallback buttons');
  console.log(`PASS: ${checks} CWS polish & permission lifecycle assertions`);
})().catch(e => {
  console.error(e);
  process.exitCode = 1;
});
