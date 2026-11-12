// End-to-end save check for the phone annotation set (one empty draft sample).
const { chromium } = require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const fs = require('fs');
const path = require('path');

(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless: true,
  });
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('http://127.0.0.1:8765/annotate.html?set=phone-v1');
  await page.waitForFunction(() => document.querySelectorAll('#samples option').length === 30);
  await page.waitForFunction(() => !document.querySelector('#editor').disabled);
  await page.fill('#reviewer', 'save-check');
  await page.click('#save');
  await page.waitForFunction(() => {
    const text = document.querySelector('#message').textContent;
    return text.includes('已保存') || text.includes('失败') || text.includes('校验');
  }, null, { timeout: 10000 });
  const message = (await page.locator('#message').textContent()).trim();
  const report = { message, pageErrors: errors, passed: message.includes('已保存') };
  fs.writeFileSync(path.join(__dirname, 'save-check.json'), JSON.stringify(report, null, 2), 'utf8');
  console.log(JSON.stringify(report, null, 1));
  await browser.close();
  if (!report.passed) process.exit(1);
})().catch((error) => { console.error('FAILED', error); process.exit(1); });
