const {chromium}=require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const path=require('path');
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  for(const width of [1440,390]){
   const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.goto('http://127.0.0.1:8765/');
   await page.locator('#sessions button').filter({hasText:'20261022_073907'}).click();
   await page.locator('#sign-mode').selectOption('merged');
   await page.waitForFunction(()=>document.querySelector('#sign-status').textContent==='证据层已关闭');
   if(await page.locator('#sign-visible').isChecked())throw Error('Not default-off');
   await page.locator('#sign-visible').check();
   const seek=async t=>{
    await page.locator('#video').evaluate((v,t)=>{v.pause();v.currentTime=t;},t);
    await page.waitForFunction(t=>{const v=document.querySelector('#video');return !v.seeking&&v.readyState>=2&&Math.abs(v.currentTime-t)<.01;},t);
   };
   const contains=async text=>page.waitForFunction(text=>document.querySelector('#sign-evidence').textContent.includes(text),text);
   await seek(540.1);await contains('读数 80');await contains('读数 40');await contains('画面目标 2');
   await seek(2130.1);await contains('类型冲突');await contains('2 条来源');
   if((await page.locator('#sign-evidence').textContent()).includes('读数 60'))throw Error('Conflict promoted');
   await page.locator('#sign-status').scrollIntoViewIfNeeded();
   await page.screenshot({path:path.resolve(`adas-recorder/reports/20261025_sign_merge/replay-${width}.png`)});
   if(await page.locator('#sign-evidence').evaluate(e=>e.scrollWidth>e.clientWidth+1))throw Error('Overflow');
   await seek(2131);await page.waitForFunction(()=>document.querySelector('#sign-evidence').textContent==='');
   await seek(540.1);await contains('读数 80');
   if((await page.locator('#sign-evidence').textContent()).includes('重复观测'))throw Error('Future counts');
   await seek(2930.1);await contains('读数 40');await contains('读数 60');
   await page.locator('#sessions button').filter({hasText:'20261023_180335'}).click();
   await page.locator('#sign-mode').selectOption('merged');
   await page.waitForFunction(()=>document.querySelector('#sign-status').textContent==='证据层已关闭');
   if(await page.locator('#sign-evidence').textContent())throw Error('Stale evidence');
   await page.locator('#sign-visible').check();await seek(180.1);await contains('没有完整联合支持');
   if(errors.length)throw Error(errors.join('\n'));
   console.log(JSON.stringify({width,pass:true}));await page.close();
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
