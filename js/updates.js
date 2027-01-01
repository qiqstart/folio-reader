// Checking for a new version of the app from Settings. Only the service worker changes here:
// books, marks, PDFs and their caches are never removed.
import * as store from './store.js';

const OFFLINE = "Can't reach the server, try again when online";
const SW_URL = new URL('../sw.js', import.meta.url);
const OPTIONS = { updateViaCache: 'none' };

export function parseVersion(text) {
  const m = /^const VERSION = ['"]([^'"]+)['"];/m.exec(text);
  return m ? m[1] : null;
}

/** The version string collects a suffix per release; the base and the latest release tell them apart. */
export function shortVersion(version) {
  if (!version) return '';
  const parts = version.split('-');
  return parts.length > 1 ? parts[0] + '-' + parts[parts.length - 1] : version;
}

function timeout(promise, ms, message = 'Timed out') {
  let timer;
  return Promise.race([
    promise,
    new Promise((_, reject) => { timer = setTimeout(() => reject(new Error(message)), ms); }),
  ]).finally(() => clearTimeout(timer));
}

function workerVersion(worker) {
  if (!worker || worker.state === 'redundant') return Promise.resolve(null);
  return new Promise((resolve) => {
    const channel = new MessageChannel();
    const done = (v) => {
      clearTimeout(timer);
      channel.port1.close();
      resolve(v);
    };
    const timer = setTimeout(() => done(null), 2000);
    channel.port1.onmessage = (e) => done(e.data && e.data.version || null);
    try {
      worker.postMessage({ type: 'folio:get-version' }, [channel.port2]);
    } catch (_) {
      done(null);
    }
  });
}

/** Resolve when a worker is ready to serve the app, or is installed and waiting. */
function settled(worker, reg) {
  return new Promise((resolve, reject) => {
    let timer;
    const finish = (err) => {
      clearTimeout(timer);
      worker.removeEventListener('statechange', change);
      if (err) reject(err);
      else resolve();
    };
    const change = () => {
      if (worker.state === 'activated' || worker.state === 'redundant') {
        finish(worker.state === 'redundant' ? new Error('The update could not be installed') : null);
      } else if (worker.state === 'installed' && reg.waiting === worker) {
        finish();
      }
    };
    timer = setTimeout(() => finish(new Error('The update is taking too long')), 120000);
    worker.addEventListener('statechange', change);
    change();
  });
}

function activated(worker) {
  if (!worker) return Promise.reject(new Error('No service worker'));
  if (worker.state === 'activated') return Promise.resolve();
  return new Promise((resolve, reject) => {
    let timer;
    const change = () => {
      if (worker.state !== 'activated' && worker.state !== 'redundant') return;
      clearTimeout(timer);
      worker.removeEventListener('statechange', change);
      if (worker.state === 'activated') resolve();
      else reject(new Error('The update could not be activated'));
    };
    timer = setTimeout(() => {
      worker.removeEventListener('statechange', change);
      reject(new Error('The update could not be activated'));
    }, 15000);
    worker.addEventListener('statechange', change);
    change();
  });
}

const supported = typeof navigator !== 'undefined' && 'serviceWorker' in navigator && typeof window !== 'undefined' && window.isSecureContext;
const dev = typeof location !== 'undefined' && new URLSearchParams(location.search).has('dev');
const sw = supported ? navigator.serviceWorker : null;
const enabled = !!sw && !dev;

// Remember the worker that served this page before anything can replace it.
const initialController = enabled ? sw.controller : null;
let current = null;
let ready = false;
let status = '';
let checking = null;
let manual = false;
let reloading = false;
let reloaded = false;
let lastCheck = Date.now();
let started = false;
let reg = null;
let panel = null;

const initial = enabled && initialController
  ? workerVersion(initialController).then((v) => {
      if (v) current = v;
      render();
    })
  : Promise.resolve();

async function compare() {
  await initial;
  const r = reg || await sw.getRegistration(SW_URL.href);
  if (!r) return null;
  reg = r;
  watch(r);
  if (!current && !initialController && r.active) current = await workerVersion(r.active);
  const candidate = r.waiting || r.active || sw.controller;
  const v = await workerVersion(candidate);
  if (v && current) ready = v !== current || !!r.waiting;
  else if (!current && initialController && candidate && candidate !== initialController) ready = true;
  return v;
}

async function sync() {
  if (!enabled) return;
  await compare();
  if (!checking && !reloading) {
    if (ready && status !== OFFLINE) status = 'New version ready';
  }
  render();
}

const watched = new WeakSet();
function watch(r) {
  if (watched.has(r)) return;
  watched.add(r);
  r.addEventListener('updatefound', () => {
    const w = r.installing;
    if (w) settled(w, r).then(() => sync(), () => {}).catch(() => {});
  });
}

function render() {
  if (!panel || !panel.isConnected) return;
  const version = panel.querySelector('#st-version');
  const check = panel.querySelector('#st-check');
  const reload = panel.querySelector('#st-reload');
  const text = panel.querySelector('#st-update-status');
  version.textContent = current ? shortVersion(current) : dev ? 'Development mode' : '—';
  version.title = current || '';
  check.disabled = !enabled || !!(checking && manual) || reloading;
  reload.hidden = !ready;
  reload.disabled = reloading;
  const shown = reloading ? 'Reloading…' : checking && manual ? 'Checking…' : status;
  if (text.textContent !== shown) text.textContent = shown;
  text.hidden = !shown;
}

const offlineError = () => Object.assign(new Error(OFFLINE), { offline: true });

async function runCheck() {
  lastCheck = Date.now();
  const previous = status;
  try {
    if (navigator.onLine === false) throw offlineError();
    await initial;
    let response, source;
    const abort = new AbortController();
    const timer = setTimeout(() => abort.abort(), 10000);
    try {
      response = await fetch(SW_URL.href, { cache: 'no-store', signal: abort.signal });
      source = await response.text();
    } catch (_) {
      throw offlineError();
    } finally {
      clearTimeout(timer);
    }
    if (!response.ok) throw offlineError();
    const latest = parseVersion(source);
    if (!latest) throw new Error('Unrecognized service worker');

    reg = await sw.getRegistration(SW_URL.href);
    if (!reg) reg = await sw.register(SW_URL.href, OPTIONS);
    watch(reg);

    const found = new Set();
    const onFound = () => { if (reg.installing) found.add(reg.installing); };
    reg.addEventListener('updatefound', onFound);
    if (reg.installing) found.add(reg.installing);
    try {
      try {
        await timeout(reg.update(), 15000);
      } catch (err) {
        if (navigator.onLine === false || err.name === 'TypeError') throw offlineError();
        throw err;
      }
      if (reg.installing) found.add(reg.installing);
      for (const w of found) await settled(w, reg);
      if (reg.installing && !found.has(reg.installing)) await settled(reg.installing, reg);
      if (reg.active && reg.active.state !== 'activated' && !reg.waiting) await activated(reg.active);
    } finally {
      reg.removeEventListener('updatefound', onFound);
    }

    const v = await compare();
    if (ready) status = 'New version ready';
    else if (current && latest !== current) status = manual ? "Couldn't download the new version, try again" : previous;
    else if (manual) status = 'Up to date (version ' + shortVersion(current || v) + ')';
    else if (!manual && previous === OFFLINE) status = '';
  } catch (err) {
    if (manual) {
      if (err.offline || navigator.onLine === false) status = OFFLINE;
      else status = ready ? 'New version ready' : "Couldn't check for updates, try again";
    }
  }
}

export function checkForUpdates({ silent = false } = {}) {
  if (!enabled || reloading) return Promise.resolve();
  if (!silent) manual = true;
  if (!checking) {
    checking = runCheck().finally(() => {
      checking = null;
      manual = false;
      render();
    });
  }
  render();
  return checking;
}

async function applyUpdate(app) {
  if (!enabled || reloading) return;
  if (app.importing || app.backing) {
    status = 'Wait until Folio finishes adding or saving books, then reload';
    render();
    return;
  }
  reloading = true;
  render();
  try {
    app.saveNow();
    await store.flushWrites();
    const r = reg || await sw.getRegistration(SW_URL.href);
    const reloadOnce = () => {
      if (reloaded) return;
      reloaded = true;
      location.reload();
    };
    if (r && r.waiting) {
      const waiting = r.waiting;
      await new Promise((resolve, reject) => {
        let timer;
        const cleanup = () => {
          clearTimeout(timer);
          sw.removeEventListener('controllerchange', changed);
        };
        const changed = () => {
          cleanup();
          activated(waiting).then(resolve, reject);
        };
        sw.addEventListener('controllerchange', changed, { once: true });
        timer = setTimeout(() => {
          cleanup();
          if (waiting.state === 'activated' && sw.controller === waiting) resolve();
          else reject(new Error('The update could not be activated'));
        }, 15000);
        try {
          waiting.postMessage({ type: 'folio:skip-waiting' });
        } catch (err) {
          cleanup();
          reject(err);
        }
      });
    } else if (r && r.active) {
      // Folio normally activates new workers by itself; this page is still running the earlier one.
      await activated(r.active);
    }
    app.saveNow();
    await store.flushWrites();
    reloadOnce();
  } catch (err) {
    console.warn('update reload', err);
    reloading = false;
    status = "Couldn't reload the new version, try again";
    render();
  }
}

export function startUpdates(registration) {
  if (!enabled || started) return;
  started = true;
  Promise.resolve(registration).then((r) => {
    if (r) {
      reg = r;
      watch(r);
    }
    return sync();
  }).catch(() => {});
  sw.addEventListener('controllerchange', () => { sync().catch(() => {}); });

  const auto = (force = false) => {
    if (location.protocol === 'app:' || document.visibilityState === 'hidden') return;
    if (navigator.onLine === false || checking || ready || reloading) return;
    if (force !== true && Date.now() - lastCheck < 60000) return;
    checkForUpdates({ silent: true }).catch(() => {});
  };
  window.addEventListener('focus', () => auto());
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') auto();
  });
  window.addEventListener('pageshow', (e) => { if (e.persisted) auto(); });
  window.addEventListener('online', () => auto(true));
}

export function mountUpdates(body, app) {
  panel = body.querySelector('#st-updates');
  if (!panel) return;
  panel.querySelector('#st-check').addEventListener('click', () => checkForUpdates());
  panel.querySelector('#st-reload').addEventListener('click', () => applyUpdate(app));
  if (!enabled) status = dev ? 'Updates are off in development mode' : 'Updates are not available in this browser';
  render();
  if (enabled) sync().catch(() => {});
}
