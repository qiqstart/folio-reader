import { strongsBookId } from './strongs.js';
// Internal PDF GoTo link following and Bible cross-references (qiqstart/folio-reader#16).
// Mixed into Reader (reader.js). Works on any PDF with internal GoTo links, and adds a
// clean cross-reference popover when tapping verse numbers in supported Bibles (BSB, WEB).

import { clamp } from './anim.js';
import { firstInside } from './leaves.js';

const LINK_PAD_U = 0.018; // touch-friendly horizontal hit margin (fraction of page width)
const LINK_PAD_V = 0.014; // touch-friendly vertical hit margin (fraction of page height)
const FLASH_MS = 2400; // how long the landing verse/line stays softly highlighted
const MAX_HISTORY = 20;

const XREF_BOOK_BY_TITLE = new Map([
  ['the holy bible (bsb)', 'bsb'],
  ['the holy bible (web)', 'web'],
]);

let sharedRefsPromise = null;
const versesCache = new Map();

function normTitle(t) {
  return (t || '').trim().toLowerCase();
}

export function xrefBookId(meta) {
  if (!meta || meta.turned) return null;
  const byTitle = XREF_BOOK_BY_TITLE.get(normTitle(meta.title));
  if (byTitle) return byTitle;
  const fn = (meta.fileName || '').toLowerCase();
  if (fn.includes('holy-bible-bsb')) return 'bsb';
  if (fn.includes('holy-bible-web')) return 'web';
  return null;
}

function loadSharedRefs() {
  if (!sharedRefsPromise) {
    sharedRefsPromise = fetch('./library/xrefs/refs.json')
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null);
  }
  return sharedRefsPromise;
}

/** Exact bytes, not a document title, page count or PDF trailer ID, bind layout sidecars. */
export async function sha256(bytes) {
  try {
    const hash = await globalThis.crypto.subtle.digest('SHA-256', bytes);
    return Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, '0')).join('');
  } catch { return null; }
}

export async function readVerifiedJSON(url, expectedSha) {
  if (!expectedSha) return null;
  const res = await fetch(url);
  if (!res.ok) return null;
  const bytes = await res.arrayBuffer();
  if (await sha256(bytes) !== expectedSha) return null;
  return JSON.parse(new TextDecoder().decode(bytes));
}

function loadBookVerses(bookId, pdfSha) {
  if (!pdfSha) return Promise.resolve(null);
  const key = `${bookId}/${pdfSha}`;
  if (!versesCache.has(key)) {
    const p = fetch(`./library/xrefs/${bookId}-edition.json`)
      .then((r) => (r.ok ? r.json() : null))
      .then((edition) => {
        if (!edition) return null;
        if (edition.pdfSha256 === pdfSha) return readVerifiedJSON(`./library/xrefs/${bookId}-verses.json`, edition.versesSha256);
        // Earlier published editions kept by readers (#27): use the verse map built for that exact PDF.
        const alt = Array.isArray(edition.editions) ? edition.editions.find((e) => e && e.pdfSha256 === pdfSha) : null;
        if (!alt || typeof alt.verses !== 'string' || !/^[a-z0-9-]+\.json$/.test(alt.verses)) return null;
        return readVerifiedJSON(`./library/xrefs/${alt.verses}`, alt.versesSha256);
      })
      .then((data) => {
        if (!data || !data.verses) return null;
        const byPage = new Map();
        for (const [osis, arr] of Object.entries(data.verses)) {
          const [page, u0, v0, u1, v1] = arr;
          let list = byPage.get(page);
          if (!list) {
            list = [];
            byPage.set(page, list);
          }
          list.push({ osis, u0: u0 / 1000, v0: v0 / 1000, u1: u1 / 1000, v1: v1 / 1000 });
        }
        return { verses: data.verses, byPage };
      })
      .catch(() => null);
    versesCache.set(key, p);
  }
  return versesCache.get(key);
}

/** Format an OSIS verse or range id for display (e.g. "1John.4.9" -> "1 John 4:9", "Rom.1.19-20" -> "Rom 1:19–20"). */
export function formatOsis(ref, displayMap = null) {
  if (!ref) return '';
  const [start, end] = ref.split('-');
  const sp = start.split('.');
  if (sp.length !== 3) return ref;
  const book = (displayMap && displayMap[sp[0]]) || sp[0];
  let out = `${book} ${sp[1]}:${sp[2]}`;
  if (end) {
    const ep = end.split('.');
    if (ep.length === 1) out += `–${ep[0]}`;
    else if (ep.length === 3 && ep[0] === sp[0] && ep[1] === sp[1]) out += `–${ep[2]}`;
    else if (ep.length === 3 && ep[0] === sp[0]) out += `–${ep[1]}:${ep[2]}`;
    else if (ep.length === 3) out += `–${(displayMap && displayMap[ep[0]]) || ep[0]} ${ep[1]}:${ep[2]}`;
  }
  return out;
}

export function startOsis(ref) {
  return ref && ref.includes('-') ? ref.split('-', 1)[0] : ref;
}

/** Per-document cache of normalized PDF Link annotations, pre-warmed for visible spreads. */
class PageLinks {
  constructor(doc) {
    this.doc = doc;
    this.cache = new Map(); // page -> [{ u0, v0, u1, v1, dest, url }]
    this.pending = new Map();
  }

  warm(page) {
    if (!this.doc || page < 1 || page > this.doc.numPages) return;
    if (this.cache.has(page) || this.pending.has(page)) return;
    const p = this.doc
      .getPage(page)
      .then(async (pg) => {
        const vp = pg.getViewport({ scale: 1 });
        const anns = await pg.getAnnotations({ intent: 'display' });
        const W = vp.width || 1;
        const H = vp.height || 1;
        const out = [];
        for (const a of anns || []) {
          if (a.subtype !== 'Link' || !a.rect) continue;
          if (!a.dest && !a.url) continue;
          const r = vp.convertToViewportRectangle(a.rect);
          const u0 = Math.min(r[0], r[2]) / W;
          const u1 = Math.max(r[0], r[2]) / W;
          const v0 = Math.min(r[1], r[3]) / H;
          const v1 = Math.max(r[1], r[3]) / H;
          out.push({ u0, v0, u1, v1, dest: a.dest || null, url: a.url || null });
        }
        this.cache.set(page, out);
      })
      .catch(() => {
        this.cache.set(page, []);
      })
      .finally(() => {
        this.pending.delete(page);
      });
    this.pending.set(page, p);
  }

  hit(page, u, v) {
    const list = this.cache.get(page);
    if (!list || !list.length) return null;
    let best = null;
    let bestDist = Infinity;
    for (const a of list) {
      if (u < a.u0 - LINK_PAD_U || u > a.u1 + LINK_PAD_U || v < a.v0 - LINK_PAD_V || v > a.v1 + LINK_PAD_V) continue;
      const du = u < a.u0 ? a.u0 - u : u > a.u1 ? u - a.u1 : 0;
      const dv = v < a.v0 ? a.v0 - v : v > a.v1 ? v - a.v1 : 0;
      const d = du * du + dv * dv;
      if (d < bestDist) {
        bestDist = d;
        best = a;
      }
    }
    return best;
  }
}

async function resolveDest(doc, dest) {
  let arr = dest;
  if (typeof arr === 'string') arr = await doc.getDestination(arr);
  if (!Array.isArray(arr) || !arr.length) return null;
  const ref = arr[0];
  let idx = -1;
  if (typeof ref === 'number') idx = ref;
  else if (ref && typeof ref === 'object') idx = await doc.getPageIndex(ref);
  if (idx < 0 || idx >= doc.numPages) return null;
  const page = idx + 1;
  // Extract optional vertical target position (PDF y from bottom -> normalized v from top)
  let v = null;
  const kind = arr[1] && arr[1].name;
  let pdfY = null;
  if (kind === 'XYZ' && typeof arr[3] === 'number') pdfY = arr[3];
  else if ((kind === 'FitH' || kind === 'FitBH') && typeof arr[2] === 'number') pdfY = arr[2];
  if (pdfY != null) {
    try {
      const pg = await doc.getPage(page);
      const vp = pg.getViewport({ scale: 1 });
      const pt = vp.convertToViewportPoint(0, pdfY);
      if (vp.height > 0) v = clamp(pt[1] / vp.height, 0.04, 0.94);
    } catch {}
  }
  return { page, v };
}

export class Links {
  openLinks(doc, blob) {
    this._pageLinks = new PageLinks(doc);
    this._xrefData = null; // { refs, display, attribution, verses, byPage }
    this._linkHistory = [];
    this._flashTimer = 0;
    this._flashPending = null;
    this.warmVisibleLinks();

    const bid = xrefBookId(this.meta);
    const sid = strongsBookId(this.meta);
    this.studyPdfSha = (bid || sid) && blob ? blob.arrayBuffer().then(sha256).catch(() => null) : Promise.resolve(null);
    if (bid) {
      const visit = this.visit;
      Promise.all([loadSharedRefs(), this.studyPdfSha.then((sha) => loadBookVerses(bid, sha))]).then(([refsData, verseData]) => {
        if (!this.active || this.visit !== visit || !refsData || !verseData) return;
        this._xrefData = {
          refs: refsData.refs || {},
          display: refsData.display || {},
          attribution: refsData.attribution || 'OpenBible.info (CC BY)',
          verses: verseData.verses,
          byPage: verseData.byPage,
        };
      });
    }
    this.app.ui.syncLinkBack && this.app.ui.syncLinkBack();
  }

  closeLinks() {
    this.studyPdfSha = null;
    this._pageLinks = null;
    this._xrefData = null;
    this._linkHistory = [];
    this.clearLinkFlash();
    this.app.ui.hideXrefs && this.app.ui.hideXrefs();
    this.app.ui.syncLinkBack && this.app.ui.syncLinkBack();
  }

  warmVisibleLinks() {
    if (!this._pageLinks || !this.active) return;
    const { left, right } = this.spreadPages();
    if (left) this._pageLinks.warm(left);
    if (right) this._pageLinks.warm(right);
  }

  clearLinkFlash() {
    if (this._flashTimer) {
      clearTimeout(this._flashTimer);
      this._flashTimer = 0;
    }
    this._flashPending = null;
  }

  /** Find the Bible verse under (page, u, v) from the sidecar verse-map, if loaded. */
  verseAt(page, u, v) {
    const xd = this._xrefData;
    if (!xd) return null;
    const list = xd.byPage.get(page);
    if (!list || !list.length) return null;
    let best = null;
    let bestDist = Infinity;
    for (const item of list) {
      if (u < item.u0 - LINK_PAD_U || u > item.u1 + LINK_PAD_U || v < item.v0 - LINK_PAD_V || v > item.v1 + LINK_PAD_V) continue;
      const du = u < item.u0 ? item.u0 - u : u > item.u1 ? u - item.u1 : 0;
      const dv = v < item.v0 ? item.v0 - v : v > item.v1 ? v - item.v1 : 0;
      const d = du * du + dv * dv;
      if (d < bestDist) {
        bestDist = d;
        best = item;
      }
    }
    return best;
  }

  /** Handle a tap on a verse cross-reference or internal PDF link. Returns true if handled. */
  tapLink(x, y) {
    if (this.tool || !this.active) return false;
    const hit = this.hitPage(x, y);
    if (!hit) return false;

    // 1. If this Bible has cross-references for the tapped verse number, open the uncluttered popover
    const verse = this.verseAt(hit.page, hit.u, hit.v);
    if (verse && this._xrefData) {
      const targets = this._xrefData.refs[verse.osis];
      if (targets && targets.length) {
        const items = targets
          .map((ref) => {
            const start = startOsis(ref);
            const pos = this._xrefData.verses[start];
            return pos ? { ref, start, label: formatOsis(ref, this._xrefData.display), page: pos[0], v: pos[2] / 1000 } : null;
          })
          .filter(Boolean);
        if (items.length) {
          this.app.ui.showXrefs(
            {
              osis: verse.osis,
              label: formatOsis(verse.osis, this._xrefData.display),
              fromPage: hit.page,
              items,
              attribution: this._xrefData.attribution,
            },
            x,
            y,
          );
          return true;
        }
      }
    }

    // 2. Otherwise follow any internal PDF GoTo link annotation on the page (works in any PDF)
    const ann = this._pageLinks && this._pageLinks.hit(hit.page, hit.u, hit.v);
    if (ann && ann.dest && this.doc) {
      const visit = this.visit;
      resolveDest(this.doc, ann.dest).then((target) => {
        if (!this.active || this.visit !== visit || !target) return;
        this.jumpViaLink(target.page, target.v, hit.page, `p. ${hit.page}`);
      });
      return true;
    }

    return false;
  }

  /** Jump to a cross-reference target verse from the popover. */
  jumpToVerse(targetOsis, fromPage, fromLabel) {
    if (!this._xrefData || !this.active) return;
    const pos = this._xrefData.verses[startOsis(targetOsis)];
    if (!pos) return;
    this.app.ui.hideXrefs();
    this.jumpViaLink(pos[0], pos[2] / 1000, fromPage, fromLabel, pos);
  }

  /** Turn to targetPage with Folio's page-turn animation, flash the target area, and record Back history. */
  jumpViaLink(targetPage, targetV, fromPage, fromLabel, targetPos = null) {
    if (!this.active || !this.canTurn()) return;
    targetPage = clamp(targetPage, firstInside(this.d.from), this.d.pages);
    if (!this._linkHistory) this._linkHistory = [];
    this._linkHistory.push({ page: fromPage || this.pageHere(), label: fromLabel || `p. ${this.pageHere()}` });
    if (this._linkHistory.length > MAX_HISTORY) this._linkHistory.shift();
    this.app.ui.syncLinkBack && this.app.ui.syncLinkBack();

    this.goToPage(targetPage);
    if (targetV != null) {
      const y0 = targetPos ? Math.max(0.05, targetPos[2] / 1000 - 0.004) : Math.max(0.05, targetV - 0.008);
      const y1 = Math.min(0.95, y0 + 0.036);
      const x0 = targetPos ? Math.max(0.08, targetPos[1] / 1000 - 0.01) : 0.1;
      this.flashTarget(targetPage, { x0, x1: 0.9, y0, y1 });
    }
  }

  /** Briefly highlight the target verse/line on the destination page without altering user ink. */
  flashTarget(page, box) {
    this.clearLinkFlash();
    if (!this.ink) return;
    const show = () => {
      if (!this.active || !this.ink || this.picked) return;
      this.ink.setOver({ page, wash: [box] });
      this._flashTimer = setTimeout(() => {
        this._flashTimer = 0;
        if (this.ink && !this.picked && !this.lit) this.ink.setOver(null);
      }, FLASH_MS);
    };
    // Paint immediately and re-apply slightly after page-turn settles
    show();
  }

  /** Step back to the previous page/verse in link navigation history. */
  goBackLink() {
    if (!this._linkHistory || !this._linkHistory.length || !this.active) return;
    const prev = this._linkHistory.pop();
    this.app.ui.hideXrefs && this.app.ui.hideXrefs();
    this.app.ui.syncLinkBack && this.app.ui.syncLinkBack();
    this.clearLinkFlash();
    this.goToPage(prev.page);
  }

  lastLinkOrigin() {
    return this._linkHistory && this._linkHistory.length ? this._linkHistory[this._linkHistory.length - 1] : null;
  }
}
