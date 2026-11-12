const { chromium } = require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const path = require('path');

(async () => {
  const browser = await chromium.launch({executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1050}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto('http://127.0.0.1:8765/');
    const candidate = 'a6caad0a-d43c-4adc-b7c8-9d4dbf01b8ad';
    await page.waitForFunction(id => [...document.querySelector('#pred-history').options].some(o => o.value === id), candidate);
    await page.selectOption('#pred-history', '');
    await page.selectOption('#pred-history', candidate);
    const label = await page.locator('#pred-history option:checked').textContent();
    if (!label.includes('BGR车辆局部补充')) throw new Error('Candidate label missing');
    for (const second of [1800.1, 1815.1, 1829.1]) {
      await page.evaluate(t => {document.querySelector('#video').currentTime = t;}, second);
      await page.waitForFunction(() => {const v=document.querySelector('#video');return !v.seeking && v.readyState >= 2 && document.querySelector('#pred-frame').textContent.includes('个目标');});
      await page.screenshot({path: path.resolve('adas-recorder/reports/20261021_new_night_bgr/ui-'+Math.floor(second)+'.png'), fullPage: false});
      const colored = await page.locator('#perception-overlay').evaluate(canvas => {
        const p=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
        let count=0; for(let i=3;i<p.length;i+=4) if(p[i]) count++; return count;
      });
      if (!colored) throw new Error('Empty prediction overlay');
      console.log(JSON.stringify({time: second, coloredPixels: colored, status: await page.locator('#pred-frame').textContent()}));
    }
    await page.selectOption('#pred-history', '201a3cef-b9ce-41b5-8ad3-82d8a6b88a2f');
    await page.waitForFunction(() => document.querySelector('#pred-frame').textContent.includes('个目标'));
    if(errors.length) throw new Error(errors.join('\n'));
    console.log('PASS: candidate label, three nonblank overlays, baseline switching, no page errors');
  } finally {await browser.close();}
})().catch(error => {console.error(error);process.exitCode=1;});
