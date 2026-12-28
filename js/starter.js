// Starter shelf for this fork: a blank ruled Sermon Notes notebook and a short
// public-domain Bible (John and Psalms 1–23, World English Bible).
// Books are added through the app's own import path. Existing books and marks are never replaced.

import * as store from './store.js';

const FLAG = 'folio-reader-starter-seeded';

export const STARTERS = [
  { url: './starter/sermon-notes.pdf', name: 'Sermon Notes.pdf', title: 'Sermon Notes' },
  { url: './starter/john-psalms-web.pdf', name: 'John and Psalms 1-23 (WEB).pdf', title: 'John and Psalms 1-23 (WEB)' },
];

function seeded() {
  try {
    return localStorage.getItem(FLAG) === '1';
  } catch {
    return false;
  }
}

function markSeeded() {
  try {
    localStorage.setItem(FLAG, '1');
  } catch {}
}

async function knownTitles() {
  const live = await store.listBooks();
  const gone = await store.goneBooks().catch(() => []);
  return new Set([...live, ...gone].map((m) => (m.title || '').trim()));
}

async function missingStarters() {
  const have = await knownTitles();
  return STARTERS.filter((s) => !have.has(s.title));
}

async function filesFor(list) {
  const files = [];
  for (const s of list) {
    const res = await fetch(s.url);
    if (!res.ok) throw new Error(`${s.name}: ${res.status}`);
    const blob = await res.blob();
    files.push(new File([blob], s.name, { type: 'application/pdf' }));
  }
  return files;
}

/** Add any starter books that are not already on the shelf or in the bin. */
export async function loadStarterShelf(app) {
  const missing = await missingStarters();
  if (!missing.length) return [];
  const files = await filesFor(missing);
  await app.addFiles(files);
  return missing.map((s) => s.title);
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
        markSeeded();
      } catch (err) {
        console.error('starter shelf', err);
        app.ui.toast('Could not load the starter shelf', 4000);
      } finally {
        btn.disabled = false;
        await refresh();
      }
    });
  }

  const live = await store.listBooks();
  const gone = await store.goneBooks().catch(() => []);
  if (!seeded() && live.length === 0 && gone.length === 0) {
    try {
      await loadStarterShelf(app);
      markSeeded();
    } catch (err) {
      console.error('starter shelf', err);
    }
  } else if (!seeded()) {
    // A library that already has books is left alone. The button can add the starters later.
    markSeeded();
  }
  await refresh();
}
