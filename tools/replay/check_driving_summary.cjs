const {chromium}=require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async()=>{const b=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});try{
for(const width of [1440,390]){
const p=await b.newPage({viewport:{width,height:1000}}),errors=[];p.on('pageerror',e=>errors.push(e.message));
await p.goto('http://127.0.0.1:8765/');await p.locator('#driving-summary').waitFor();
await p.locator('#sessions button').filter({hasText:'20261022_073907'}).click();
await p.locator('#sign-mode').selectOption('temporal');await p.waitForFunction(()=>document.querySelector('#sign-status').textContent==='证据层已关闭');
await p.locator('#sign-visible').check();
const seek=async t=>{await p.locator('#video').evaluate((v,t)=>{v.pause();v.currentTime=t},t);await p.waitForFunction(t=>!document.querySelector('#video').seeking&&Math.abs(document.querySelector('#video').currentTime-t)<.01,t)};
await seek(2130.8);await p.waitForFunction(()=>document.querySelector('#summary-sign-items').textContent.includes('重复观测 3 帧'));
await seek(2132.4);await p.waitForFunction(()=>!document.querySelector('#summary-sign-items').textContent);
await seek(2130.8);await p.waitForFunction(()=>document.querySelector('#summary-sign-items').textContent.includes('读数 60'));
await p.locator('#driving-summary').scrollIntoViewIfNeeded();await p.screenshot({path:`adas-recorder/reports/20261025_driving_summary/summary-${width}.png`});
if(await p.locator('#driving-summary').evaluate(e=>e.scrollWidth>e.clientWidth+1))throw Error('summary overflow');
await p.locator('#sessions button').filter({hasText:'20261023_180335'}).click();await p.waitForFunction(()=>!document.querySelector('#summary-sign-items').textContent);
if(!(await p.locator('#driving-summary').textContent()).includes('米制车距：未知'))throw Error('unknown lost');
if(errors.length)throw Error(errors.join('\n'));console.log(JSON.stringify({width,pass:true}));await p.close();
}}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1});
