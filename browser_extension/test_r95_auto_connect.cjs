// Extension 0.5.0: dynamic port routing, auto-reconnect, auto-follow & autoPaused guards.
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');

const workerCode = fs.readFileSync(__dirname + '/worker.js', 'utf8');
const popupCode = fs.readFileSync(__dirname + '/popup.js', 'utf8');

function makeWorkerHarness({
  initialPair = undefined,
  initialPrefs = { mode: 'auto', autoPaused: false },
  nativePerm = true,
  nativeReplies = [{ ok: true, token: 'N'.repeat(43), port: 54321 }],
  exchangeFn = null,
  queryFn = null,
} = {}) {
  let pair = initialPair;
  let localPrefs = { ...initialPrefs };
  let tabUpdatedListeners = [];
  let tabRemovedListeners = [];
  let msgListener = null;
  let epochCounter = 0;
  const fetches = [];
  const nativeCalls = [];
  const tabMessages = [];
  const scripts = [];
  const state = {
    track: 'vid1', title: 'Track 1', protocol: 2, watchUrl: true,
    seeking: false, actions: ['play', 'pause', 'next'], liked: false, volume: 70, muted: false
  };

  const chrome = {
    storage: {
      session: {
        get: async () => ({ pair }),
        set: async x => { pair = x.pair; },
        remove: async () => { pair = undefined; },
      },
      local: {
        get: async keys => {
          const out = {};
          for (const k of (Array.isArray(keys) ? keys : [keys])) out[k] = localPrefs[k];
          return out;
        },
        set: async patch => { Object.assign(localPrefs, patch); },
      },
    },
    permissions: {
      contains: async () => nativePerm,
    },
    runtime: {
      sendNativeMessage: async (host, msg) => {
        nativeCalls.push([host, msg]);
        return nativeReplies.length > 1 ? nativeReplies.shift() : nativeReplies[0];
      },
      onMessage: { addListener: fn => { msgListener = fn; } },
    },
    scripting: {
      executeScript: async opts => {
        scripts.push(opts);
        if (opts.func && !opts.args) return [{ result: 'https://www.youtube.com', documentId: 'doc-new' }];
        if (opts.args && opts.args[0]) return [{ result: 'acknowledged' }];
        return [{ result: { ...state } }];
      },
    },
    tabs: {
      sendMessage: async (...args) => { tabMessages.push(args); return { paired: true, connected: true }; },
      query: async q => {
        if (typeof queryFn === 'function') return queryFn(q);
        return [];
      },
      onUpdated: { addListener: fn => tabUpdatedListeners.push(fn) },
      onRemoved: { addListener: fn => tabRemovedListeners.push(fn) },
    },
  };

  const ctx = {
    chrome,
    URL,
    Date,
    AbortSignal,
    setTimeout,
    performance,
    crypto: { randomUUID: () => `12345678-1234-4234-8234-00000000000${++epochCounter}` },
    fetch: async (url, opts) => {
      fetches.push({ url, opts, body: opts?.body ? JSON.parse(opts.body) : null });
      if (exchangeFn) return exchangeFn(url, opts);
      return { ok: true, status: 200, json: async () => ({}) };
    },
  };
  vm.createContext(ctx);
  vm.runInContext(workerCode, ctx);
  return {
    ctx,
    getPair: () => pair,
    setPair: p => { pair = p; },
    getPrefs: () => localPrefs,
    setPrefs: patch => Object.assign(localPrefs, patch),
    fetches,
    nativeCalls,
    tabMessages,
    scripts,
    emitTabUpdated: (tabId, changeInfo, tab) => Promise.all(tabUpdatedListeners.map(fn => fn(tabId, changeInfo, tab))),
    emitTabRemoved: tabId => Promise.all(tabRemovedListeners.map(fn => fn(tabId))),
  };
}

(async () => {
  let n = 0;
  const eq = (a, b) => { assert.equal(a, b); n++; };

  // 1. Dynamic port routing in /exchange, /claim, and /disconnect
  {
    let claimCount = 0;
    const h = makeWorkerHarness({
      initialPair: { tab: 7, token: 'T'.repeat(43), epoch: 'ep-dyn', port: 59123, expiresAt: Date.now() + 60000 },
      exchangeFn: async (url, opts) => {
        const body = JSON.parse(opts.body);
        if (url.endsWith('/claim')) { claimCount++; return { ok: true, status: 200, json: async () => ({ granted: true }) }; }
        if (body.ack) return { ok: true, status: 200, json: async () => ({}) };
        return {
          ok: true, status: 200,
          json: async () => ({
            command: { id: 'cmd1', session: 'ep-dyn:doc7', track: 'vid1', action: 'play', args: {}, ttl_ms: 1500, claim: true }
          })
        };
      }
    });
    const res = await h.ctx.tick({ tab: { id: 7 }, frameId: 0, documentId: 'doc7', url: 'https://www.youtube.com/watch?v=vid1' });
    eq(res.paired, true);
    eq(res.connected, true);
    eq(claimCount, 1);
    eq(h.fetches[0].url, 'http://127.0.0.1:59123/exchange');
    eq(h.fetches[1].url, 'http://127.0.0.1:59123/claim');
    eq(h.fetches[2].url, 'http://127.0.0.1:59123/exchange');
    await h.emitTabRemoved(7);
    eq(h.fetches[3].url, 'http://127.0.0.1:59123/disconnect');
    eq(h.getPair(), undefined);
  }

  // 2. Auto-reconnect after 403 disconnect (HUD restarted on a new port)
  {
    const h = makeWorkerHarness({
      initialPair: { tab: 10, token: 'O'.repeat(43), epoch: 'ep-old', port: 51839, expiresAt: Date.now() + 60000 },
      nativeReplies: [{ ok: true, token: 'R'.repeat(43), port: 55444 }],
      exchangeFn: async (url) => {
        if (url.includes(':51839/exchange')) return { ok: false, status: 403, json: async () => ({}) };
        return { ok: true, status: 200, json: async () => ({}) };
      }
    });
    const res = await h.ctx.tick({ tab: { id: 10 }, frameId: 0, documentId: 'doc10', url: 'https://www.youtube.com/watch?v=vid1' });
    eq(res.paired, true);
    eq(h.nativeCalls.length, 1);
    eq(h.getPair().token, 'R'.repeat(43));
    eq(h.getPair().port, 55444);
    eq(h.getPair().tab, 10);
  }

  // 3. Auto-follow switches when a different YouTube/YTM tab becomes audible in 'auto' mode
  {
    const h = makeWorkerHarness({
      initialPair: { tab: 1, token: 'F'.repeat(43), epoch: 'ep-1', port: 51839, expiresAt: Date.now() + 60000 },
      nativeReplies: [{ ok: true, token: 'S'.repeat(43), port: 51840 }],
    });
    await h.emitTabUpdated(2, { audible: true }, { id: 2, url: 'https://music.youtube.com/watch?v=abc' });
    eq(h.fetches.some(f => f.url === 'http://127.0.0.1:51839/disconnect'), true);
    eq(h.getPair().tab, 2);
    eq(h.getPair().token, 'S'.repeat(43));
    eq(h.getPair().port, 51840);
  }

  // 4. 'pin' mode does NOT switch tabs on audible event
  {
    const h = makeWorkerHarness({
      initialPair: { tab: 1, token: 'P'.repeat(43), epoch: 'ep-pin', port: 51839, expiresAt: Date.now() + 60000 },
      initialPrefs: { mode: 'pin', autoPaused: false },
    });
    await h.emitTabUpdated(2, { audible: true }, { id: 2, url: 'https://www.youtube.com/watch?v=xyz' });
    eq(h.getPair().tab, 1);
    eq(h.nativeCalls.length, 0);
  }

  // 5. Explicit disconnect sets autoPaused=true and blocks auto-follow/reconnect until Pair
  {
    const el = Object.fromEntries(['status', 'token', 'pair', 'stop', 'modeAuto', 'modePin'].map(k => [
      k, { value: '', textContent: '', disabled: false, classList: { toggle() {} }, setAttribute() {} }
    ]));
    let pair = { tab: 3, token: 'Q'.repeat(43), epoch: 'ep-q', port: 52001, expiresAt: Date.now() + 60000 };
    let localPrefs = { mode: 'auto', autoPaused: false };
    const fetchUrls = [];
    const ctx = {
      chrome: {
        i18n: { getMessage: k => k, getUILanguage: () => 'en' },
        permissions: { request: async () => true },
        runtime: { sendNativeMessage: async () => ({ ok: true, token: 'Z'.repeat(43), port: 52002 }) },
        tabs: {
          query: async () => [{ id: 3, url: 'https://www.youtube.com/watch?v=v3' }],
          sendMessage: async () => ({ paired: true, connected: true }),
        },
        scripting: { executeScript: async a => a.func ? [{ result: 'https://www.youtube.com', documentId: 'doc3' }] : [{}] },
        storage: {
          session: { get: async () => ({ pair }), set: async x => { pair = x.pair; }, remove: async () => { pair = undefined; } },
          local: { get: async () => localPrefs, set: async p => Object.assign(localPrefs, p) },
        },
      },
      document: { getElementById: k => el[k], querySelectorAll: () => [], documentElement: {} },
      crypto: { randomUUID: () => '12345678-1234-4234-8234-000000000099' },
      URL, Date, AbortSignal,
      fetch: async url => { fetchUrls.push(url); return { ok: true }; },
    };
    vm.createContext(ctx);
    vm.runInContext(popupCode, ctx);
    await el.stop.onclick();
    eq(localPrefs.autoPaused, true);
    eq(fetchUrls[0], 'http://127.0.0.1:52001/disconnect');

    const h = makeWorkerHarness({ initialPrefs: { ...localPrefs } });
    await h.emitTabUpdated(4, { audible: true }, { id: 4, url: 'https://www.youtube.com/watch?v=other' });
    eq(h.getPair(), undefined);
    eq(h.nativeCalls.length, 0);

    await el.pair.onclick();
    eq(localPrefs.autoPaused, false);
    eq(pair.port, 52002);
    eq(pair.connected, true);
    eq(el.status.textContent, 'connected');
  }

  // 6. Closing the bound tab hands off to another audible YouTube tab in 'auto' mode (and not in 'pin')
  {
    const hAuto = makeWorkerHarness({
      initialPair: { tab: 1, token: 'A'.repeat(43), epoch: 'ep-a', port: 51839, expiresAt: Date.now() + 60000 },
      nativeReplies: [{ ok: true, token: 'B'.repeat(43), port: 51841 }],
      queryFn: () => [{ id: 2, url: 'https://music.youtube.com/watch?v=next1', audible: true }],
    });
    await hAuto.emitTabRemoved(1);
    eq(hAuto.getPair().tab, 2);
    eq(hAuto.getPair().port, 51841);

    const hPin = makeWorkerHarness({
      initialPair: { tab: 1, token: 'C'.repeat(43), epoch: 'ep-c', port: 51839, expiresAt: Date.now() + 60000 },
      initialPrefs: { mode: 'pin', autoPaused: false },
      queryFn: () => [{ id: 2, url: 'https://music.youtube.com/watch?v=next2', audible: true }],
    });
    await hPin.emitTabRemoved(1);
    eq(hPin.getPair(), undefined);
    eq(hPin.nativeCalls.length, 0);
  }

  // 7. Popup shows 'paired' (not false 'connected') if pair.connected is false on open
  {
    const el = Object.fromEntries(['status', 'token', 'pair', 'stop', 'modeAuto', 'modePin'].map(k => [
      k, { value: '', textContent: '', disabled: false, classList: { toggle() {} }, setAttribute() {} }
    ]));
    const ctx = {
      chrome: {
        i18n: { getMessage: k => k, getUILanguage: () => 'en' },
        storage: {
          session: { get: async () => ({ pair: { tab: 5, token: 'K'.repeat(43), epoch: 'ep-k', connected: false } }) },
          local: { get: async () => ({ mode: 'auto', autoPaused: false }) },
        },
      },
      document: { getElementById: k => el[k], querySelectorAll: () => [], documentElement: {} },
      URL, Date, AbortSignal,
    };
    vm.createContext(ctx);
    vm.runInContext(popupCode, ctx);
    await new Promise(r => setImmediate(r));
    eq(el.status.textContent, 'paired');
  }

  // 8. Manual pairing code accepts token:port and rejects out-of-range port
  {
    const el = Object.fromEntries(['status', 'token', 'pair', 'stop', 'modeAuto', 'modePin'].map(k => [
      k, { value: '', textContent: '', disabled: false, classList: { toggle() {} }, setAttribute() {} }
    ]));
    let pair = undefined;
    let execCount = 0;
    const fetchUrls = [];
    const ctx = {
      chrome: {
        i18n: { getMessage: k => k, getUILanguage: () => 'en' },
        permissions: { request: async () => true },
        runtime: { sendNativeMessage: async () => { throw Error('unexpected native'); } },
        tabs: {
          query: async () => [{ id: 8, url: 'https://www.youtube.com/watch?v=man1' }],
          sendMessage: async () => ({ paired: true, connected: true }),
        },
        scripting: { executeScript: async a => { execCount++; return a.func ? [{ result: 'https://www.youtube.com', documentId: 'doc8' }] : [{}]; } },
        storage: {
          session: { get: async () => ({ pair }), set: async x => { pair = x.pair; }, remove: async () => { pair = undefined; } },
          local: { get: async () => ({ mode: 'auto', autoPaused: false }), set: async () => {} },
        },
      },
      document: { getElementById: k => el[k], querySelectorAll: () => [], documentElement: {} },
      crypto: { randomUUID: () => '12345678-1234-4234-8234-000000000088' },
      URL, Date, AbortSignal,
      fetch: async url => { fetchUrls.push(url); return { ok: true }; },
    };
    vm.createContext(ctx);
    vm.runInContext(popupCode, ctx);
    el.token.value = 'M'.repeat(43) + ':80';
    await el.pair.onclick();
    eq(el.status.textContent, 'invalidCode');
    eq(execCount, 0);

    el.token.value = 'M'.repeat(43) + ':54321';
    await el.pair.onclick();
    eq(pair.token, 'M'.repeat(43));
    eq(pair.port, 54321);
    eq(el.status.textContent, 'connected');
    await el.stop.onclick();
    eq(fetchUrls[0], 'http://127.0.0.1:54321/disconnect');
  }

  console.log('PASS: ' + n + ' extension 0.5.0 auto-connect & dynamic port assertions');
})().catch(e => { console.error(e); process.exitCode = 1; });
