#!/usr/bin/env node
// sync.js — push-only file sync, mtime+size compare, no state.
// Usage: node sync.js <config.yaml> [--delete] [--yes] [--dry-run]
// chisle: no delta transfer, no rename detection — file-level copy only, fine for RPG-scale data.

'use strict';

const fs = require('fs');
const fsp = fs.promises;
const path = require('path');
const readline = require('readline');

const IS_WIN = process.platform === 'win32';
// chisle: ±2s tolerance absorbs FAT/exFAT 2s mtime resolution; not DST-shift-proof.
const MTIME_TOL_MS = 2000;

const DEFAULT_IGNORES = ['Thumbs.db', 'desktop.ini', '.DS_Store', '~$*'];

function mapSource(p) {
  // "/WORK/foo" → "C:\WORK\foo" on Windows; unchanged elsewhere. Drive letters pass through.
  if (IS_WIN && /^\/(?!\/)/.test(p)) return path.win32.normalize('C:' + p);
  return path.normalize(p);
}

function mapTarget(p) {
  if (IS_WIN) {
    if (p.startsWith('//')) return path.win32.normalize(p.replace(/\//g, '\\')); // "//srv/share" → "\\srv\share"
    return path.win32.normalize(p); // "d:\" stays
  }
  return path.normalize(p);
}

function globToRe(glob) {
  let re = '';
  for (let i = 0; i < glob.length; i++) {
    const c = glob[i];
    if (c === '*') {
      if (glob[i + 1] === '*') { re += '.*'; i++; }
      else re += '[^/\\\\]*';
    } else if (c === '?') re += '[^/\\\\]';
    else re += c.replace(/[.+^${}()|[\]\\]/g, '\\$&');
  }
  return new RegExp('^' + re + '$', 'i');
}

async function walk(dir, excludeRes, out = [], rel = '') {
  let entries;
  try {
    entries = await fsp.readdir(dir, { withFileTypes: true });
  } catch (e) {
    throw new Error(`cannot read ${dir}: ${e.message}`);
  }
  for (const ent of entries) {
    const relPath = rel ? rel + '/' + ent.name : ent.name;
    const isExcluded =
      DEFAULT_IGNORES.some(g => globToRe(g).test(ent.name)) ||
      excludeRes.some(re => re.test(relPath) || re.test(ent.name));
    if (isExcluded) continue;
    const abs = path.join(dir, ent.name);
    if (ent.isDirectory()) await walk(abs, excludeRes, out, relPath);
    else if (ent.isFile()) {
      const st = await fsp.stat(abs);
      out.push({ rel: relPath, mtime: st.mtimeMs, size: st.size });
    }
  }
  return out;
}

// Build the plan for one source → one target dir.
async function buildPlan(srcDir, dstDir, excludeRes, withDelete) {
  const srcFiles = await walk(srcDir, excludeRes);
  const plan = { copies: [], deletes: [], conflicts: [], skipped: 0 };
  const srcByRel = new Map(srcFiles.map(f => [f.rel, f]));

  let dstFiles = [];
  try {
    await fsp.access(dstDir);
    dstFiles = await walk(dstDir, excludeRes);
  } catch {
    /* target dir absent → everything is new */
  }
  const dstByRel = new Map(dstFiles.map(f => [f.rel, f]));

  for (const f of srcFiles) {
    const dst = dstByRel.get(f.rel);
    if (!dst || dst.size !== f.size || Math.abs(dst.mtime - f.mtime) > MTIME_TOL_MS) {
      if (dst && dst.mtime > f.mtime + MTIME_TOL_MS) {
        plan.conflicts.push({ rel: f.rel, srcMtime: f.mtime, dstMtime: dst.mtime });
      } else {
        plan.copies.push({ rel: f.rel, src: path.join(srcDir, f.rel), dst: path.join(dstDir, f.rel), size: f.size, mtime: f.mtime });
      }
    } else plan.skipped++;
  }

  if (withDelete) {
    for (const f of dstFiles) {
      if (!srcByRel.has(f.rel) && !plan.conflicts.some(c => c.rel === f.rel)) {
        plan.deletes.push({ rel: f.rel, dst: path.join(dstDir, f.rel) });
      }
    }
  }
  return plan;
}

async function applyPlan(plan) {
  const errors = [];
  for (const c of plan.copies) {
    try {
      await fsp.mkdir(path.dirname(c.dst), { recursive: true });
      await fsp.copyFile(c.src, c.dst);
      await fsp.utimes(c.dst, new Date(c.mtime), new Date(c.mtime)); // preserve mtime so next run sees "same"
    } catch (e) { errors.push(`${c.rel}: ${e.message}`); }
  }
  for (const d of plan.deletes) {
    try { await fsp.unlink(d.dst); } catch (e) { errors.push(`${d.rel}: ${e.message}`); }
  }
  return errors;
}

function loadConfig(file) {
  let yaml;
  try { yaml = require('js-yaml'); }
  catch {
    console.error('missing dependency: run  npm install  (installs js-yaml)');
    process.exit(2);
  }
  const cfg = yaml.load(fs.readFileSync(file, 'utf8'));
  if (!cfg || !Array.isArray(cfg.sources) || cfg.sources.length === 0)
    throw new Error('config needs a non-empty "sources:" list');
  if (!Array.isArray(cfg.targets) || cfg.targets.length === 0)
    throw new Error('config needs a non-empty "targets:" list');
  return cfg;
}

function fmtMB(bytes) { return (bytes / 1048576).toFixed(1) + ' MB'; }

async function confirm(msg) {
  const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
  const answer = await new Promise(res => rl.question(msg, res));
  rl.close();
  return /^y(es)?$/i.test(answer.trim());
}

async function main() {
  const [configFile, ...flags] = process.argv.slice(2);
  if (!configFile) {
    console.error('usage: node sync.js <config.yaml> [--delete] [--yes] [--dry-run]');
    process.exit(2);
  }
  const withDelete = flags.includes('--delete');
  const yes = flags.includes('--yes');
  const dryRun = flags.includes('--dry-run');

  const cfg = loadConfig(configFile);
  const excludeRes = (cfg.exclude || []).map(globToRe);
  const sources = cfg.sources.map(mapSource);
  const targets = cfg.targets.map(mapTarget);
  let failed = false;

  for (const target of targets) {
    console.log(`\n=== target: ${target} ===`);
    for (const src of sources) {
      const name = path.basename(src.replace(/[\\/]+$/, ''));
      const dst = path.join(target, name);
      let plan;
      try {
        plan = await buildPlan(src, dst, excludeRes, withDelete);
      } catch (e) {
        console.error(`ERROR source ${src}: ${e.message}`);
        failed = true;
        continue;
      }
      const mb = fmtMB(plan.copies.reduce((s, c) => s + c.size, 0));
      console.log(`${src} → ${dst}`);
      console.log(`  copy: ${plan.copies.length} (${mb})   delete: ${plan.deletes.length}   conflict: ${plan.conflicts.length}   same: ${plan.skipped}`);
      for (const c of plan.conflicts)
        console.log(`  CONFLICT (target newer, skipped): ${c.rel}  src=${new Date(c.srcMtime).toISOString()}  dst=${new Date(c.dstMtime).toISOString()}`);
      for (const d of plan.deletes.slice(0, 20))
        console.log(`  DELETE: ${d.rel}`);
      if (plan.deletes.length > 20) console.log(`  …and ${plan.deletes.length - 20} more`);

      if (plan.copies.length + plan.deletes.length === 0) { console.log('  up to date'); continue; }
      if (dryRun) { console.log('  (dry-run: nothing written)'); continue; }
      if (!yes) {
        const ok = await confirm('  Proceed? [y/N] ');
        if (!ok) { console.log('  skipped by user'); continue; }
      }
      const errors = await applyPlan(plan);
      for (const e of errors) console.error(`  FAILED ${e}`);
      if (errors.length) failed = true;
      else console.log('  done');
    }
  }
  if (failed) process.exitCode = 1;
}

if (require.main === module) main().catch(e => { console.error(e.message); process.exit(1); });

module.exports = { mapSource, mapTarget, globToRe, walk, buildPlan, applyPlan, loadConfig, MTIME_TOL_MS };
