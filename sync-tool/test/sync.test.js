'use strict';
// Run: npm test  (node --test)
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const fsp = fs.promises;
const path = require('path');
const os = require('os');
const { buildPlan, applyPlan, globToRe } = require('../sync.js');

async function mkTree(root, files) {
  // files: [[relpath, content, mtime?]]
  for (const [rel, content, mtime] of files) {
    const p = path.join(root, rel);
    await fsp.mkdir(path.dirname(p), { recursive: true });
    await fsp.writeFile(p, content);
    if (mtime != null) { const d = new Date(mtime); await fsp.utimes(p, d, d); } // fs.utimes treats bare numbers as seconds — must pass a Date
  }
}
const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'synctest-'));

test('copy + mtime preserved + second run is a no-op', async () => {
  const src = tmp(), dst = tmp();
  const t = new Date('2025-01-01T12:00:00Z');
  await mkTree(src, [['a/b.txt', 'hello', t.getTime()]]);

  let plan = await buildPlan(src, dst, [], false);
  assert.equal(plan.copies.length, 1);
  assert.equal(await applyPlan(plan).then(r => r.length), 0);
  assert.equal((await fsp.stat(path.join(dst, 'a/b.txt'))).mtimeMs, t.getTime());

  plan = await buildPlan(src, dst, [], false);
  assert.equal(plan.copies.length, 0);
  assert.equal(plan.skipped, 1);
});

test('target newer than source → conflict, skipped, never deleted', async () => {
  const src = tmp(), dst = tmp();
  const oldT = new Date('2025-01-01T12:00:00Z').getTime();
  const newT = oldT + 60000;
  await mkTree(src, [['x.txt', 'old', oldT]]);
  await mkTree(dst, [['x.txt', 'edited on target', newT]]);

  const plan = await buildPlan(src, dst, [], true);
  assert.equal(plan.conflicts.length, 1);
  assert.equal(plan.copies.length, 0);
  assert.equal(plan.deletes.length, 0); // conflicts survive --delete
  assert.equal((await fsp.readFile(path.join(dst, 'x.txt'), 'utf8')), 'edited on target');
});

test('source newer or size differs → copied', async () => {
  const src = tmp(), dst = tmp();
  const t1 = new Date('2025-01-01T12:00:00Z').getTime();
  const t2 = t1 + 60000;
  await mkTree(src, [['n.txt', 'newer', t2], ['s.txt', 'longer content', t1]]);
  await mkTree(dst, [['n.txt', 'older', t1], ['s.txt', 'short', t1]]);

  const plan = await buildPlan(src, dst, [], false);
  assert.deepEqual(plan.copies.map(c => c.rel).sort(), ['n.txt', 's.txt']);
});

test('mtime within tolerance → treated as same (FAT/exFAT USB)', async () => {
  const src = tmp(), dst = tmp();
  const t = new Date('2025-01-01T12:00:00Z').getTime();
  await mkTree(src, [['f.txt', 'same', t]]);
  await mkTree(dst, [['f.txt', 'same', t + 1500]]); // < 2s skew
  const plan = await buildPlan(src, dst, [], false);
  assert.equal(plan.skipped, 1);
  assert.equal(plan.copies.length, 0);
});

test('--delete removes stale target files, keeps the rest', async () => {
  const src = tmp(), dst = tmp();
  const t = new Date('2025-01-01T12:00:00Z').getTime();
  await mkTree(src, [['keep.txt', 'k', t]]);
  await mkTree(dst, [['keep.txt', 'k', t], ['stale/gone.txt', 'g', t]]);

  const plan = await buildPlan(src, dst, [], false); // no --delete: nothing removed
  assert.equal(plan.deletes.length, 0);
  assert.ok(fs.existsSync(path.join(dst, 'stale/gone.txt')));

  const plan2 = await buildPlan(src, dst, [], true); // --delete
  assert.deepEqual(plan2.deletes.map(d => d.rel), ['stale/gone.txt']);
  assert.equal(await applyPlan(plan2).then(r => r.length), 0);
  assert.ok(!fs.existsSync(path.join(dst, 'stale/gone.txt')));
  assert.ok(fs.existsSync(path.join(dst, 'keep.txt')));
});

test('exclusions: junk defaults and config globs', async () => {
  const src = tmp(), dst = tmp();
  await mkTree(src, [['ok.txt', 'x'], ['~$lock.docx', 'x'], ['Thumbs.db', 'x'], ['a/scratch.tmp', 'x']]);
  const plan = await buildPlan(src, dst, [globToRe('*.tmp')], false);
  assert.deepEqual(plan.copies.map(c => c.rel), ['ok.txt']);
});
