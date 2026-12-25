// Universal extension v1.0.0: icons, optional_host_permissions, 12 locales, site tags, Twitch live, badge & tab picker.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const extDir = __dirname;
const manifest = JSON.parse(fs.readFileSync(path.join(extDir, 'manifest.json'), 'utf8'));
assert.equal(manifest.version, '1.0.0');
assert.ok(manifest.icons && manifest.icons['16'] && manifest.icons['32'] && manifest.icons['48'] && manifest.icons['128']);
for (const p of Object.values(manifest.icons)) {
  const bytes = fs.readFileSync(path.join(extDir, p));
  assert.equal(bytes.slice(0, 8).toString('hex'), '89504e470d0a1a0a');
}
for (const host of [
  'https://open.spotify.com/*',
  'https://www.deezer.com/*',
  'https://soundcloud.com/*',
  'https://music.apple.com/*',
  'https://www.twitch.tv/*',
  'https://listen.tidal.com/*',
]) {
  assert.ok(manifest.optional_host_permissions.includes(host), 'missing optional host ' + host);
}

const en = JSON.parse(fs.readFileSync(path.join(extDir, '_locales', 'en', 'messages.json'), 'utf8'));
for (const loc of fs.readdirSync(path.join(extDir, '_locales'))) {
  const data = JSON.parse(fs.readFileSync(path.join(extDir, '_locales', loc, 'messages.json'), 'utf8'));
  for (const k of Object.keys(en)) {
    assert.ok(data[k] && typeof data[k].message === 'string' && data[k].message.length > 0, `${loc} missing ${k}`);
  }
}

const workerCode = fs.readFileSync(path.join(extDir, 'worker.js'), 'utf8');

function testGenericSite(host, { duration = 200, liveBadge = false } = {}) {
  const v = {
    isConnected: true, readyState: 2, currentSrc: `https://${host}/media.mp4`,
    paused: false, ended: false, muted: false, loop: false, playbackRate: 1,
    volume: 0.75, currentTime: 12, duration, seeking: false,
    seekable: { length: 1, start: () => 0, end: () => duration },
    play: async () => { v.paused = false; }, pause: () => { v.paused = true; },
  };
  const chrome = {
    runtime: { onMessage: { addListener() {} } },
    tabs: {},
    storage: {},
  };
  const ctx = {
    chrome,
    location: { protocol: 'https:', hostname: host, href: `https://${host}/` },
    navigator: { mediaSession: { metadata: { title: 'Test Media', artist: 'Artist', album: '', artwork: [] } } },
    document: {
      title: 'Test Media', images: [],
      querySelectorAll: s => (s === 'audio,video' ? [v] : []),
      querySelector: s => (liveBadge && String(s).includes('player-badge-live') ? {} : null),
    },
    URL, Date, Math, Array, Set, Number, String, JSON, WeakMap,
    globalThis: {},
  };
  vm.createContext(ctx);
  vm.runInContext(workerCode, ctx);
  return ctx.genericPageOp(null);
}

for (const [host, site] of [
  ['open.spotify.com', 'spotify'],
  ['www.deezer.com', 'deezer'],
  ['soundcloud.com', 'soundcloud'],
  ['music.apple.com', 'apple'],
  ['listen.tidal.com', 'tidal'],
  ['example.org', 'generic'],
]) {
  const st = testGenericSite(host);
  assert.equal(st.site, site, host);
  assert.ok(st.actions.includes('seek'), host);
}

const twitchLive = testGenericSite('www.twitch.tv', { duration: Infinity, liveBadge: true });
assert.equal(twitchLive.site, 'twitch');
assert.equal(twitchLive.actions.includes('seek'), false);
assert.equal(twitchLive.actions.includes('set_volume'), true);

(async () => {
  let pair;
  const badges = [];
  let listeners = {};
  const nativeMsg = [];
  const chrome = {
    action: {
      setBadgeText: o => badges.push(o.text),
      setBadgeBackgroundColor: () => {},
    },
    permissions: {
      contains: async ({ permissions, origins }) => {
        if (permissions?.includes('nativeMessaging')) return true;
        if (origins?.includes('https://open.spotify.com/*')) return true;
        return false;
      },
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
      sendNativeMessage: async (_h, req) => { nativeMsg.push(req); return { ok: true, token: 'T'.repeat(43), port: 51839 }; },
      onMessage: { addListener: fn => { listeners.msg = fn; } },
    },
    tabs: {
      onUpdated: { addListener: fn => { listeners.updated = fn; } },
      onRemoved: { addListener: fn => { listeners.removed = fn; } },
      sendMessage: async () => ({}),
      query: async () => [
        { id: 10, title: 'Spotify Web', url: 'https://open.spotify.com/', audible: true },
        { id: 11, title: 'Settings', url: 'chrome://settings/', audible: false },
      ],
    },
    scripting: {
      executeScript: async ({ func }) => (func ? [{ result: 'https://open.spotify.com', documentId: 'doc-spot' }] : [{}]),
    },
  };
  let seq = 0;
  const ctx = {
    chrome, URL, Date, Math, Set, Map, Array, Promise, JSON, Number, String, Error,
    AbortSignal: { timeout: () => undefined },
    crypto: { randomUUID: () => `00000000-0000-4000-8000-${String(++seq).padStart(12, '0')}` },
    performance: { now: () => 100 },
    fetch: async () => ({ ok: true, status: 200, json: async () => ({}) }),
    setTimeout, clearTimeout,
  };
  vm.createContext(ctx);
  vm.runInContext(workerCode, ctx);

  await listeners.updated(10, { audible: true }, { id: 10, url: 'https://open.spotify.com/' });
  assert.equal(pair.tab, 10);
  assert.equal(pair.kind, 'html');
  assert.equal(pair.origin, 'https://open.spotify.com');
  assert.equal(pair.document, 'doc-spot');
  assert.ok(badges.includes('...'));

  const tabsReply = await new Promise(res => listeners.msg({ type: 'nathud-list-media-tabs' }, {}, res));
  assert.equal(tabsReply.tabs.length, 1);
  assert.equal(tabsReply.tabs[0].host, 'open.spotify.com');
  assert.equal(tabsReply.tabs[0].paired, true);

  console.log('PASS: universal extension v1.0.0 assertions');
})().catch(e => { console.error(e); process.exitCode = 1; });
