const {chromium}=require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async()=>{const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});try{
for(const width of [1440,390]){
 const p=await browser.newPage({viewport:{width,height:1000}}),errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.goto('http://127.0.0.1:8765/');await p.locator('#demo-attention').click();
 await p.waitForFunction(()=>!document.querySelector('#pred-attention').disabled&&document.querySelector('#pred-frame').textContent.includes('540.05'));
 if(await p.locator('#pred-attention').isChecked())throw Error('Default enabled');
 await p.locator('#pred-attention').check();
 await p.waitForFunction(()=>document.querySelector('#pred-attention-state').textContent.includes('证据 540.049'));
 await p.locator('#pred-attention-state').scrollIntoViewIfNeeded();await p.screenshot({path:`adas-recorder/reports/20261026_attention_replay/panel-${width}.png`});
 await p.locator('#video').scrollIntoViewIfNeeded();await p.screenshot({path:`adas-recorder/reports/20261026_attention_replay/video-${width}.png`});
 // Query before a sample must keep the previous frame, not the nearer future one.
 await p.locator('#video').evaluate(v=>v.currentTime=540.04);
 await p.waitForFunction(()=>document.querySelector('#pred-attention-state').textContent.includes('证据 539.782'));
 await p.locator('#video').evaluate(v=>v.currentTime=539.01);
 await p.waitForFunction(()=>document.querySelector('#pred-attention-state').textContent==='当前无有效位置/道路证据');
 await p.waitForFunction(()=>!document.querySelector('#video').seeking);
 await p.locator('#video').evaluate(v=>v.currentTime=543);
 await p.waitForFunction(()=>document.querySelector('#pred-frame').textContent==='当前时刻无对应预测');
 await p.locator('#video').evaluate(v=>v.currentTime=540.1);
 await p.waitForFunction(()=>document.querySelector('#pred-attention-state').textContent.includes('证据 540.049'),null,{timeout:5000}).catch(async e=>{console.log(await p.evaluate(()=>({time:document.querySelector('#video').currentTime,seeking:document.querySelector('#video').seeking,state:document.querySelector('#pred-attention-state').textContent,frame:document.querySelector('#pred-frame').textContent,checked:document.querySelector('#pred-attention').checked})));throw e});
 await p.locator('#pred-attention').uncheck();
 if(!(await p.locator('#pred-attention-state').textContent()).includes('实验关闭'))throw Error('Not cleared');
 await p.locator('#demo-combined').click();await p.waitForFunction(()=>document.querySelector('#pred-history').value==='10a6d233-1476-44db-ae76-1f2ae279e8ad'&&document.querySelector('#pred-attention').disabled);
 await p.locator('#demo-attention').click();await p.waitForFunction(()=>!document.querySelector('#pred-attention').disabled);
 await p.locator('#pred-attention').check();
 await p.locator('#sessions button').filter({hasText:'20261023_180335'}).click();
 await p.waitForFunction(()=>document.querySelector('#pred-attention').disabled&&!document.querySelector('#pred-attention').checked);
 if(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2))throw Error('Page overflow');
 if(errors.length)throw Error(errors.join('\n'));console.log(JSON.stringify({width,pass:true}));await p.close();
}}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
