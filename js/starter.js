// Starter bookcase for this fork:
//   - Bibles:       The Holy Bible (BSB) — full 66 books, CC0 1.0 Public Domain
//   - Devotions:    Morning and Evening by C. H. Spurgeon — Public Domain / CC0 1.0
//   - Sermon Notes: 24-page ruled notebook
//
// Books are added through the app's own import path. Existing books and pen marks
// are never replaced or wiped on upgrade.

import * as store from './store.js';
import { saveShelves } from './arrange.js';

const FLAG_V1 = 'folio-reader-starter-seeded';
const FLAG_V2 = 'folio.starter.v2';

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

// Mapping for existing unshelved starter books (including v1's short WEB Bible)
const LEGACY_SHELF_BY_TITLE = new Map([
  ['the holy bible (bsb)', 'bibles'],
  ['john and psalms 1-23 (web)', 'bibles'],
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

async function fetchStarterFile(s) {
  const res = await fetch(s.url);
  if (!res.ok) throw new Error(`${s.name}: ${res.status}`);
  const blob = await res.blob();
  return new File([blob], s.name, { type: 'application/pdf' });
}

/** Add any starter books that are not already on the shelf or in the bin, placing each onto its designated shelf. */
export async function loadStarterShelf(app) {
  const shelfMap = ensureStarterShelves(app);
  const moved = await assignExistingStarterShelves(app, shelfMap);
  const missing = await missingStarters();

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

  if (moved > 0 || addedTitles.length > 0) {
    app.metas = await store.listBooks();
    app.relayout();
    if (app.group === 'shelves' && app.shelf && app.shelf.rows && app.shelf.rows.length) {
      app.shelf.goToRow(0);
    }
  }
  return addedTitles;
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
  await refresh();
}
