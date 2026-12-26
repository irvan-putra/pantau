// Real-browser coverage for the webui.
//
// The jest suite measures the components against jsdom, which is right for the
// logic and stays the primary route. What jsdom cannot measure is what only a
// browser does: canvas and chart drawing, layout, and the extension paths. This
// serves the built webui, loads each view in headless Chrome over CDP, takes
// V8's precise coverage (../../../../tools/v8-coverage.cjs) and converts it back
// to the source files through the build's source maps, so the figures land on
// src/**/*.{vue,ts,js} rather than on bundle output.
//
// Usage: node test/browser/coverage.cjs [--out coverage-browser.json]
// Needs a built webui (npm run build) and a Chrome binary.
'use strict';

const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { collect } = require('../../../../tools/v8-coverage.cjs');
const v8toIstanbul = require('v8-to-istanbul');

const ROOT = path.join(__dirname, '..', '..');
const DIST = process.env.PANTAU_DIST || path.join(ROOT, 'dist');

// The views worth loading: each is a route the app renders without an
// ActivityWatch server behind it, because the API below answers for it.
const ROUTES = [
  ['/', 'home'],
  ['/#/activity', 'activity'],
  ['/#/timeline', 'timeline'],
  ['/#/settings', 'settings'],
  ['/#/trends', 'trends'],
  ['/#/alerts', 'alerts'],
];

// The smallest ActivityWatch API that lets the dashboard render: it asks for
// settings, server info and the bucket list on boot, and for events once a view
// is open.
function fakeApi(url) {
  const json = (body) => JSON.stringify(body);
  if (url === '/api/0/settings') {
    return json({});
  }
  if (url === '/api/0/info') {
    return json({
      hostname: 'coverage',
      version: '0.0.0',
      testing: true,
      device_id: 'coverage',
    });
  }
  if (url.startsWith('/api/0/buckets/')) {
    const rest = url.slice('/api/0/buckets/'.length);
    if (rest === '' || rest === '/') {
      return json({
        'aw-watcher-window_coverage': {
          id: 'aw-watcher-window_coverage',
          type: 'currentwindow',
          hostname: 'coverage',
          created: '2026-01-01T00:00:00Z',
          last_updated: '2026-01-01T00:00:00Z',
          client: 'coverage',
        },
        'aw-watcher-afk_coverage': {
          id: 'aw-watcher-afk_coverage',
          type: 'afkstatus',
          hostname: 'coverage',
          created: '2026-01-01T00:00:00Z',
          last_updated: '2026-01-01T00:00:00Z',
          client: 'coverage',
        },
      });
    }
    if (rest.endsWith('/events')) {
      return json([]);
    }
    return json(null);
  }
  if (url.startsWith('/api/0/')) {
    return json([]);
  }
  return null;
}

function serve(dist) {
  const server = http.createServer((req, res) => {
    const url = req.url.split('?')[0];
    const api = url.startsWith('/api/') ? fakeApi(url) : null;
    if (api !== null) {
      res.setHeader('content-type', 'application/json');
      return res.end(api);
    }
    let file = path.join(dist, url === '/' ? 'index.html' : url);
    if (!fs.existsSync(file) || fs.statSync(file).isDirectory()) {
      res.statusCode = 404;
      return res.end('not found');
    }
    const ext = path.extname(file);
    res.setHeader(
      'content-type',
      ext === '.js'
        ? 'text/javascript'
        : ext === '.map'
          ? 'application/json'
          : ext === '.css'
            ? 'text/css'
            : ext === '.png'
              ? 'image/png'
              : 'text/html'
    );
    res.end(fs.readFileSync(file));
  });
  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => resolve(server));
  });
}

// A script URL is a file in the build, and v8-to-istanbul reads the source map
// next to it, which is how the ranges come back as .vue/.ts sources.
function fileFor(url, dist, origin) {
  const parsed = new URL(url);
  if (parsed.origin !== origin) return null;
  const file = path.join(dist, parsed.pathname);
  return fs.existsSync(file) ? file : null;
}

async function main() {
  if (!fs.existsSync(path.join(DIST, 'index.html'))) {
    console.error(`browser coverage: no build at ${DIST}; run npm run build first`);
    return 2;
  }
  const outIndex = process.argv.indexOf('--out');
  const outFile = outIndex > -1 ? process.argv[outIndex + 1] : path.join(ROOT, 'coverage-browser.json');

  const server = await serve(DIST);
  const origin = `http://127.0.0.1:${server.address().port}`;
  const merged = {};
  const problems = [];
  try {
    for (const [route, name] of ROUTES) {
      const result = await collect({
        url: origin + route,
        settleMs: 3000,
        origin,
        setup: async ({ cdp, sessionId, sleep }) => {
          await sleep(1500);
          await cdp.send(
            'Runtime.evaluate',
            { expression: 'window.scrollTo(0, document.body.scrollHeight)' },
            sessionId
          );
          await sleep(1000);
        },
      });
      if (result.consoleErrors.length) {
        problems.push(`${name}: ${result.consoleErrors.slice(0, 3).join(' | ')}`);
      }
      for (const script of result.scripts) {
        const file = fileFor(script.url, DIST, origin);
        if (!file) continue;
        const source = fs.readFileSync(file, 'utf8');
        const converter = v8toIstanbul(file, 0, { source });
        await converter.load();
        converter.applyCoverage(script.functions);
        const istanbul = converter.toIstanbul();
        for (const [sourcePath, data] of Object.entries(istanbul)) {
          // The maps resolve to paths inside the build output; rewrite them to
          // the file on disk so they merge with the jest report instead of
          // sitting beside it as a second copy of the same file.
          // Only the app's own build output maps back to a file we gate: a
          // dependency's own src/ must not be mistaken for ours.
          const match = sourcePath.match(/\/js\/[^/]+\/(src\/.*)$/);
          const key = match ? path.join(ROOT, match[1]) : sourcePath;
          if (!merged[key]) merged[key] = data;
          else {
            // Take the best result per location across routes: a statement the
            // settings view never runs may still be run by the activity view.
            for (const counter of ['s', 'f', 'b']) {
              for (const id of Object.keys(data[counter] || {})) {
                const previous = merged[key][counter][id];
                const next = data[counter][id];
                merged[key][counter][id] =
                  counter === 'b'
                    ? next.map((count, i) => Math.max(count, (previous || [])[i] || 0))
                    : Math.max(previous || 0, next);
              }
            }
          }
        }
      }
    }
  } finally {
    server.close();
  }

  const sources = Object.keys(merged);
  // Only the app's own sources: the build's maps also resolve into
  // node_modules and the vue-loader runtime, and those are not ours to gate.
  const inSrc = sources.filter(
    (s) => s.includes('/src/') && !s.includes('/node_modules/')
  );
  const totals = { statements: [0, 0], functions: [0, 0], branches: [0, 0] };
  for (const file of inSrc) {
    const data = merged[file];
    for (const id of Object.keys(data.s)) {
      totals.statements[1] += 1;
      if (data.s[id] > 0) totals.statements[0] += 1;
    }
    for (const id of Object.keys(data.f)) {
      totals.functions[1] += 1;
      if (data.f[id] > 0) totals.functions[0] += 1;
    }
    for (const id of Object.keys(data.b || {})) {
      for (const count of data.b[id]) {
        totals.branches[1] += 1;
        if (count > 0) totals.branches[0] += 1;
      }
    }
  }

  // Write only the app's own sources: the merged report is what the gate reads,
  // and dependency sources resolved through the maps are not ours to gate.
  const own = {};
  for (const file of inSrc) own[file] = merged[file];
  fs.writeFileSync(outFile, JSON.stringify(own, null, 1));
  const pct = (a) => (a[1] ? ((100 * a[0]) / a[1]).toFixed(2) : '0.00');
  console.log(`browser coverage: ${inSrc.length} source files from ${sources.length} measured`);
  console.log(`  statements ${totals.statements[0]}/${totals.statements[1]}  ${pct(totals.statements)}%`);
  console.log(`  functions  ${totals.functions[0]}/${totals.functions[1]}  ${pct(totals.functions)}%`);
  console.log(`  branches   ${totals.branches[0]}/${totals.branches[1]}  ${pct(totals.branches)}%`);
  console.log(`  written to ${outFile}`);
  for (const problem of problems) console.log(`  page problem: ${problem}`);
  return 0;
}

main().then(
  (code) => {
    process.exitCode = code;
  },
  (err) => {
    console.error(`browser coverage failed: ${err.stack || err.message}`);
    process.exitCode = 1;
  }
);
