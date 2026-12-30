// Starter bookcase for this fork:
//   - Bibles:       The Holy Bible (BSB) — full 66 books, CC0 1.0 Public Domain
//                   The Holy Bible (WEB) — full 66 books, Public Domain (added by the v3 migration)
//   - Devotions:    Morning and Evening by C. H. Spurgeon — Public Domain / CC0 1.0
//   - Sermon Notes: 24-page ruled notebook
//
// Books are added through the app's own import path. Existing books and pen marks
// are never replaced or wiped on upgrade.

import * as store from './store.js';
import { openPdf, readOutline } from './pdfdoc.js';
import { saveShelves } from './arrange.js';
import { fromFor, pagesFor, startOf } from './leaves.js';
import { NUMS, pdfNames } from './text.js';

const FLAG_V1 = 'folio-reader-starter-seeded';
const FLAG_V2 = 'folio.starter.v2';
const FLAG_V3 = 'folio.starter.v3';
const FLAG_V4 = 'folio.starter.v4';
const FLAG_LAYOUT = 'folio.layout.18';

export const STARTER_SHELVES = [
  { id: 'bibles', name: 'Bibles' },
  { id: 'devotions', name: 'Devotions' },
  { id: 'sermon-notes', name: 'Sermon Notes' },
];

export const STARTERS = [
  {
    url: './starter/holy-bible-bsb.pdf',
    name: 'The Holy Bible (BSB).pdf',
    title: 'The Holy Bible (BSB)',
    author: 'Berean Standard Bible',
    shelf: 'bibles',
    section: 'English',
  },
  {
    url: './starter/holy-bible-web.pdf',
    name: 'The Holy Bible (WEB).pdf',
    title: 'The Holy Bible (WEB)',
    author: 'World English Bible',
    shelf: 'bibles',
    section: 'English',
  },
  {
    url: './starter/morning-and-evening.pdf',
    name: 'Morning and Evening.pdf',
    title: 'Morning and Evening',
    author: 'Charles H. Spurgeon',
    shelf: 'devotions',
  },
  {
    url: './starter/sermon-notes.pdf',
    name: 'Sermon Notes.pdf',
    title: 'Sermon Notes',
    author: '',
    shelf: 'sermon-notes',
  },
];

// Starter books added by the v3 migration, for people who already had the v2 bookcase.
// Only these are added on upgrade: a v2 starter book the reader deleted stays deleted.
export const V3_ADDITIONS = ['The Holy Bible (WEB)'];

// English Bibles put in the "English" section of the Bibles shelf by v3, only if they
// are on the Bibles shelf and have no section yet (a section the reader chose stays).
const V3_ENGLISH_TITLES = new Set(['the holy bible (bsb)', 'the holy bible (web)']);
const ENGLISH_SECTION = 'English';

// Mapping for existing unshelved starter books (including v1's short WEB Bible)
const LEGACY_SHELF_BY_TITLE = new Map([
  ['the holy bible (bsb)', 'bibles'],
  ['john and psalms 1-23 (web)', 'bibles'],
  ['the holy bible (web)', 'bibles'],
  ['morning and evening', 'devotions'],
  ['sermon notes', 'sermon-notes'],
]);

function normTitle(t) {
  return (t || '').trim().toLowerCase();
}

function isV2Seeded() {
  try {
    return localStorage.getItem(FLAG_V2) === '1';
  } catch {
    return false;
  }
}

function markV2Seeded() {
  try {
    localStorage.setItem(FLAG_V2, '1');
    localStorage.setItem(FLAG_V1, '1');
  } catch {}
}

function isV3Seeded() {
  try {
    return localStorage.getItem(FLAG_V3) === '1';
  } catch {
    return false;
  }
}

function markV3Seeded() {
  try {
    localStorage.setItem(FLAG_V3, '1');
  } catch {}
}

function isV4Seeded() {
  try {
    return localStorage.getItem(FLAG_V4) === '1';
  } catch {
    return false;
  }
}

function markV4Seeded() {
  try {
    localStorage.setItem(FLAG_V4, '1');
  } catch {}
}

function hasExplicitGroupPref() {
  try {
    return localStorage.getItem('folio.group') !== null;
  } catch {
    return false;
  }
}

/** Ensure the 3 starter shelves exist in app.shelves and localStorage, returning a map of canonical id -> actual shelf object. */
export function ensureStarterShelves(app) {
  let changed = false;
  const resolved = new Map();
  for (const def of STARTER_SHELVES) {
    let existing = app.shelves.find(
      (s) => s.id === def.id || (s.name || '').trim().toLowerCase() === def.name.toLowerCase(),
    );
    if (!existing) {
      existing = { id: def.id, name: def.name };
      app.shelves.push(existing);
      changed = true;
    }
    resolved.set(def.id, existing);
  }
  if (changed) saveShelves(app.shelves);
  return resolved;
}

/** Assign any existing unshelved starter books (e.g. from v1) to their matching shelf without touching marks. */
async function assignExistingStarterShelves(app, shelfMap) {
  const changed = [];
  for (const m of app.metas) {
    if (m.shelf) continue;
    const targetKey = LEGACY_SHELF_BY_TITLE.get(normTitle(m.title));
    if (!targetKey) continue;
    const s = shelfMap.get(targetKey);
    if (!s) continue;
    m.shelf = s.id;
    m.shelfName = s.name;
    changed.push(m);
  }
  if (changed.length) {
    await store.putBooks(changed);
  }
  return changed.length;
}

async function knownTitles() {
  const live = await store.listBooks();
  const gone = await store.goneBooks().catch(() => []);
  return new Set([...live, ...gone].map((m) => normTitle(m.title)));
}

async function missingStarters() {
  const have = await knownTitles();
  return STARTERS.filter((s) => !have.has(normTitle(s.title)));
}

/** Put the English Bibles in the Bibles shelf's "English" section when they have no section yet. */
async function assignEnglishSection(shelfMap) {
  const bibles = shelfMap.get('bibles');
  if (!bibles) return 0;
  const changed = [];
  for (const m of await store.listBooks()) {
    if (m.shelf !== bibles.id || m.section) continue;
    if (!V3_ENGLISH_TITLES.has(normTitle(m.title))) continue;
    m.section = ENGLISH_SECTION;
    changed.push(m);
  }
  if (changed.length) await store.putBooks(changed);
  return changed.length;
}

async function fetchStarterFile(s) {
  const res = await fetch(s.url);
  if (!res.ok) throw new Error(`${s.name}: ${res.status}`);
  const blob = await res.blob();
  return new File([blob], s.name, { type: 'application/pdf' });
}

async function addStarters(app, shelfMap, missing) {
  const addedTitles = [];
  for (const s of missing) {
    const file = await fetchStarterFile(s);
    const targetShelf = shelfMap.get(s.shelf);
    const shelfId = targetShelf ? targetShelf.id : null;
    await app.queueImport(1, () =>
      app.takeFiles([file], shelfId, {
        title: s.title,
        author: s.author,
        sure: true,
        step: (p) => app.ui.toast(`Adding ${s.title}…`, 60000, p),
      }),
    );
    addedTitles.push(s.title);
  }
  return addedTitles;
}

async function refreshLibrary(app, changed) {
  if (!changed) return;
  app.metas = await store.listBooks();
  app.relayout();
  if (app.group === 'shelves' && app.shelf && app.shelf.rows && app.shelf.rows.length) {
    app.shelf.goToRow(0);
  }
}

/** Add any starter books that are not already on the shelf or in the bin, placing each onto its designated shelf. */
export async function loadStarterShelf(app) {
  const shelfMap = ensureStarterShelves(app);
  const moved = await assignExistingStarterShelves(app, shelfMap);
  const missing = await missingStarters();
  const addedTitles = await addStarters(app, shelfMap, missing);
  const sectioned = isV3Seeded() ? await assignEnglishSection(shelfMap) : 0;
  await refreshLibrary(app, moved > 0 || addedTitles.length > 0 || sectioned > 0);
  return addedTitles;
}

/**
 * v3 migration: add the full World English Bible to the Bibles shelf for readers who already
 * had the v2 bookcase, and put the English Bibles in its "English" section. Books and pen
 * marks already there are never replaced or removed, and a WEB the reader deleted (in the bin)
 * is not added again.
 */
export async function migrateStarterV3(app) {
  if (isV3Seeded()) return [];
  const shelfMap = ensureStarterShelves(app);
  const missing = (await missingStarters()).filter((s) => V3_ADDITIONS.includes(s.title));
  const addedTitles = await addStarters(app, shelfMap, missing);
  const sectioned = await assignEnglishSection(shelfMap);
  await refreshLibrary(app, addedTitles.length > 0 || sectioned > 0);
  markV3Seeded();
  return addedTitles;
}

/**
 * v4 migration: upgrade existing readers' stored BSB and WEB PDFs in-place to the
 * zero-reflow cross-referenced editions. Only upgrades when the new PDF has the exact
 * same page count as the stored copy, and passes marks = null to store.resetBook so
 * all existing pen strokes, highlights, bookmarks, and reading positions stay intact.
 */
export async function migrateStarterV4(app) {
  if (isV4Seeded()) return [];
  const targets = STARTERS.filter((s) => V3_ENGLISH_TITLES.has(normTitle(s.title)));
  const live = await store.listBooks();
  const upgraded = [];
  for (const s of targets) {
    const existing = live.find((m) => normTitle(m.title) === normTitle(s.title));
    if (!existing) continue;
    try {
      const res = await fetch(s.url);
      if (!res.ok) continue;
      const blob = await res.blob();
      if (blob.size === existing.size) continue;
      const doc = await openPdf(await blob.arrayBuffer());
      const pages = doc.numPages;
      await doc.destroy();
      if (existing.pages && pages !== existing.pages) {
        console.warn('starter v4: skipping upgrade because page count changed', s.title, existing.pages, pages);
        continue;
      }
      await store.resetBook({ ...existing, size: blob.size }, blob, {}, null);
      upgraded.push(s.title);
    } catch (err) {
      console.warn('starter v4 upgrade skipped for', s.title, err);
    }
  }
  if (upgraded.length) {
    app.metas = await store.listBooks();
  }
  markV4Seeded();
  return upgraded;
}

// Editions rebuilt for #18 (each Bible book on its own page, punctuation kept with its word).
// Page numbers changed, so a stored copy is replaced only when nothing in it depends on a page:
// no pen marks, highlights or notes, no bookmarks, and the reader has not moved past the start.
// A copy that has any of those keeps its old PDF, and its marks stay on the right pages.
export const LAYOUT_EDITIONS = [
  { url: './starter/holy-bible-bsb.pdf', title: 'The Holy Bible (BSB)' },
  { url: './starter/holy-bible-web.pdf', title: 'The Holy Bible (WEB)' },
  { url: './starter/morning-and-evening.pdf', title: 'Morning and Evening' },
  { url: './library/pdfs/hebrew-ot-wlc.pdf', title: 'Westminster Leningrad Codex' },
  { url: './library/pdfs/hebrew-ot-tahot.pdf', title: 'STEPBible Hebrew Old Testament (TAHOT)' },
  { url: './library/pdfs/greek-nt-byz.pdf', title: 'Byzantine Greek New Testament (Robinson–Pierpont)' },
  { url: './library/pdfs/greek-nt-tagnt.pdf', title: 'STEPBible Greek New Testament (TAGNT)' },
  { url: './library/pdfs/hebrew-bible-modern.pdf', title: 'Modern Hebrew Bible' },
  { url: './library/pdfs/hebrew-nt-salkinson-ginsburg.pdf', title: 'Salkinson–Ginsburg Hebrew New Testament' },
  { url: './library/pdfs/holy-bible-arabic-vdv.pdf', title: 'Smith–Van Dyck Arabic Bible' },
  { url: './library/pdfs/chinese-union-simplified.pdf', title: '圣经 — 和合本（简体）' },
  { url: './library/pdfs/chinese-union-traditional.pdf', title: '聖經 — 和合本（繁體）' },
];

function isLayoutSeeded() {
  try {
    return localStorage.getItem(FLAG_LAYOUT) === '1';
  } catch {
    return false;
  }
}

function markLayoutSeeded() {
  try {
    localStorage.setItem(FLAG_LAYOUT, '1');
  } catch {}
}

/** Does this book's metadata contain anything tied to a page number? RTL books start at the other end. */
function hasLayoutPlaces(meta) {
  if ((meta.bookmarks || []).length) return true;
  if (Object.keys(meta.flagNames || {}).length || meta.own) return true;
  const start = startOf(meta);
  if ((meta.spread || 0) !== start) return true;
  if (meta.near || (meta.back && meta.back.s !== start)) return true;
  return false;
}

/** True when a stored book has nothing tied to a page number. */
export async function unusedForLayout(meta) {
  if (meta.gone || hasLayoutPlaces(meta)) return false;
  const marks = await store.getMarks(meta.id);
  return marks.size === 0;
}

/** The metadata of the rebuilt edition, keeping the book's id, shelf, direction and place in the bookcase. */
export function layoutBookMeta(existing, { size, pages, fingerprint, outline, labels = null }) {
  const next = {
    ...existing,
    size,
    pages,
    fingerprint,
    outline: outline.slice(0, 400).map((o) => ({
      ...o,
      page: existing.turned && o.page ? pages + 1 - o.page : o.page,
    })),
  };
  for (const k of ['side', 'near', 'back', 'nums']) delete next[k];
  if (labels) next.nums = { v: NUMS, labels };
  if (existing.turned) {
    next.turned = pages;
    next.pages = pagesFor(next);
    const from = fromFor(next);
    if (from === 1) delete next.from;
    else next.from = from;
    delete next.inner;
  }
  next.spread = startOf(next);
  return next;
}

/**
 * Layout migration (#18): give readers the rebuilt edition when their stored copy has no
 * marks, bookmarks or reading position. Copies that do are left exactly as they are.
 * The book keeps its id, shelf and place in the bookcase.
 */
export async function migrateLayoutEdition(app) {
  if (isLayoutSeeded()) return [];
  const live = await store.listBooks();
  const upgraded = [];
  let failed = false;
  for (const edition of LAYOUT_EDITIONS) {
    const matches = live.filter((m) => normTitle(m.title) === normTitle(edition.title));
    for (const existing of matches) {
      try {
        if (!(await unusedForLayout(existing))) continue;
        const res = await fetch(edition.url);
        if (!res.ok) {
          failed = true;
          continue;
        }
        const blob = await res.blob();
        if (blob.size === existing.size) continue;
        const buf = await blob.arrayBuffer();
        const doc = await openPdf(buf);
        let data;
        try {
          data = {
            size: blob.size,
            pages: doc.numPages,
            fingerprint: `${(doc.fingerprints && doc.fingerprints[0]) || ''}:${blob.size}`,
            outline: await readOutline(doc),
            labels: await pdfNames(doc),
          };
        } finally {
          await doc.destroy();
        }
        // Check and write in one transaction using the latest metadata, in case another tab changed the book.
        const changed = await store.replaceUnusedBook(existing, blob, (latest) => layoutBookMeta(latest, data), hasLayoutPlaces);
        if (changed) upgraded.push(changed.title);
      } catch (err) {
        failed = true;
        console.warn('layout edition upgrade skipped', edition.title, err);
      }
    }
  }
  if (upgraded.length) {
    app.metas = await store.listBooks();
    app.relayout();
  }
  if (!failed) markLayoutSeeded();
  return upgraded;
}
  return upgraded;
}

export async function setupStarterShelf(app) {
  const btn = document.getElementById('starter-btn');
  const refresh = async () => {
    if (!btn) return;
    const missing = await missingStarters();
    btn.hidden = missing.length === 0;
  };

  if (btn) {
    btn.addEventListener('click', async () => {
      btn.disabled = true;
      try {
        await loadStarterShelf(app);
        markV2Seeded();
        markV3Seeded();
      } catch (err) {
        console.error('starter shelf', err);
        app.ui.toast('Could not load the starter shelf', 4000);
      } finally {
        btn.disabled = false;
        await refresh();
      }
    });
  }

  if (!isV2Seeded()) {
    try {
      if (!hasExplicitGroupPref() && app.group !== 'shelves') {
        app.group = 'shelves';
        app.ui.setSortLabel(app.arrangeLabel());
      }
      await loadStarterShelf(app);
      markV2Seeded();
    } catch (err) {
      console.error('starter shelf', err);
    }
  }
  try {
    await migrateStarterV3(app);
  } catch (err) {
    console.error('starter shelf v3', err);
  }
  try {
    await migrateLayoutEdition(app);
  } catch (err) {
    console.error('layout edition', err);
  }
  try {
    await migrateStarterV4(app);
  } catch (err) {
    console.error('starter shelf v4', err);
  }
  await refresh();
}
