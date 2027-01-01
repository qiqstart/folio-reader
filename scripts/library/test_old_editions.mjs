// Run: node --experimental-vm-modules --test scripts/library/test_old_editions.mjs
// Earlier published BSB/WEB editions kept by readers (#27) get the study data built for their exact PDF.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { execFileSync } from 'node:child_process';
import { test } from 'node:test';
import { Links } from '../../js/links.js';
import { lookupPickedWord } from '../../js/strongs.js';

const root = new URL('../../', import.meta.url);
const read = (path) => readFile(new URL(path, root));
const sha = (buf) => createHash('sha256').update(buf).digest('hex');

// SHA-256 of every BSB and WEB starter PDF published in this repository's history.
const BSB = {
  current: '9763c6bf02de1852b1b89dd67a7f6cfd3e1a20e36bcbb145d61f3366c2fcf0d5',
  layoutNoLinks: '711ea56eb59932e5d680994db738d1e8f938344aad9dc435f0c42fc32e86fc0b',
  preLayout: '4251c706c838bd31ecdf3bc6900867aab5a22b3112a62676f413fd80c3910864',
  preLayoutLinks: 'f31a5df92196d8ab35e233942d3902bf0db206aab7fff0b703a17baa837c1898',
};
const WEB = {
  current: '3a007231c691582155dfbb811c35ab611c7a921b3e9bcad29a748c9435412c31',
  layoutNoLinks: '2180e33d4d56d2da3d0e6d37b71f653553424838a5fff83c5cbdfe33b6d437d7',
  preLayout: '8478e1d59b05e88039e0995c7e95f20a7f992dbd9bf64f71b67b417385a5a752',
  preLayoutLinks: '735ad445a4e5952d939ab1f366bd59dac6148a94650ac2670a7f368384c9b089',
};

const fetched = [];
async function withFetch(fn) {
  const prev = global.fetch;
  fetched.length = 0;
  global.fetch = async (url) => {
    fetched.push(url);
    try { return new Response(await read(url.replace(/^\.\//, ''))); } catch { return new Response('missing', { status: 404 }); }
  };
  try { return await fn(); } finally { global.fetch = prev; }
}

const bsbMeta = { title: 'The Holy Bible (BSB)', fileName: 'The Holy Bible (BSB).pdf' };
const created = { t: { str: 'In the beginning God created' }, a: 21, b: 28, page: 3 };

test('committed edition lists match the shipped PDFs and sidecar bytes', async () => {
  assert.equal(sha(await read('starter/holy-bible-bsb.pdf')), BSB.current);
  assert.equal(sha(await read('starter/holy-bible-web.pdf')), WEB.current);
  const idx = JSON.parse(await read('library/strongs/bsb/index.json'));
  assert.equal(idx.pdfSha256, BSB.current);
  assert.deepEqual(idx.editions.map((e) => e.pdfSha256).sort(), [BSB.layoutNoLinks, BSB.preLayout, BSB.preLayoutLinks].sort());
  for (const e of idx.editions) {
    if (e.dir !== 'bsb') assert.equal(sha(await read(`library/strongs/${e.dir}/index.json`)), e.indexSha256);
  }
  const old = JSON.parse(await read('library/strongs/bsb-pre-layout/index.json'));
  assert.equal(old.pdfSha256, BSB.preLayout);
  assert.equal(old.chunks.length, 66);
  for (const c of old.chunks) assert.equal(sha(await read(`library/strongs/bsb-pre-layout/${c.file}`)), c.sha256);
  for (const [book, ids] of [['bsb', BSB], ['web', WEB]]) {
    const ed = JSON.parse(await read(`library/xrefs/${book}-edition.json`));
    assert.equal(ed.pdfSha256, ids.current);
    assert.deepEqual(ed.editions.map((e) => e.pdfSha256).sort(), [ids.layoutNoLinks, ids.preLayout, ids.preLayoutLinks].sort());
    for (const e of ed.editions) assert.equal(sha(await read(`library/xrefs/${e.verses}`)), e.versesSha256);
  }
});

test("Strong's resolves on every published BSB edition and refuses unknown PDFs", async () => {
  await withFetch(async () => {
    for (const [name, id] of Object.entries(BSB)) {
      const info = await lookupPickedWord(bsbMeta, created, Promise.resolve(id));
      assert.equal(info?.code, 'H1254', `created on ${name}`);
    }
    const oldDir = fetched.filter((u) => u.includes('/strongs/bsb-pre-layout/'));
    assert.ok(oldDir.some((u) => u.endsWith('bsb-pre-layout/index.json')));
    assert.ok(oldDir.some((u) => u.endsWith('bsb-pre-layout/Gen.json')));
    assert.equal(await lookupPickedWord(bsbMeta, created, Promise.resolve(sha(Buffer.from('some other pdf')))), null);
    assert.equal(await lookupPickedWord(bsbMeta, created, Promise.resolve(null)), null);
    assert.equal(await lookupPickedWord({ ...bsbMeta, turned: 3769 }, created, Promise.resolve(BSB.preLayout)), null);
  });
});

function reader(meta) {
  const r = new Links();
  Object.assign(r, {
    meta, active: true, visit: 1, d: { from: 1, pages: 3769 },
    spreadPages: () => ({}), canTurn: () => true,
    pageHere: () => 3, goToPage: (page) => { r.arrived = page; },
    app: { ui: { showXrefs: (card) => { r.card = card; }, hideXrefs: () => {} } },
  });
  return r;
}
const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// Historical starter PDFs, read from git history when it is available (full clone).
function historical(commit, path) {
  try { return execFileSync('git', ['show', `${commit}:${path}`], { cwd: new URL('.', root), maxBuffer: 64 << 20, stdio: ['ignore', 'pipe', 'ignore'] }); }
  catch { return null; }
}

test('cross-references load the verse map of every published BSB and WEB edition', async (t) => {
  const history = {
    bsb: { layoutNoLinks: historical('877c724', 'starter/holy-bible-bsb.pdf'), preLayout: historical('0105da8', 'starter/holy-bible-bsb.pdf'), preLayoutLinks: historical('9635c5a', 'starter/holy-bible-bsb.pdf') },
    web: { layoutNoLinks: historical('877c724', 'starter/holy-bible-web.pdf'), preLayout: historical('30dd274', 'starter/holy-bible-web.pdf'), preLayoutLinks: historical('9635c5a', 'starter/holy-bible-web.pdf') },
  };
  await withFetch(async () => {
    for (const [book, meta, oldFile] of [
      ['bsb', bsbMeta, 'bsb-pre-layout-verses.json'],
      ['web', { title: 'The Holy Bible (WEB)', fileName: 'The Holy Bible (WEB).pdf' }, 'web-pre-layout-verses.json'],
    ]) {
      const copies = { current: await read(`starter/holy-bible-${book}.pdf`), ...history[book] };
      for (const [name, bytes] of Object.entries(copies)) {
        if (!bytes) { t.diagnostic(`git history for ${book} ${name} unavailable; skipped`); continue; }
        fetched.length = 0;
        const r = reader(meta);
        r.openLinks({ numPages: 3769 }, new Blob([bytes]));
        for (let i = 0; i < 150 && !r._xrefData; i++) await delay(20);
        assert.ok(r._xrefData?.verses['Gen.1.5'], `${meta.title} ${name} verse map loaded`);
        assert.equal(fetched.some((u) => u.endsWith(oldFile)), name.startsWith('preLayout'), `${meta.title} ${name} map choice`);
        if (name === 'preLayout' && book === 'bsb') {
          const [page, u0, v0, u1, v1] = r._xrefData.verses['Gen.1.5'];
          r.hitPage = () => ({ page, u: (u0 + u1) / 2000, v: (v0 + v1) / 2000 });
          assert.equal(r.tapLink(0, 0), true);
          assert.equal(r.card.osis, 'Gen.1.5');
        }
        r.closeLinks();
      }
      const r = reader(meta);
      r.openLinks({ numPages: 3769 }, new Blob(['not a published edition']));
      await delay(300);
      assert.equal(r._xrefData, null, `${meta.title} unknown edition fails closed`);
      r.closeLinks();
    }
  });
});
