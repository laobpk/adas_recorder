const {chromium}=require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async()=>{const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});try{
for(const width of [1440,390]){
 const p=await browser.newPage({viewport:{width,height:1000}}),errors=[];p.on('pageerror',e=>errors.push(e.message));await p.goto('http://127.0.0.1:8765/');
 await p.locator('#demo-dual-window').click();
 await p.waitForFunction(()=>document.querySelector('#sign-spatial-context')?.textContent.includes('左侧 80 / 右侧 40'));
 await p.waitForFunction(()=>document.querySelector('#sign-conditions')?.textContent.includes('观测 80 → 条件：主路')&&document.querySelector('#sign-conditions')?.textContent.includes('观测 40 → 条件：匝道'));
 await p.locator('#sign-conditions').scrollIntoViewIfNeeded();await p.screenshot({path:`adas-recorder/reports/20261029_sign_conditions/conditions-${width}.png`});
 if(!(await p.locator('#sign-branch-note').textContent()).includes('用户场景备注'))throw Error('Lost provenance');
 await p.locator('#sign-spatial-context').scrollIntoViewIfNeeded();await p.screenshot({path:`adas-recorder/reports/20261028_sign_branch/branch-${width}.png`});
 await p.locator('#video').evaluate(v=>v.currentTime=540.4);
 await p.waitForFunction(()=>document.querySelector('#sign-spatial-context')?.textContent.includes('未同时读到两块牌'));
 if((await p.locator('#sign-spatial-context').textContent()).includes('左侧 80'))throw Error('Old pair retained');
 if(await p.locator('#sign-conditions').count())throw Error('Old conditions retained');
 await p.locator('#video').evaluate(v=>v.currentTime=540.6);
 await p.waitForFunction(()=>!document.querySelector('#video').seeking&&document.querySelector('#sign-evidence').textContent.includes('读数 80'));
 if((await p.locator('#sign-spatial-context').textContent()).includes('左侧 80'))throw Error('Single sign paired');
 if((await p.locator('#sign-conditions').textContent()).includes('观测 40'))throw Error('Missing sign condition retained');
 await p.locator('#video').evaluate(v=>v.currentTime=543.1);await p.waitForFunction(()=>!document.querySelector('#sign-branch-note'));
 await p.locator('#video').evaluate(v=>v.currentTime=540.1);await p.waitForFunction(()=>document.querySelector('#sign-spatial-context')?.textContent.includes('左侧 80'));
 await p.locator('#sign-visible').uncheck();if(await p.locator('#sign-branch-note').count())throw Error('Toggle stale');
 await p.locator('#demo-continuity').click();await p.waitForFunction(()=>document.querySelector('#sign-evidence').textContent.includes('重复观测 3 帧'));
 if(await p.locator('#sign-branch-note').count())throw Error('Note leaked to other window');
 await p.locator('#demo-attention-night').click();await p.waitForFunction(()=>document.querySelector('#title').textContent==='20261020_202922');
 if(await p.locator('#sign-branch-note').count())throw Error('Note leaked session');
 if(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2))throw Error('Overflow');
 if(errors.length)throw Error(errors.join('\n'));console.log(JSON.stringify({width,pass:true}));await p.close();
}}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
