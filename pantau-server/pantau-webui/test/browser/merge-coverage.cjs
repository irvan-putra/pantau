// Merges the jest (jsdom) istanbul report with the real-browser report into one
// summary the gate reads, in the shape jest's json-summary reporter writes.
//
// A location counts as covered when either run covered it: the two runs reach
// different code, and the question the gate asks is whether every line is
// reached by something, not by which runner.
//
// Usage: node test/browser/merge-coverage.cjs <jest-final.json> <browser.json> <out-summary.json>
'use strict';

const fs = require('node:fs');

function read(file) {
  return fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, 'utf8')) : {};
}

function mergeFile(into, data) {
  for (const counter of ['s', 'f']) {
    into[counter] = into[counter] || {};
    for (const [id, count] of Object.entries(data[counter] || {})) {
      into[counter][id] = Math.max(into[counter][id] || 0, count);
    }
  }
  into.b = into.b || {};
  for (const [id, counts] of Object.entries(data.b || {})) {
    const mine = into.b[id] || [];
    into.b[id] = counts.map((count, i) => Math.max(count, mine[i] || 0));
  }
  // Keep whichever side has the maps: a file measured by both keeps its shape.
  into.statementMap = into.statementMap || data.statementMap || {};
  into.fnMap = into.fnMap || data.fnMap || {};
  into.branchMap = into.branchMap || data.branchMap || {};
}

// Lines come from the statements' start lines, which is how a line is reached:
// a line with no covered statement on it was never executed.
function summarize(data) {
  const statements = Object.values(data.s || {});
  const functions = Object.values(data.f || {});
  const branches = Object.values(data.b || {}).flat();
  const lineHits = new Map();
  for (const [id, statement] of Object.entries(data.statementMap || {})) {
    const line = statement?.start?.line;
    if (line === undefined) continue;
    const hit = data.s?.[id] || 0;
    lineHits.set(line, Math.max(lineHits.get(line) || 0, hit));
  }
  const lines = [...lineHits.values()];
  const count = (counts) => ({
    covered: counts.filter((c) => c > 0).length,
    total: counts.length,
    pct: counts.length ? (100 * counts.filter((c) => c > 0).length) / counts.length : 100,
  });
  return {
    statements: count(statements),
    branches: count(branches),
    functions: count(functions),
    lines: count(lines),
  };
}

const [jestFile, browserFile, outFile] = process.argv.slice(2);
if (!jestFile || !browserFile || !outFile) {
  console.error('usage: merge-coverage.cjs <jest-final.json> <browser.json> <out-summary.json>');
  process.exit(2);
}
const jestData = read(jestFile);
const browserData = read(browserFile);

const merged = {};
for (const [file, data] of Object.entries(jestData)) {
  if (file === 'total') continue;
  merged[file] = {};
  mergeFile(merged[file], data);
}
for (const [file, data] of Object.entries(browserData)) {
  if (file === 'total') continue;
  merged[file] = merged[file] || {};
  mergeFile(merged[file], data);
}

// A half that contributed no files is not half a measurement: it is no measurement of the code it
// was there to cover, and merging it writes a report whose figures look like a real drop
// (pantau, 1 January 2027 - "jest 121 files, browser 0 files" was written and the gate then failed
// the run by 13 points against a browser that had never started). So the merge refuses, and it names
// the half that is missing.
const halves = [
  ['jest', Object.keys(jestData).length - (jestData.total ? 1 : 0)],
  ['browser', Object.keys(browserData).length],
];
const missing = halves.filter(([, files]) => files === 0).map(([name]) => name);
if (missing.length > 0) {
  console.error(
    `merged coverage: refusing to write ${outFile} - the ${missing.join(' and ')} half contributed no files, ` +
      `so this is not a measurement of the code that half covers`
  );
  for (const [name, files] of halves) console.error(`  ${name}: ${files} files`);
  process.exit(1);
}

const document = {};
const totals = {
  statements: { covered: 0, total: 0 },
  branches: { covered: 0, total: 0 },
  functions: { covered: 0, total: 0 },
  lines: { covered: 0, total: 0 },
};
for (const [file, data] of Object.entries(merged)) {
  const summary = summarize(data);
  document[file] = summary;
  for (const measure of Object.keys(totals)) {
    totals[measure].covered += summary[measure].covered;
    totals[measure].total += summary[measure].total;
  }
}
for (const measure of Object.keys(totals)) {
  totals[measure].pct = totals[measure].total
    ? (100 * totals[measure].covered) / totals[measure].total
    : 100;
}
document.total = totals;
fs.writeFileSync(outFile, JSON.stringify(document, null, 1));

console.log(
  `merged coverage: ${Object.keys(merged).length} files, ` +
    `statements ${totals.statements.covered}/${totals.statements.total} ` +
    `(${totals.statements.pct.toFixed(2)}%), ` +
    `branches ${totals.branches.covered}/${totals.branches.total} ` +
    `(${totals.branches.pct.toFixed(2)}%), ` +
    `functions ${totals.functions.covered}/${totals.functions.total} ` +
    `(${totals.functions.pct.toFixed(2)}%)`
);
console.log(
  `  jest ${Object.keys(jestData).length - (jestData.total ? 1 : 0)} files, ` +
    `browser ${Object.keys(browserData).length} files -> ${outFile}`
);
