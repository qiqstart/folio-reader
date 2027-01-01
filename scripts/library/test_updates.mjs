// Run: node --experimental-vm-modules --test scripts/library/test_updates.mjs
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import vm from 'node:vm';
import { parseVersion, shortVersion } from '../../js/updates.js';

const source = await readFile(new URL('../../sw.js', import.meta.url), 'utf8');

function worker() {
  const listeners = new Map();
  let skipped = 0;
  const touched = [];
  const context = vm.createContext({
    URL,
    self: {
      location: { href: 'https://example.test/folio/sw.js', origin: 'https://example.test' },
      addEventListener: (event, fn) => listeners.set(event, fn),
      skipWaiting: async () => { skipped++; },
    },
    caches: {
      open: async () => { touched.push('open'); },
      match: async () => { touched.push('match'); },
      keys: async () => { touched.push('keys'); return []; },
      delete: async () => { touched.push('delete'); },
    },
  });
  vm.runInContext(source, context);
  return { listeners, touched, skipped: () => skipped };
}

test('settings reads the service worker version and precaches the update module', () => {
  const version = parseVersion(source);
  assert.ok(version);
  assert.match(version, /-updates31/);
  assert.equal(shortVersion(version), version.split('-')[0] + '-' + version.split('-').at(-1));
  assert.equal(parseVersion('<html>captive portal</html>'), null);
  const files = JSON.parse(/^const FILES = (.*);$/m.exec(source)[1]);
  assert.ok(files.includes('js/updates.js'));
});

test('service worker reports its version and activates only on the reload request', async () => {
  const w = worker();
  let reply = null;
  w.listeners.get('message')({ data: { type: 'folio:get-version' }, ports: [{ postMessage: (m) => { reply = m; } }] });
  assert.equal(reply.version, parseVersion(source));
  assert.equal(w.skipped(), 0);
  w.listeners.get('message')({ data: null, ports: [] });
  assert.equal(w.skipped(), 0);
  let pending;
  w.listeners.get('message')({ data: { type: 'folio:skip-waiting' }, waitUntil: (p) => { pending = p; } });
  await pending;
  assert.equal(w.skipped(), 1);
  assert.deepEqual(w.touched, []);
});

test('update checks bypass the app cache', () => {
  const w = worker();
  let responded = false;
  w.listeners.get('fetch')({
    request: { method: 'GET', url: 'https://example.test/folio/sw.js' },
    respondWith: () => { responded = true; },
  });
  assert.equal(responded, false);
  assert.deepEqual(w.touched, []);
});
