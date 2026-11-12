// Browser check for the corridor acceptance page.
const { chromium } = require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const fs = require('fs');
const path = require('path');

(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1280, height: 1000 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('http://127.0.0.1:8765/lane-check.html');
  await page.waitForFunction(() => document.querySelector('#status').textContent.includes('/ 20'));
  await page.waitForFunction(() => document.querySelectorAll('#frames button').length === 20);
  const canvas = await page.locator('#lane-canvas').evaluate((c) => ({ width: c.width, height: c.height }));
  if (canvas.width !== 1280 || canvas.height !== 720) throw Error(`canvas ${JSON.stringify(canvas)}`);

  await page.screenshot({ path: path.join(__dirname, 'lane-check.png'), fullPage: true });
  await page.click('.verdicts button[data-verdict="correct"]');
  await page.waitForFunction(() => document.querySelector('#status').textContent.includes('已判 1 / 20'));
  const listing = await page.request.get('http://127.0.0.1:8765/api/lane-check?run=corridor-v2');
  const data = await listing.json();
  if (data.judged !== 1) throw Error(`judged ${data.judged}`);
  const first = data.frames.find((f) => f.verdict);
  if (!first || first.verdict !== 'correct') throw Error('verdict not stored');
  if (errors.length) throw Error(errors.join());

  const report = { canvas, frames: data.frames.length, judged: data.judged, storedId: first.id,
                   verdict: first.verdict, pageErrors: errors };
  fs.writeFileSync(path.join(__dirname, 'lane-check-result.json'), JSON.stringify(report, null, 2), 'utf8');
  console.log(JSON.stringify(report, null, 1));
  await browser.close();
})().catch((error) => { console.error('FAILED', error); process.exit(1); });
