// Run: node --experimental-vm-modules --test scripts/library/test_edition_safety.mjs
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import vm from 'node:vm';
import { Links, sha256, readVerifiedJSON } from '../../js/links.js';
import { lookupPickedWord } from '../../js/strongs.js';
import * as leaves from '../../js/leaves.js';

const read = (path) => readFile(new URL(`../../${path}`, import.meta.url));
// Optionally exercise actual historical bytes obtained from the pre-layout Git commit.
const oldBytes = new Blob([process.env.FOLIO_OLD_WEB ? await readFile(process.env.FOLIO_OLD_WEB) : 'legacy-web!!']);
const currentBytes = new Blob([await read('starter/holy-bible-web.pdf')]);
const webMeta = { id: 'old', title: 'The Holy Bible (WEB)', fileName: 'holy-bible-web.pdf', pages: 3474, size: oldBytes.size, spread: 0, bookmarks: [], openedAt: 0 };
const bsbMeta = { title: 'The Holy Bible (BSB)', fileName: 'holy-bible-bsb.pdf' };
const marks = new Map([[249, [{ color: 'red', points: [[0.1, 0.2]] }]]]);
// Optional dependency-free repository: use a temporary external emulator if supplied.
const idb = process.env.FOLIO_FAKE_INDEXEDDB ? await import(process.env.FOLIO_FAKE_INDEXEDDB) : null;
let fixture = 0;

async function runMigrations(meta, existingMarks, lateMark = false) {
  const files = new Map([[meta.id, oldBytes]]);
  const records = new Map([[meta.id, structuredClone(meta)]]);
  const markRows = new Map(existingMarks);
  const local = new Map();
  let replacementAttempts = 0;
  let store = {
    listBooks: async () => [...records.values()],
    getMarks: async () => markRows,
    // Model the existing store.replaceUnusedBook atomic recheck. This unit harness does not emulate IndexedDB.
    replaceUnusedBook: async (before, blob, rebuild, hasPlaces) => {
      replacementAttempts++;
      if (lateMark) markRows.set(249, marks.get(249));
      const latest = records.get(before.id);
      if (hasPlaces(latest) || markRows.size) return null;
      const next = rebuild(latest);
      records.set(before.id, next);
      files.set(before.id, blob);
      return next;
    },
    resetBook: () => { throw Error('unsafe reset path must never be reached'); },
  };
  if (idb) {
    globalThis.indexedDB = new idb.IDBFactory();
    globalThis.IDBKeyRange = idb.IDBKeyRange;
    const actual = await import(`../../js/store.js?fixture=${fixture++}`);
    await actual.addBook(structuredClone(meta), oldBytes, null);
    for (const [page, strokes] of existingMarks) await actual.putMarks(meta.id, page, strokes);
    store = { ...actual, replaceUnusedBook: async (...args) => {
      replacementAttempts++;
      if (lateMark) await actual.putMarks(meta.id, 249, marks.get(249));
      return actual.replaceUnusedBook(...args);
    }, resetBook: () => { throw Error('unsafe reset path must never be reached'); } };
  }
  const context = vm.createContext({ console, localStorage: {
    getItem: (key) => local.get(key) ?? null,
    setItem: (key, value) => local.set(key, value),
  }, fetch: async () => new Response(currentBytes) });
  const mods = {
    './store.js': store,
    './pdfdoc.js': { openPdf: async () => ({ numPages: 3474, fingerprints: ['new'], destroy: async () => {} }), readOutline: async () => [] },
    './arrange.js': { saveShelves: () => {} },
    './leaves.js': { fromFor: leaves.fromFor, pagesFor: leaves.pagesFor, startOf: leaves.startOf },
    './text.js': { NUMS: 1, pdfNames: async () => null },
  };
  const m = new vm.SourceTextModule((await read('js/starter.js')).toString(), { context });
  await m.link((specifier) => {
    const exports = mods[specifier];
    return new vm.SyntheticModule(Object.keys(exports), function () {
      for (const [k, v] of Object.entries(exports)) this.setExport(k, v);
    }, { context });
  });
  await m.evaluate();
  const app = { relayout: () => {}, metas: [] };
  await m.namespace.migrateLayoutEdition(app);
  await m.namespace.migrateStarterV4(app);
  const file = idb ? await store.getFile(meta.id) : files.get(meta.id);
  return { bytes: Buffer.from(await file.arrayBuffer()), meta: idb ? (await store.listBooks())[0] : records.get(meta.id), marks: idb ? [...await store.getMarks(meta.id)] : [...markRows], replacementAttempts };
}

test('layout then v4 preserve a same-page-count WEB with bookmarks and marks', async () => {
  const meta = { ...webMeta, bookmarks: [124], spread: 124 };
  const result = await runMigrations(meta, marks);
  assert.deepEqual(result.bytes, Buffer.from(await oldBytes.arrayBuffer()));
  assert.deepEqual(result.meta, meta);
  assert.deepEqual(result.marks, [...marks]);
  assert.equal(result.replacementAttempts, 0);
});

test('ink-only, previously-opened and concurrent ink copies also stay unchanged', async () => {
  for (const [meta, rows, lateMark] of [[webMeta, marks, false], [{ ...webMeta, openedAt: 1 }, new Map(), false], [webMeta, new Map(), true]]) {
    const result = await runMigrations(meta, rows, lateMark);
    assert.deepEqual(result.bytes, Buffer.from(await oldBytes.arrayBuffer()));
    assert.deepEqual(result.meta, meta);
    if (lateMark) assert.deepEqual(result.marks, [...marks]);
  }
});

test('unused copy upgrades via atomic guard and new metadata', async () => {
  const result = await runMigrations(webMeta, new Map());
  assert.deepEqual(result.bytes, Buffer.from(await currentBytes.arrayBuffer()));
  assert.equal(result.meta.fingerprint, `new:${currentBytes.size}`);
  assert.equal(result.meta.size, currentBytes.size);
  assert.equal(result.replacementAttempts, 1);
});

function reader(meta) {
  const r = new Links();
  Object.assign(r, {
    meta, active: true, visit: 1, d: { from: 1, pages: 3768 },
    spreadPages: () => ({}), canTurn: () => true,
    pageHere: () => 3, goToPage: (page) => { r.arrived = page; },
    app: { ui: { showXrefs: (card) => { r.card = card; }, hideXrefs: () => {} } },
  });
  return r;
}

const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
async function waitForMap(r) {
  for (let i = 0; i < 80 && !r._xrefData; i++) await delay(20);
}

test('matching BSB can tap Genesis 1:5, jump/back, and look up H1254', async () => {
  const prev = global.fetch;
  global.fetch = async (url) => new Response(await read(url.replace(/^\.\//, '')));
  try {
    const blob = new Blob([await read('starter/holy-bible-bsb.pdf')]);
    const r = reader(bsbMeta);
    r.openLinks({ numPages: 3768 }, blob);
    await waitForMap(r);
    const pos = r._xrefData?.verses['Gen.1.5'];
    assert.ok(pos, 'matching study map loaded');
    const [page, u0, v0, u1, v1] = pos;
    r.hitPage = () => ({ page, u: (u0 + u1) / 2000, v: (v0 + v1) / 2000 });
    assert.equal(r.tapLink(0, 0), true);
    assert.equal(r.card.osis, 'Gen.1.5');
    const target = r.card.items.find((item) => item.page !== page) || r.card.items[0];
    r.jumpToVerse(target.ref, page, r.card.label);
    assert.equal(r.arrived, target.page);
    r.goBackLink();
    assert.equal(r.arrived, page);
    const picked = { t: { str: 'In the beginning God created' }, a: 21, b: 28, page: 3 };
    const study = await lookupPickedWord(bsbMeta, picked, r.studyPdfSha);
    assert.equal(study?.code, 'H1254');
    assert.equal(await lookupPickedWord(bsbMeta, picked, Promise.resolve(await sha256(await oldBytes.arrayBuffer()))), null);
    assert.equal(await lookupPickedWord({ ...bsbMeta, turned: 3768 }, picked, r.studyPdfSha), null);
    r.closeLinks();
  } finally { global.fetch = prev; }
});

test('old WEB and mismatched sidecar bytes fail closed, but native PDF links remain', async () => {
  const prev = global.fetch;
  const requested = [];
  global.fetch = async (url) => { requested.push(url); return new Response(await read(url.replace(/^\.\//, ''))); };
  try {
    const r = reader(webMeta);
    r.openLinks({ numPages: 3474 }, oldBytes);
    await r.studyPdfSha;
    await delay(200);
    assert.equal(r._xrefData, null);
    assert.ok(r._pageLinks, 'native link handling still initialized');
    assert.ok(requested.some(url => url.includes('web-edition.json')));
    assert.ok(!requested.some(url => url.includes('web-verses.json')));
    const x = await readVerifiedJSON('./library/xrefs/web-verses.json', 'wrong-digest');
    assert.equal(x, null);
    r.closeLinks();
  } finally { global.fetch = prev; }
});


test('new service worker precaches repaired module, activates and deletes only prior Folio caches', async () => {
  const old = 'folio-b6207429f369-layout18-feedback14-resize22-vr15-xrefs19-strongs20';
  const listeners = new Map(), deleted = [];
  let cacheKey, files, skipped = false, claimed = false;
  const context = vm.createContext({
    self: { addEventListener: (event, f) => listeners.set(event, f), skipWaiting: async () => { skipped = true; }, clients: { claim: async () => { claimed = true; } } },
    caches: {
      open: async (key) => { cacheKey = key; return { addAll: async (paths) => { files = paths; } }; },
      keys: async () => [old, cacheKey, 'unrelated-cache'],
      delete: async (key) => { deleted.push(key); },
    },
  });
  vm.runInContext((await read('sw.js')).toString(), context);
  let completion;
  const event = { waitUntil: (promise) => { completion = promise; } };
  listeners.get('install')(event);
  await completion;
  assert.notEqual(cacheKey, old);
  assert.ok(files.includes('js/starter.js'));
  assert.ok(skipped);
  listeners.get('activate')(event);
  await completion;
  assert.deepEqual(deleted, [old]);
  assert.ok(claimed);
});
