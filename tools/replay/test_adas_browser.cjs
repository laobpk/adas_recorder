/* Run against the local replay service with the Nov 6 and Nov 4 sessions. */
const { chromium } = require(process.env.ADAS_PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');

const base = process.argv[2] || 'http://127.0.0.1:8765';
const firstSession = '20261106_073531';
const secondSession = '20261104_073801';

async function seek(page, time) {
  await page.locator('video').evaluate((video, target) => { video.currentTime = target; }, time);
}

function requestAt(time) {
  return request => {
    const url = new URL(request.url());
    return url.pathname === '/api/adas/frame' && Number(url.searchParams.get('time')) === time;
  };
}

async function checkDelayedResponses(browser) {
  const page = await browser.newPage();
  await page.addInitScript(id => localStorage.setItem('adasSession', id), firstSession);
  let releaseOld, releaseNext;
  const old = new Promise(resolve => { releaseOld = resolve; });
  const next = new Promise(resolve => { releaseNext = resolve; });
  await page.route('**/api/adas/frame?**', async route => {
    const query = new URL(route.request().url()).searchParams;
    const session = query.get('session');
    const time = Number(query.get('time'));
    if (session === firstSession && time === 210) await old;
    if (session === firstSession && time === 211) await next;
    if (session === firstSession && time === 212) {
      await route.fulfill({ status: 500, body: '{}' });
      return;
    }
    try {
      await route.fulfill({
        json: {
          session, time, computeMs: 1,
          vehicles: [{ label: session, score: 1, box: [.1, .1, .4, .4] }],
        },
      });
    } catch (error) {
      // An invalidated fetch may already have closed its route.
      if (!route.request().failure()) throw error;
    }
  });

  try {
    await page.goto(base + '/adas/');
    await page.waitForFunction(() => current !== null);
    let sent = page.waitForRequest(requestAt(210));
    await seek(page, 210);
    await sent;
    sent = page.waitForRequest(requestAt(211));
    await seek(page, 211);
    await sent;
    assert.equal(await page.evaluate(() => current), null);
    releaseOld();
    await page.waitForFunction(() => !video.seeking && video.currentTime === 211);
    const rendered = await page.evaluate(() => ({
      overlay: current,
      boxDrawn: ctx.getImageData(Math.round(canvas.width * .25), Math.round(canvas.height * .4), 1, 1).data[3] > 0,
    }));
    assert.equal(rendered.overlay, null);
    assert.equal(rendered.boxDrawn, false);
    releaseNext();
    await page.waitForFunction(() => current?.time === 211);
    await seek(page, 212);
    await page.waitForFunction(() => status.textContent.includes('HTTP 500'));
    assert.equal(await page.evaluate(() => current), null);
    await page.locator('#session').selectOption(secondSession);
    await page.waitForFunction(id => current?.session === id, secondSession);
    await page.locator('#toggle').click();
    assert.equal(await page.evaluate(() => current), null);
    await page.locator('#toggle').click();
    await page.waitForFunction(id => current?.session === id, secondSession);
    console.log('Delayed seek, cleared canvas, HTTP error, session change and toggle passed.');
  } finally {
    releaseOld();
    releaseNext();
    await page.close();
  }
}

async function checkStablePlayback(browser, interval, responseDelay) {
  const page = await browser.newPage();
  await page.addInitScript(id => localStorage.setItem('adasSession', id), firstSession);
  let stall = false;
  let release;
  const blocked = new Promise(resolve => { release = resolve; });
  await page.route('**/api/adas/frame?**', async route => {
    const query = new URL(route.request().url()).searchParams;
    if (stall) await blocked;
    else await new Promise(resolve => setTimeout(resolve, responseDelay));
    if (page.isClosed()) return;
    await route.fulfill({json:{
      session: query.get('session'), time: Number(query.get('time')), computeMs: responseDelay,
      vehicles: [{label:'vehicle',score:.8,box:[.30,.48,.45,.63]}],
    }}).catch(() => {});
  });
  try {
    await page.goto(base + '/adas/');
    await page.locator('#rate').selectOption(interval);
    await page.waitForFunction(() => current !== null);
    const result = await page.evaluate(async () => {
      video.muted = true;
      await video.play();
      const start = video.currentTime;
      return new Promise(resolve => {
        let missing = 0;
        let previousResultVisible = false;
        const sources = new Set();
        function observe() {
          if (current === null) {
            missing++;
          } else {
            sources.add(current.time);
            if (status.textContent.startsWith('上次分析')) previousResultVisible = true;
          }
          if (video.currentTime - start >= 2.7) {
            resolve({missing, previousResultVisible, sources: sources.size});
          } else {
            requestAnimationFrame(observe);
          }
        }
        requestAnimationFrame(observe);
      });
    });
    assert.equal(result.missing, 0, 'Overlay disappeared between responses');
    assert.ok(result.sources >= 3, 'Playback did not receive enough fresh responses');
    assert.ok(result.previousResultVisible, 'Held results must be identified');
    if (interval === '1') {
      stall = true;
      await page.waitForFunction(() => current === null && status.textContent.includes('等待当前画面分析'));
      const alpha = await page.evaluate(() =>
        ctx.getImageData(Math.round(canvas.width*.37), Math.round(canvas.height*.63),1,1).data[3]);
      assert.equal(alpha, 0);
    }
    console.log(`Stable playback at ${1/Number(interval)} Hz with ${responseDelay} ms delay passed.`);
  } finally {
    release();
    await page.close();
  }
}

async function checkRealLimitSigns(browser) {
  const page = await browser.newPage();
  await page.addInitScript(id => localStorage.setItem('adasSession', id), firstSession);
  try {
    await page.goto(base + '/adas/');
    await page.waitForFunction(() => video.readyState >= 2);
    for (const [time, values] of [[500, [40, 60]], [1099, [20, 120]]]) {
      await seek(page, time);
      await page.waitForFunction(target => Math.abs((current?.time ?? -100) - target) < 0.1, time);
      const result = await page.evaluate(() => ({
        evidence: current.limitEvidence,
        text: document.getElementById('limit-info').textContent,
      }));
      assert.deepEqual(result.evidence.candidates.map(item => item.value).sort((a, b) => a - b), values);
      assert.equal(result.evidence.applicableLimit, null);
      assert.match(result.text, /本车道适用限速：未知/);
      console.log(time, result.text);
    }
  } finally {
    await page.close();
  }
}


async function checkConeSupplement(browser) {
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.addInitScript(id => localStorage.setItem('adasSession', id), firstSession);
  const cropToggle = page.locator('#cone-crop');
  try {
    await page.goto(base + '/adas/');
    await page.waitForFunction(() => current !== null);
    assert.equal(await cropToggle.isChecked(), false);
    assert.equal(await page.evaluate(() => 'coneSupplement' in current), false);
    await seek(page, 1743.448);
    await page.waitForFunction(() => Math.abs((current?.time ?? -1)-1743.448)<.09);
    const baseline = await page.evaluate(() => current.cones);
    await cropToggle.check();
    await page.waitForFunction(() => coneObservation?.boxes.length > 0);
    const enabled = await page.evaluate(() => ({
      baseline: current.cones, boxes: coneObservation.boxes, text: coneCropInfo.textContent,
    }));
    assert.deepEqual(enabled.baseline, baseline);
    assert.equal(enabled.boxes.every(box => box.consecutive === false), true);
    assert.match(enabled.text, /补检候选 [1-9]/);

    const observed = await page.evaluate(() => {
      const box = {box:[.5,.5,.6,.6],score:.8};
      const first = observeConeCrop(null,'A',10,[box]);
      return {
        same: observeConeCrop(first,'A',10,[box]).boxes[0].consecutive,
        next: observeConeCrop(first,'A',10.2,[box]).boxes[0].consecutive,
        longGap: observeConeCrop(first,'A',10.5,[box]).boxes[0].consecutive,
        reverse: observeConeCrop(first,'A',9.8,[box]).boxes[0].consecutive,
        newSession: observeConeCrop(first,'B',10.2,[box]).boxes[0].consecutive,
        absent: observeConeCrop(first,'A',10.2,[]).boxes.length,
      };
    });
    assert.deepEqual(observed,{same:false,next:true,longGap:false,reverse:false,newSession:false,absent:0});

    await seek(page, 1743.65);
    await page.waitForFunction(() => Math.abs((coneObservation?.sourceTime ?? -1)-1743.65)<.09);
    assert.equal(await page.evaluate(() => coneObservation.boxes.some(box=>box.consecutive)), false);
    await cropToggle.uncheck();
    await page.waitForFunction(() => current !== null && !('coneSupplement' in current));
    assert.equal(await page.evaluate(() => coneObservation), null);
    assert.equal(await page.locator('#cone-crop-info').isVisible(), false);
    assert.deepEqual(errors,[]);
    console.log('Cone supplement: real-video opt-in and opt-out, seek reset, and continuity checks passed.');
  } finally {
    await page.close();
  }
}

(async () => {
  const executablePath = process.env.ADAS_CHROMIUM_PATH;
  const browser = await chromium.launch(executablePath ? { executablePath } : {});
  try {
    await checkDelayedResponses(browser);
    await checkStablePlayback(browser, '1', 180);
    await checkStablePlayback(browser, '0.2', 650);
    await checkRealLimitSigns(browser);
    await checkConeSupplement(browser);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
