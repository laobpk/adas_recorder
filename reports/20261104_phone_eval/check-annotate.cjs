// Verify both annotation sets load in the browser: default vehicle-v1 and phone-v1.
const { chromium } = require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const fs = require('fs');
const path = require('path');

const BASE = 'http://127.0.0.1:8765';

(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const images = [];
  page.on('response', (r) => { if (r.url().includes('/annotation-image/')) images.push([r.status(), r.url()]); });

  await page.goto(`${BASE}/annotate.html`);
  await page.waitForFunction(() => document.querySelectorAll('#samples option').length > 0);
  await page.waitForFunction(() => document.querySelector('#message').textContent.includes('已确认') || document.querySelector('#message').textContent.includes('待复核'));
  const legacy = await page.evaluate(() => ({
    options: document.querySelectorAll('#samples option').length,
    progress: document.querySelector('#progress').textContent,
    canvas: [document.querySelector('#board').width, document.querySelector('#board').height],
    first: document.querySelector('#samples option').textContent,
  }));

  await page.goto(`${BASE}/annotate.html?set=phone-v1`);
  await page.waitForFunction(() => document.querySelectorAll('#samples option').length > 0);
  const phone = await page.evaluate(() => ({
    title: document.title,
    options: document.querySelectorAll('#samples option').length,
    progress: document.querySelector('#progress').textContent,
    canvas: [document.querySelector('#board').width, document.querySelector('#board').height],
    first: document.querySelector('#samples option').textContent,
    exportHref: document.querySelector('header a[href*="/api/annotations"]').getAttribute('href'),
    reviewer: document.querySelector('#reviewer').value,
    message: document.querySelector('#message').textContent,
  }));
  if (phone.options !== 30) throw Error(`phone options ${phone.options}`);
  if (!phone.progress.startsWith('0 / 30')) throw Error(`progress ${phone.progress}`);
  if (phone.canvas[0] !== 1280 || phone.canvas[1] !== 720) throw Error(`canvas ${phone.canvas}`);
  if (!phone.exportHref.includes('set=phone-v1')) throw Error(`export ${phone.exportHref}`);
  if (legacy.options !== 12) throw Error(`legacy options ${legacy.options}`);

  // Select the construction frame and confirm the image really swapped.
  const options = await page.locator('#samples option').evaluateAll((nodes) => nodes.map((n) => ({ value: n.value, text: n.textContent })));
  const construction = options.find((o) => o.text.startsWith('1103am-06'));
  if (!construction) throw Error('construction sample missing');
  await page.selectOption('#samples', construction.value);
  await page.waitForFunction((id) => document.querySelector('#frame').textContent.includes('20261103_073507'), construction.value);
  await page.waitForTimeout(800);
  await page.screenshot({ path: path.join(__dirname, 'annotate-phone-v1.png'), fullPage: true });

  const loaded = images.filter(([status]) => status === 200).length;
  if (!loaded) throw Error('no annotation image loaded');
  if (errors.length) throw Error(errors.join());
  const report = { legacy, phone, imageResponses: images, pageErrors: errors };
  fs.writeFileSync(path.join(__dirname, 'annotate-check.json'), JSON.stringify(report, null, 2), 'utf8');
  console.log(JSON.stringify(report, null, 1));
  await browser.close();
})().catch((error) => { console.error('FAILED', error); process.exit(1); });
