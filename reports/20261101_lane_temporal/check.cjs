const {chromium}=require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async()=>{const b=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});try{for(const width of [390,1440]){
const p=await b.newPage({viewport:{width,height:1000}}),errors=[];p.on('pageerror',e=>errors.push(e.message));await p.goto('http://127.0.0.1:8765/');await p.waitForSelector('#demo-lane-continuous-450');
for(const start of [450,690]){
console.log('start',width,start);await p.locator('#demo-lane-continuous-'+start).click();await p.waitForFunction(()=>document.querySelector('#pred-frame').textContent.includes('5 fps')&&document.querySelector('#pred-stability').textContent.includes('首帧')).catch(async e=>{console.log(await p.evaluate(()=>({t:document.querySelector('#video').currentTime,seeking:document.querySelector('#video').seeking,frame:document.querySelector('#pred-frame').textContent,state:document.querySelector('#pred-stability').textContent,demo:document.querySelector('#demo-status').textContent})));throw e;});
await p.locator('#video').evaluate((v,t)=>v.currentTime=t,start+1);await p.waitForFunction(()=>document.querySelector('#pred-stability').textContent.includes('相邻预测画面重叠'));
await p.locator('#pred-road').check();await p.locator('#pred-stability').scrollIntoViewIfNeeded();await p.screenshot({path:`reports/20261101_lane_temporal/ui-${start}-${width}.png`});
await p.locator('#video').evaluate((v,t)=>v.currentTime=t,start+31);await p.waitForFunction(()=>document.querySelector('#pred-frame').textContent.includes('无对应预测'));
if(await p.locator('#pred-stability').textContent())throw Error('stale metric outside window');
}
await p.locator('#demo-signal-baseline').click();await p.waitForFunction(()=>document.querySelector('#pred-history').value==='3115137f-b9ec-51fe-9f72-c22ba225e0a1');if(await p.locator('#pred-stability').textContent())throw Error('metric leaked across run');if(errors.length)throw Error(errors.join('\n'));console.log('PASS',width);await p.close();}}finally{await b.close()}})().catch(e=>{console.error(e);process.exit(1)});
