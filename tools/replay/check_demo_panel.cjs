const {chromium}=require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async()=>{const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});try{
for(const width of [1440,390]){
const p=await browser.newPage({viewport:{width,height:1000}}),errors=[];p.on('pageerror',e=>errors.push(e.message));await p.goto('http://127.0.0.1:8765/');
await p.locator('#demo-two-signs').click();await p.waitForFunction(()=>document.querySelector('#summary-sign-items').textContent.includes('读数 80')&&document.querySelector('#summary-sign-items').textContent.includes('读数 40'));
await p.locator('#demo-combined').click();await p.waitForFunction(()=>document.querySelector('#pred-frame').textContent.includes('预测 540.05')&&document.querySelector('#summary-sign-items').textContent.includes('读数 80')&&document.querySelector('#summary-sign-items').textContent.includes('读数 40'));
if(await p.locator('#pred-history').inputValue()!=='10a6d233-1476-44db-ae76-1f2ae279e8ad')throw Error('Wrong scene run');
await p.locator('#driving-summary').scrollIntoViewIfNeeded();await p.screenshot({path:`adas-recorder/reports/20261025_combined_scene/summary-${width}.png`});
await p.locator('#video').scrollIntoViewIfNeeded();await p.screenshot({path:`adas-recorder/reports/20261025_combined_scene/video-${width}.png`});
await p.locator('#demo-dual-window').click();await p.waitForFunction(()=>document.querySelector('#sign-mode').value==='temporal'&&document.querySelector('#summary-sign-items').textContent.includes('读数 80')&&document.querySelector('#summary-sign-items').textContent.includes('读数 40'));
await p.locator('#video').evaluate(v=>v.currentTime=540.4);await p.waitForFunction(()=>document.querySelector('#summary-sign-items').textContent.includes('累计中断'));
if((await p.locator('#summary-sign-items').textContent()).includes('读数 80'))throw Error('Missing dual observation filled');
await p.locator('#video').evaluate(v=>v.currentTime=540.6);await p.waitForFunction(()=>document.querySelector('#summary-sign-items').textContent.includes('读数 80'));
if((await p.locator('#summary-sign-items').textContent()).includes('读数 40'))throw Error('Neighbor incorrectly retained');
await p.locator('#demo-continuity').click();await p.waitForFunction(()=>document.querySelector('#summary-sign-items').textContent.includes('重复观测 3 帧'));
await p.locator('#demo-vehicles').click();await p.waitForFunction(()=>document.querySelector('#pred-frame').textContent.includes('预测 3000.02'));
await p.waitForFunction(()=>document.querySelector('#demo-status').textContent.includes('50:00–50:30'));
if(!await p.locator('#video').evaluate(v=>v.paused))throw Error('Autoplay');
await p.locator('#demo-panel').scrollIntoViewIfNeeded();await p.screenshot({path:`adas-recorder/reports/20261025_demo_panel/demo-${width}.png`});
if(await p.locator('#demo-panel').evaluate(e=>e.scrollWidth>e.clientWidth+1))throw Error('overflow');
await p.locator('#demo-vehicles').click();await p.locator('#demo-two-signs').click();await p.waitForFunction(()=>document.querySelector('#summary-sign-items').textContent.includes('读数 80'));
await p.locator('#sessions button').filter({hasText:'20261023_180335'}).click();await p.waitForFunction(()=>document.querySelector('#title').textContent==='20261023_180335');
await p.evaluate(()=>{window.reviewDirty=true});p.once('dialog',d=>d.dismiss());await p.locator('#demo-continuity').click();
if(await p.locator('#title').textContent()!=='20261023_180335')throw Error('Discarded dirty edits');
await p.evaluate(()=>{window.reviewDirty=false});
if(errors.length)throw Error(errors.join('\n'));console.log(JSON.stringify({width,pass:true}));await p.close();
}}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
