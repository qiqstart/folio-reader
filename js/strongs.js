// Generic Strong's sidecar & STEPBible lexicon lookup for Folio Reader (#16).
// Loads per-Bible-book sidecar chunks and the trimmed STEPBible lexicon lazily on demand.
// Designed generically so Hebrew/Greek PDFs (TAHOT, TAGNT, OSHB, BYZ) can plug in later
// by adding their book id to STRONGS_BOOK_BY_TITLE and emitting library/strongs/<id>/.

import { plain } from './text.js';
import { readVerifiedJSON } from './links.js';

const STRONGS_BOOK_BY_TITLE = new Map([
  ['the holy bible (bsb)', 'bsb'],
]);

const WORD_RE = /[A-Za-z]+(?:'[A-Za-z]+)?/g;

let lexiconPromise = null;
const indexCache = new Map(); // bookId -> Promise<indexJson>
const chunkCache = new Map(); // "bookId/file" -> Promise<chunkJson>

function normTitle(t) {
  return (t || '').trim().toLowerCase();
}

export function strongsBookId(meta) {
  if (!meta || meta.turned) return null;
  const byTitle = STRONGS_BOOK_BY_TITLE.get(normTitle(meta.title));
  if (byTitle) return byTitle;
  const fn = (meta.fileName || '').toLowerCase();
  if (fn.includes('holy-bible-bsb')) return 'bsb';
  return null;
}

export function normWord(w) {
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
    const nw = normWord(m[0]);
    if (nw) out.push(nw);
  }
  return out;
}

function loadLexicon() {
  if (!lexiconPromise) {
    lexiconPromise = fetch('./library/strongs/lexicon.json')
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null);
  }
  return lexiconPromise;
}

function loadIndex(bookId) {
  if (!indexCache.has(bookId)) {
    indexCache.set(
      bookId,
      fetch(`./library/strongs/${bookId}/index.json`)
        .then((r) => (r.ok ? r.json() : null))
        .catch(() => null),
    );
  }
  return indexCache.get(bookId);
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

/**
 * Match a picked word on a pdf.js page against the page's ordered sidecar token list.
 * Tolerates extra words in running headers or section headings by comparing occurrence
 * index and relative position on the page.
 */
function matchSidecarToken(pageTokens, pickedWord, beforeText, fullText) {
  const nw = normWord(pickedWord);
  if (!nw || !Array.isArray(pageTokens) || !pageTokens.length) return null;

  const sideMatches = [];
  for (let i = 0; i < pageTokens.length; i++) {
    const tok = pageTokens[i];
    const colon = tok.indexOf(':');
    const w = colon >= 0 ? tok.slice(0, colon) : tok;
    if (w === nw) sideMatches.push({ i, code: colon >= 0 ? tok.slice(colon + 1) : '' });
  }
  if (!sideMatches.length) return null;
  if (sideMatches.length === 1) return sideMatches[0].code || null;

  const beforeWords = tokenizeEnglish(beforeText);
  const fullWords = tokenizeEnglish(fullText);
  let occBefore = 0;
  for (const w of beforeWords) if (w === nw) occBefore++;
  let totalOcc = 0;
  for (const w of fullWords) if (w === nw) totalOcc++;

  // If the word occurs the exact same number of times in pdf.js text and sidecar, use exact occurrence index
  if (totalOcc === sideMatches.length && occBefore < sideMatches.length) {
    return sideMatches[occBefore].code || null;
  }

  // Otherwise pick the sidecar occurrence closest in relative page position
  const rel = fullWords.length > 0 ? beforeWords.length / fullWords.length : 0;
  let best = sideMatches[0];
  let bestDist = Infinity;
  for (const m of sideMatches) {
    const sRel = m.i / pageTokens.length;
    const dist = Math.abs(sRel - rel);
    if (dist < bestDist) {
      bestDist = dist;
      best = m;
    }
  }
  return best.code || null;
}

/**
 * Look up Strong's + STEPBible lexicon info for the currently picked word in Reader.
 * Returns { word, code, lemma, translit, gloss, def, attribution } or null.
 */
export async function lookupPickedWord(meta, picked, pdfShaPromise) {
  const bookId = strongsBookId(meta);
  if (!bookId || !picked || !picked.t) return null;

  const rawSelected = plain(picked.t.str.slice(picked.a, picked.b)).trim();
  // Only look up single-word selections (or first word if a short phrase with punctuation)
  const words = tokenizeEnglish(rawSelected);
  if (!words.length || words.length > 2) return null;
  const word = words[0];

  const [indexData, pdfSha] = await Promise.all([loadIndex(bookId), pdfShaPromise]);
  if (!pdfSha || !indexData || indexData.pdfSha256 !== pdfSha) return null;
  const lexData = await loadLexicon();
  if (!lexData || !lexData.entries) return null;

  const chunkMeta = findChunkForPage(indexData, picked.page);
  if (!chunkMeta) return null;

  const chunk = await loadChunk(bookId, chunkMeta.file, chunkMeta.sha256);
  if (!chunk || !chunk.pages) return null;

  const pageTokens = chunk.pages[String(picked.page)];
  if (!pageTokens) return null;

  const code = matchSidecarToken(pageTokens, word, picked.t.str.slice(0, picked.a), picked.t.str);
  if (!code) return null;

  const entry = lexData.entries[code];
  if (!entry) return null;

  return {
    word: rawSelected,
    code,
    lemma: entry[0] || '',
    translit: entry[1] || '',
    gloss: entry[2] || '',
    def: entry[3] || '',
    attribution: lexData.attribution || 'STEPBible Brief Lexicons (CC BY 4.0)',
  };
}
