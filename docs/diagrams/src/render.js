// Re-draws the README diagrams from the HTML files in this folder.
// Run from the repo root: node docs/diagrams/src/render.js
const path = require('path');
const { chromium } = require('playwright');
(async () => {
  const out = path.join(__dirname, '..');
  const b = await chromium.launch();
  const p = await b.newPage({ deviceScaleFactor: 2 });
  for (const name of ['architecture', 'test-workflow']) {
    await p.goto('file://' + path.join(__dirname, name + '.html'));
    await p.locator('#d').screenshot({ path: path.join(out, name + '.png') });
  }
  await b.close();
})();
