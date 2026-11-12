const {chromium}=require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async()=>{const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});try{
for(const width of [1440,390]){
 const p=await browser.newPage({viewport:{width,height:1000}}),errors=[];p.on('pageerror',e=>errors.push(e.message));await p.goto('http://127.0.0.1:8765/');
 for(const [key,sid,time] of [['night','20261020_202922',1800.1],['occlusion','20261021_073437',2125.51]]){
  await p.locator('#demo-attention-'+key).click();
  await p.waitForFunction(({sid,time})=>document.querySelector('#title').textContent===sid&&!document.querySelector('#pred-attention').disabled&&!document.querySelector('#video').seeking&&Math.abs(document.querySelector('#video').currentTime-time)<.04,{sid,time});
  if(await p.locator('#pred-attention').isChecked())throw Error('Not default off');
  await p.locator('#pred-attention').check();await p.waitForFunction(()=>document.querySelector('#pred-attention-state').textContent.startsWith('证据 '));
  await p.locator('#video').scrollIntoViewIfNeeded();await p.screenshot({path:`adas-recorder/reports/20261026_attention_expansion/${key}-${width}.png`});
  if(await p.locator('#sign-visible').isChecked())throw Error('Wrong session sign evidence enabled');
 }
 await p.locator('#demo-attention').click();await p.waitForFunction(()=>document.querySelector('#title').textContent==='20261022_073907'&&!document.querySelector('#pred-attention').disabled);
 if(await p.locator('#pred-attention').isChecked())throw Error('Stale toggle');
 if(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2))throw Error('Overflow');
 if(errors.length)throw Error(errors.join('\n'));console.log(JSON.stringify({width,pass:true}));await p.close();
}}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
