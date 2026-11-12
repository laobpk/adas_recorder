const {chromium}=require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async()=>{const b=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});try{
 for(const width of [1440,390]){
 const p=await b.newPage({viewport:{width,height:1000}});const errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.route('**/api/sessions/20261031_132716',async route=>{const r=await route.fetch();const d=await r.json();for(const f of d.phoneQuality.frames){f.boxes=[[100,80,240,200,.8]];f.imageSize=[640,360];}await route.fulfill({response:r,json:d});});
 await p.goto('http://127.0.0.1:8765/');
 await p.locator('#sessions button').filter({hasText:'20261031_132716'}).click();
 await p.waitForFunction(()=>document.querySelector('#phone-quality-summary').textContent.includes('80 次'));
 const response=await p.request.get('http://127.0.0.1:8765/api/sessions/20261031_132716');const d=await response.json();const first=d.phoneQuality.frames[0];
 await p.locator('#video').evaluate((v,t)=>{v.currentTime=t;v.dispatchEvent(new Event('timeupdate'));},first.completed-.05);
 await p.waitForFunction(()=>document.querySelector('#phone-quality-current').textContent.includes('尚无'));
 await p.locator('#video').evaluate((v,t)=>{v.currentTime=t;v.dispatchEvent(new Event('timeupdate'));},first.completed+.05);
 await p.waitForFunction(()=>document.querySelector('#phone-quality-current').textContent.includes('车辆候选'));
 await p.locator('#phone-inspect').click();await p.waitForFunction(()=>document.querySelector('#phone-source-note').textContent.includes('固定源帧检查'));if(!await p.locator('#phone-source-frame').isVisible())throw Error('snapshot missing');await p.locator('#phone-source-frame').scrollIntoViewIfNeeded();await p.screenshot({path:`reports/20261031_phone_boxes/synthetic-ui-${width}.png`});
 await p.locator('#sessions button').filter({hasText:'20261031_133147'}).click();await p.waitForFunction(()=>document.querySelector('#phone-quality-summary').textContent.includes('没有手机分析日志'));
 if(await p.locator('#phone-source-frame').isVisible())throw Error('stale snapshot');if(await p.locator('#phone-quality-current').textContent())throw Error('stale phone observation');
 if(errors.length)throw Error(errors.join('\n'));console.log('PASS',width,'80 observations, causal gating, missing log clears state');await p.close();
 }
}finally{await b.close()}})().catch(e=>{console.error(e);process.exit(1)});
