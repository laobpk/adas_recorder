// Browser check for the construction cone fixture: real clip + real model boxes.
const { chromium } = require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const fs = require('fs');
const path = require('path');

const BASE = 'http://127.0.0.1:8767';
const ID = 'fixture_construction_2204';
const OUT = path.join(__dirname, 'checks');

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({
    executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1100, height: 900 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));

  const response = await page.request.get(`${BASE}/api/sessions/${ID}`);
  if (response.status() !== 200) throw Error(`session HTTP ${response.status()}`);
  const data = await response.json();
  const cone = data.coneQuality;
  if (cone.status !== 'sampled') throw Error(`cone status ${cone.status}`);
  if (cone.frames.length !== 5) throw Error(`cone frames ${cone.frames.length}`);
  if (!data.hasVideo) throw Error('fixture has no video');
  if (Math.abs(data.duration - 15.933) > 0.05) throw Error(`duration ${data.duration}`);

  await page.goto(`${BASE}/`);
  await page.evaluate((id) => selectSession(id), ID);
  await page.locator('#video').evaluate((v) => new Promise((resolve) => {
    if (v.readyState >= 2) resolve();
    else v.addEventListener('loadeddata', resolve, { once: true });
  }));
  const meta = await page.locator('#video').evaluate((v) => ({
    duration: v.duration,
    width: v.videoWidth,
    height: v.videoHeight,
  }));
  if (meta.duration < 15.5 || meta.width !== 1280 || meta.height !== 720) throw Error(`video ${JSON.stringify(meta)}`);

  const panel = await page.evaluate(() => {
    const section = document.querySelector('#phone-cones');
    if (!section) return null;
    const previous = section.previousElementSibling;
    return {
      heading: section.querySelector('h2').textContent,
      afterQuality: previous && previous.contains(document.querySelector('#phone-quality-summary')),
      summary: section.querySelector('#cone-summary').textContent,
    };
  });
  if (!panel || !panel.afterQuality) throw Error('cone panel not mounted after quality section');
  if (!panel.summary.includes('已记录实验样本') || !panel.summary.includes('有效采样 5')) throw Error(`summary ${panel.summary}`);

  await page.check('#cone-enable');
  const samples = [];
  for (let index = 0; index < cone.frames.length; index++) {
    const frame = cone.frames[index];
    const seek = frame.completed + 0.3;
    await page.locator('#video').evaluate((v, t) => { v.currentTime = t; }, seek);
    await page.waitForFunction(() => document.querySelector('#cone-snapshot').hidden);
    await page.waitForFunction(() => !document.querySelector('#cone-inspect').disabled);
    const label = await page.locator('#cone-current').textContent();
    await page.click('#cone-inspect');
    await page.waitForFunction(() => !document.querySelector('#cone-snapshot').hidden);
    const result = await page.locator('#cone-snapshot').evaluate((canvas, boxes) => {
      const ctx = canvas.getContext('2d');
      const probes = [];
      for (const [x1, y1, x2, y2] of boxes) {
        const x = Math.round(x1 * canvas.width);
        const y = Math.round(((y1 + y2) / 2) * canvas.height);
        let best = null;
        // The 2 px stroke is centred on the box edge, so scan a small window.
        for (let dx = -2; dx <= 2; dx++) {
          for (let dy = -2; dy <= 2; dy++) {
            const px = x + dx;
            const py = y + dy;
            if (px < 0 || py < 0 || px >= canvas.width || py >= canvas.height) continue;
            const [r, g, b] = ctx.getImageData(px, py, 1, 1).data;
            const score = r - b;
            if (!best || score > best.score) best = { x: px, y: py, r, g, b, score };
          }
        }
        probes.push(best);
      }
      return { width: canvas.width, height: canvas.height, probes, note: document.querySelector('#cone-note').textContent };
    }, frame.boxes.map((b) => b.slice(0, 4)));
    if (result.width !== 1280 || result.height !== 720) throw Error(`canvas ${result.width}x${result.height}`);
    const drawn = result.probes.filter((p) => p.r > 140 && p.g < 0.85 * p.r && p.b < 0.75 * p.r).length;
    if (drawn !== result.probes.length) throw Error(`sample ${index}: orange outline ${drawn}/${result.probes.length} ${JSON.stringify(result.probes)}`);
    if (!result.note.includes('固定源帧')) throw Error(`sample ${index}: note ${result.note}`);
    const file = path.join(OUT, `canvas-${index}.png`);
    await page.locator('#cone-snapshot').screenshot({ path: file });
    samples.push({
      index,
      source: frame.source,
      completed: frame.completed,
      boxes: frame.boxes.length,
      outlineProbes: drawn,
      label: label.trim(),
      note: result.note.trim(),
      screenshot: path.basename(file),
    });
  }

  // A sample expires three seconds after it was received; between two samples
  // there is a short window where the newest sample is stale and the next one is
  // not finished yet, so the inspect button must be disabled.
  let expiredAt = null;
  for (let i = 0; i + 1 < cone.frames.length; i++) {
    const stale = cone.frames[i].received + 3.05;
    if (stale < cone.frames[i + 1].completed) {
      expiredAt = (stale + cone.frames[i + 1].completed) / 2;
      break;
    }
  }
  if (expiredAt === null) throw Error('fixture cadence leaves no expiry window');
  await page.locator('#video').evaluate((v, t) => { v.currentTime = t; }, expiredAt);
  await page.waitForFunction(() => document.querySelector('#cone-snapshot').hidden);
  const staleDisabled = await page.locator('#cone-inspect').isDisabled();
  if (!staleDisabled) throw Error(`expired sample still inspectable at ${expiredAt}`);
  const staleLabel = (await page.locator('#cone-current').textContent()).trim();

  // Before the first sample completes nothing may be inspectable either.
  await page.locator('#video').evaluate((v) => { v.currentTime = 0.2; });
  await page.waitForFunction(() => document.querySelector('#cone-inspect').disabled);
  const preSampleDisabled = await page.locator('#cone-inspect').isDisabled();
  if (!preSampleDisabled) throw Error('pre-sample seek stayed inspectable');

  // Switching session must reset the experiment toggle and the snapshot.
  await page.evaluate(() => window.dispatchEvent(new Event('session-loading')));
  if (await page.isChecked('#cone-enable')) throw Error('toggle survived session reset');
  if (!(await page.locator('#cone-snapshot').isHidden())) throw Error('snapshot survived session reset');
  if (errors.length) throw Error(errors.join());

  const report = {
    apiStatus: response.status(),
    sessionId: ID,
    fixture: true,
    duration: data.duration,
    video: meta,
    coneStatus: cone.status,
    coneFrames: cone.frames.length,
    panel,
    samples,
    expiredSampleDisabled: staleDisabled,
    expiredAt,
    expiredLabel: staleLabel,
    preSampleDisabled,
    resetOnSessionChange: true,
    pageErrors: errors,
    scope: 'real construction frames and real cone model boxes in a synthetic session envelope; not phone timing or accuracy',
  };
  fs.writeFileSync(path.join(__dirname, 'fixture-check.json'), JSON.stringify(report, null, 2), 'utf8');
  console.log(JSON.stringify(report, null, 1));
  await browser.close();
})().catch((error) => { console.error('FAILED', error); process.exit(1); });
