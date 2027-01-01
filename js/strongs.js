// Generic Strong's sidecar & STEPBible lexicon lookup for Folio Reader (#16, #28).
// Loads per-Bible-book sidecar chunks and the trimmed STEPBible lexicon lazily on demand.
// Supports English (BSB), Hebrew RTL (OSHB, TAHOT), and Greek LTR (BYZ, TAGNT).

import { fold, plain } from './text.js';
import { realPage } from './leaves.js';
import { readVerifiedJSON } from './links.js';

const STRONGS_BOOK_BY_TITLE = new Map([
  ['the holy bible (bsb)', 'bsb'],
  ['westminster leningrad codex', 'oshb'],
  ['תנ״ך — כתר לנינגרד', 'oshb'],
  ['stepbible hebrew old testament (tahot)', 'tahot'],
  ['byzantine greek new testament (robinson–pierpont)', 'byz'],
  ['byzantine greek new testament (robinson-pierpont)', 'byz'],
  ['stepbible greek new testament (tagnt)', 'tagnt'],
]);

const STRONGS_BOOK_BY_FILE = [
  ['holy-bible-bsb', 'bsb'],
  ['hebrew-ot-wlc', 'oshb'],
  ['hebrew-ot-tahot', 'tahot'],
  ['greek-nt-byz', 'byz'],
  ['greek-nt-tagnt', 'tagnt'],
];

const SCRIPT_BY_BOOK = {
  bsb: 'Latn',
  oshb: 'Hebr',
  tahot: 'Hebr',
  byz: 'Grek',
  tagnt: 'Grek',
};

const WORD_RE = /[A-Za-z]+(?:'[A-Za-z]+)?/g;
const GREEK_RE = /[\u0370-\u03ff]+/g;
const HEBREW_RE = /[\u05d0-\u05ea]+/g;
const HEBREW_PREFIX_RE = /^[בוכלמהש]{1,3}$/;

let lexiconPromise = null;
const indexCache = new Map(); // bookId -> Promise<indexJson>
const chunkCache = new Map(); // "bookId/file/sha" -> Promise<chunkJson>

function normTitle(t) {
  return (t || '').trim().toLowerCase();
}

export function strongsBookId(meta) {
  if (!meta) return null;
  const byTitle = STRONGS_BOOK_BY_TITLE.get(normTitle(meta.title));
  if (byTitle) return byTitle;
  const fn = (meta.fileName || '').toLowerCase();
  for (const [needle, id] of STRONGS_BOOK_BY_FILE) {
    if (fn.includes(needle)) return id;
  }
  return null;
}

export function normWord(w, script = 'Latn') {
  if (script === 'Grek') {
    const f = fold(w || '').f;
    const m = f.match(/[\u0370-\u03ff]+/);
    return m ? m[0] : '';
  }
  if (script === 'Hebr') {
    const f = fold(w || '').f;
    const m = f.match(/[\u05d0-\u05ea]+/);
    return m ? m[0] : '';
  }
  return (w || '')
    .replace(/[\u2018\u2019]/g, "'")
    .trim()
    .toLowerCase()
    .replace(/^[^a-z]+|[^a-z]+$/g, '');
}

function tokenizeEnglish(str) {
  const clean = (str || '').replace(/[\u2018\u2019]/g, "'");
  const out = [];
  WORD_RE.lastIndex = 0;
  let m;
  while ((m = WORD_RE.exec(clean))) {
    const nw = normWord(m[0], 'Latn');
    if (nw) out.push(nw);
  }
  return out;
}

function tokenizeGreek(str) {
  const f = fold(str || '').f;
  const out = [];
  GREEK_RE.lastIndex = 0;
  let m;
  while ((m = GREEK_RE.exec(f))) {
    if (m[0]) out.push(m[0]);
  }
  return out;
}

/**
 * Reconstruct logical RTL Hebrew consonants for slice [a, b) of a pdf.js page text object.
 * Chrome's PDF output stores Hebrew glyphs in visual LTR order; sorting characters by
 * descending x-coordinate restores exact logical right-to-left spelling.
 */
function logicalHebrewSlice(t, a, b) {
  if (!t || !t.str) return '';
  if (!t.xs || !t.xe) return normWord(t.str.slice(a, b), 'Hebr');
  const chars = [];
  for (let k = a; k < b; k++) {
    const f = fold(t.str[k]).f;
    if (f && /^[\u05d0-\u05ea]+$/.test(f)) {
      const x = (t.xs[k] + t.xe[k]) / 2;
      chars.push({ ch: f, x, k });
    }
  }
  if (!chars.length) return '';
  chars.sort((u, v) => v.x - u.x || u.k - v.k);
  return chars.map((u) => u.ch).join('');
}

/**
 * Tokenize a Hebrew pdf.js page into logical RTL words in true reading order
 * (top-to-bottom lines, right-to-left within each RTL line), also returning the
 * index of the picked range [pickA, pickB) in that list.
 */
function tokenizeHebrewPage(t, pickA, pickB) {
  const words = [];
  let pickIndex = -1;
  const lines = Array.isArray(t.lines) && t.lines.length
    ? t.lines
    : [{ a: 0, b: t.str.length, left: true }];

  for (const line of lines) {
    const lineWords = [];
    let i = line.a;
    while (i < line.b) {
      while (i < line.b && !/[\u0591-\u05f4]/.test(t.str[i])) i++;
      if (i >= line.b) break;
      const start = i;
      while (i < line.b && /[\u0591-\u05c7\u05d0-\u05ea\u2060]/.test(t.str[i])) i++;
      const end = i;
      const w = logicalHebrewSlice(t, start, end);
      if (w) {
        const isPicked = start < pickB && end > pickA;
        lineWords.push({ w, isPicked });
      }
    }
    if (line.left) lineWords.reverse();
    for (const item of lineWords) {
      if (item.isPicked && pickIndex < 0) pickIndex = words.length;
      words.push(item.w);
    }
  }
  return { words, pickIndex };
}

function loadLexicon() {
  if (!lexiconPromise) {
    lexiconPromise = fetch('./library/strongs/lexicon.json')
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null);
  }
  return lexiconPromise;
}

function loadIndex(bookId, expectedSha = null) {
  const key = expectedSha ? `${bookId}/${expectedSha}` : bookId;
  if (!indexCache.has(key)) {
    indexCache.set(
      key,
      (expectedSha
        ? readVerifiedJSON(`./library/strongs/${bookId}/index.json`, expectedSha)
        : fetch(`./library/strongs/${bookId}/index.json`).then((r) => (r.ok ? r.json() : null)))
        .catch(() => null),
    );
  }
  return indexCache.get(key);
}

/**
 * Pick the sidecar directory built for the exact stored PDF (#27).
 * The index names the current edition by pdfSha256. Earlier published editions that readers
 * kept (copies with marks, bookmarks or reading progress were never replaced) are listed in
 * `editions`: either the same layout under another hash (links added later), or an older
 * layout with its own sidecar directory. Any other PDF gets no Strong's data.
 */
async function loadEditionIndex(bookId, pdfSha) {
  const indexData = await loadIndex(bookId);
  if (!indexData || !pdfSha) return null;
  if (indexData.pdfSha256 === pdfSha) return { dir: bookId, indexData };
  const edition = Array.isArray(indexData.editions) ? indexData.editions.find((e) => e && e.pdfSha256 === pdfSha) : null;
  if (!edition || typeof edition.dir !== 'string' || !/^[a-z0-9-]+$/.test(edition.dir)) return null;
  if (edition.dir === bookId) return { dir: bookId, indexData };
  const alt = await loadIndex(edition.dir, edition.indexSha256);
  return alt && Array.isArray(alt.chunks) ? { dir: edition.dir, indexData: alt } : null;
}

function loadChunk(bookId, file, expectedSha) {
  if (!expectedSha) return Promise.resolve(null);
  const key = `${bookId}/${file}/${expectedSha}`;
  if (!chunkCache.has(key)) {
    chunkCache.set(
      key,
      readVerifiedJSON(`./library/strongs/${bookId}/${file}`, expectedSha)
        .catch(() => null),
    );
  }
  return chunkCache.get(key);
}

function findChunkForPage(indexData, page) {
  if (!indexData || !Array.isArray(indexData.chunks)) return null;
  for (const c of indexData.chunks) {
    if (page >= c.firstPage && page <= c.lastPage) return c;
  }
  return null;
}

function pickBestSidecarMatch(sideMatches, pageTokensLen, occBefore, totalOcc, relPos) {
  if (!sideMatches.length) return null;
  if (sideMatches.length === 1) return sideMatches[0].code || null;
  if (totalOcc === sideMatches.length && occBefore >= 0 && occBefore < sideMatches.length) {
    return sideMatches[occBefore].code || null;
  }
  let best = sideMatches[0];
  let bestDist = Infinity;
  for (const m of sideMatches) {
    const sRel = m.i / pageTokensLen;
    const dist = Math.abs(sRel - relPos);
    if (dist < bestDist) {
      bestDist = dist;
      best = m;
    }
  }
  return best.code || null;
}

/**
 * Match a picked word on a pdf.js page against the page's ordered sidecar token list.
 * Tolerates extra words in running headers or section headings by comparing occurrence
 * index and relative position on the page. For Hebrew, also tolerates proclitic prefixes
 * split by Chrome's PDF text layout (e.g. "ראשית" matching "בראשית:H7225").
 */
function matchSidecarToken(pageTokens, nw, script, picked) {
  if (!nw || !Array.isArray(pageTokens) || !pageTokens.length) return null;

  const sideMatches = [];
  for (let i = 0; i < pageTokens.length; i++) {
    const tok = pageTokens[i];
    const colon = tok.indexOf(':');
    const w = colon >= 0 ? tok.slice(0, colon) : tok;
    if (w === nw) sideMatches.push({ i, code: colon >= 0 ? tok.slice(colon + 1) : '' });
  }

  // Hebrew prefix fallback: if Chrome split a proclitic prefix (e.g. בְּ + רֵאשִׁית),
  // match sidecar tokens consisting of a 1-3 letter Hebrew prefix + nw.
  if (!sideMatches.length && script === 'Hebr' && nw.length >= 2) {
    for (let i = 0; i < pageTokens.length; i++) {
      const tok = pageTokens[i];
      const colon = tok.indexOf(':');
      const w = colon >= 0 ? tok.slice(0, colon) : tok;
      if (w.length > nw.length && w.endsWith(nw)) {
        const pref = w.slice(0, w.length - nw.length);
        if (HEBREW_PREFIX_RE.test(pref)) {
          sideMatches.push({ i, code: colon >= 0 ? tok.slice(colon + 1) : '' });
        }
      }
    }
  }

  if (!sideMatches.length) return null;
  if (sideMatches.length === 1) return sideMatches[0].code || null;

  if (script === 'Hebr') {
    const { words, pickIndex } = tokenizeHebrewPage(picked.t, picked.a, picked.b);
    let occBefore = 0;
    let totalOcc = 0;
    for (let idx = 0; idx < words.length; idx++) {
      if (words[idx] === nw) {
        if (idx < pickIndex) occBefore++;
        totalOcc++;
      }
    }
    const relPos = words.length > 0 && pickIndex >= 0 ? pickIndex / words.length : 0;
    return pickBestSidecarMatch(sideMatches, pageTokens.length, occBefore, totalOcc, relPos);
  }

  const tokenize = script === 'Grek' ? tokenizeGreek : tokenizeEnglish;
  const beforeWords = tokenize(picked.t.str.slice(0, picked.a));
  const fullWords = tokenize(picked.t.str);
  let occBefore = 0;
  for (const w of beforeWords) if (w === nw) occBefore++;
  let totalOcc = 0;
  for (const w of fullWords) if (w === nw) totalOcc++;
  const relPos = fullWords.length > 0 ? beforeWords.length / fullWords.length : 0;
  return pickBestSidecarMatch(sideMatches, pageTokens.length, occBefore, totalOcc, relPos);
}

function buildAttribution(indexData, lexData) {
  const src = (indexData && (indexData.shortAttribution || indexData.attribution)) || '';
  const lex = 'STEPBible Lexicon (CC BY 4.0)';
  if (!src) return (lexData && lexData.attribution) || lex;
  if (src.includes('STEPBible')) return `${src} · Lexicon (CC BY 4.0)`;
  return `${src} · ${lex}`;
}

/**
 * Look up Strong's + STEPBible lexicon info for the currently picked word in Reader.
 * Returns { word, code, lemma, translit, gloss, def, attribution } or null.
 */
export async function lookupPickedWord(meta, picked, pdfShaPromise) {
  const bookId = strongsBookId(meta);
  if (!bookId || !picked || !picked.t) return null;

  const pdfSha = await pdfShaPromise;
  const edition = pdfSha ? await loadEditionIndex(bookId, pdfSha) : null;
  if (!edition) return null;
  const { dir, indexData } = edition;

  const script = indexData.script || SCRIPT_BY_BOOK[bookId] || 'Latn';
  const rawSelected = plain(picked.t.str.slice(picked.a, picked.b)).trim();
  let word = '';
  let displayWord = rawSelected;

  if (script === 'Hebr') {
    word = logicalHebrewSlice(picked.t, picked.a, picked.b);
    if (!word) return null;
    displayWord = word;
  } else if (script === 'Grek') {
    const words = tokenizeGreek(rawSelected);
    if (!words.length || words.length > 2) return null;
    word = words[0];
  } else {
    const words = tokenizeEnglish(rawSelected);
    if (!words.length || words.length > 2) return null;
    word = words[0];
  }

  const lexData = await loadLexicon();
  if (!lexData || !lexData.entries) return null;

  const pdfPage = realPage(meta, picked.page);
  const chunkMeta = findChunkForPage(indexData, pdfPage);
  if (!chunkMeta) return null;

  const chunk = await loadChunk(dir, chunkMeta.file, chunkMeta.sha256);
  if (!chunk || !chunk.pages) return null;

  const pageTokens = chunk.pages[String(pdfPage)];
  if (!pageTokens) return null;

  const code = matchSidecarToken(pageTokens, word, script, picked);
  if (!code) return null;

  const entry = lexData.entries[code];
  if (!entry) return null;

  return {
    word: displayWord,
    code,
    lemma: entry[0] || '',
    translit: entry[1] || '',
    gloss: entry[2] || '',
    def: entry[3] || '',
    attribution: buildAttribution(indexData, lexData),
  };
}
