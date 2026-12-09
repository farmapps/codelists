// Copies the lexicons and records of this repository into public/, so the editor can run
// without a PDS (data source "bundled") and has the lexicons as a fallback.
//
//   node scripts/dev-data.mjs [--fertilizer-records <dir>]
//
// --fertilizer-records replaces the fertilizer records with those in <dir>.
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const out = resolve(root, 'editor/public');
const args = process.argv.slice(2);
const recordsArg = args.indexOf('--fertilizer-records');

const lexDir = join(out, 'lexicons');
const recDir = join(out, 'dev-records');
rmSync(lexDir, { recursive: true, force: true });
rmSync(recDir, { recursive: true, force: true });
mkdirSync(lexDir, { recursive: true });
mkdirSync(recDir, { recursive: true });

// Lexicons, flat by NSID: public/lexicons/<nsid>.json
const lexSrc = join(root, 'lexicons/nl/agroconnect/codelist');
let lexCount = 0;
for (const f of readdirSync(lexSrc).filter((f) => f.endsWith('.json'))) {
  const doc = JSON.parse(readFileSync(join(lexSrc, f), 'utf8'));
  writeFileSync(join(lexDir, `${doc.id}.json`), JSON.stringify(doc));
  lexCount++;
}

// Records, one file per collection in the listRecords shape: public/dev-records/<nsid>.json
const recSrc = join(root, 'records');
const overlay = (list) =>
  list === 'fertilizer' && recordsArg >= 0 && existsSync(args[recordsArg + 1]) ? [resolve(args[recordsArg + 1])] : [];
const index = {};
for (const list of readdirSync(recSrc)) {
  const byKey = new Map();
  for (const dir of [join(recSrc, list), ...overlay(list)]) {
    for (const f of readdirSync(dir).filter((f) => f.endsWith('.json'))) {
      const value = JSON.parse(readFileSync(join(dir, f), 'utf8'));
      byKey.set(f.slice(0, -5), { collection: value.$type, rkey: f.slice(0, -5), cid: '', value });
    }
  }
  const records = [...byKey.values()];
  if (!records.length) continue;
  const nsid = records[0].collection;
  writeFileSync(join(recDir, `${nsid}.json`), JSON.stringify({ records }));
  index[nsid] = records.length;
}
writeFileSync(join(recDir, 'index.json'), JSON.stringify(index));
console.log(`${lexCount} lexicons, ${Object.keys(index).length} collections, ` +
  `${index['nl.agroconnect.codelist.fertilizer'] ?? 0} fertilizers`);
