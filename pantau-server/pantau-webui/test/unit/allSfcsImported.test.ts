// Every SFC in the dashboard is imported here, and the reason is coverage.
//
// jest instruments a file from its compiled form when a test imports it, and
// from its raw source when no test does. The raw source of an SFC is not JS, so
// istanbul cannot parse it: the run prints "Failed to collect coverage from
// .../X.vue", the file lands in the report at 0 of n, and the gate reads a file
// that was never measured as a file that measured zero. Four SFCs were in that
// state (SelectCategories, Buckets, Report, TopBucketData) while the other 64
// were fine, because those four were the only ones no test reached, not even
// transitively.
//
// Importing each one here means there is no such file: @vue/vue2-jest compiles
// it first, and whatever the figures then are, they are measured.
import fs from 'fs';
import path from 'path';

const SRC = path.resolve(__dirname, '../../src');

function sfcFiles(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const p = path.join(dir, entry.name);
    if (entry.isDirectory()) return sfcFiles(p);
    return entry.name.endsWith('.vue') ? [p] : [];
  });
}

describe('every SFC is imported by a test', () => {
  const files = sfcFiles(SRC).sort();

  it('finds the dashboard', () => {
    expect(files.length).toBeGreaterThan(60);
  });

  it('imports each of them, so none is instrumented from its raw source', () => {
    const failed: string[] = [];
    for (const file of files) {
      try {
        require(file);
      } catch (e) {
        failed.push(`${path.relative(SRC, file)}: ${(e as Error).message}`);
      }
    }
    expect(failed).toEqual([]);
  });
});
