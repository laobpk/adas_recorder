// Browser check for the per-side corridor acceptance page (draw one boundary).
const { chromium } = require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const fs = require('fs');
const path = require('path');

const STORE = 'C:/Users/17998/Documents/deepseek-harness/adasrecorder/adas-recorder/reports/20261104_phone_eval/corridor-v2/lane-check.json';
// This script clicks real verdicts, so it restores the reviewer's file afterwards.
const backup = fs.existsSync(STORE) ? fs.readFileSync(STORE, 'utf8') : null;
const restore = () => { if (backup === null) { try { fs.unlinkSync(STORE); } catch (e) {} } else fs.writeFileSync(STORE, backup, 'utf8'); };

(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1280, height: 1000 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('http://127.0.0.1:8765/lane-check.html');
  await page.waitForFunction(() => document.querySelectorAll('#frames button').length === 20);
  await page.waitForFunction(() => document.querySelector('#status').textContent.includes('/ 20'));

  await page.click('.side[data-side="left"] button[data-act="ok"]');
  await page.click('.side[data-side="right"] button[data-act="draw"]');
  const box = await page.locator('#lane-canvas').boundingBox();
  await page.mouse.click(box.x + box.width * 0.55, box.y + box.height * 0.62);
  await page.mouse.click(box.x + box.width * 0.62, box.y + box.height * 0.80);
  await page.waitForFunction(() => document.querySelector('#status').textContent.includes('已完成 1 / 20'));
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(__dirname, 'lane-check-draw.png'), fullPage: true });

  const listing = await page.request.get('http://127.0.0.1:8765/api/lane-check?run=corridor-v2');
  const data = await listing.json();
  const judged = data.frames.find((f) => f.left && f.right);
  if (!judged) throw Error('no judged frame');
  if (judged.right.verdict !== 'drawn' || judged.right.points.length !== 2) throw Error('drawn right not stored');
  if (judged.left.verdict !== 'ok') throw Error('left ok not stored');
  if (errors.length) throw Error(errors.join());

  const report = {frames: data.frames.length, judged: data.judged, id: judged.id,
                   left: judged.left.verdict, right: judged.right.verdict,
                   points: judged.right.points, pageErrors: errors};
  fs.writeFileSync(path.join(__dirname, 'lane-check-draw.json'), JSON.stringify(report, null, 2), 'utf8');
  console.log(JSON.stringify(report, null, 1));
  await browser.close();
  restore();
})().catch((error) => { console.error('FAILED', error); restore(); process.exit(1); });
