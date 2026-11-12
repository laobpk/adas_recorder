const {chromium}=require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const path=require('path');
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  for(const width of [1440,390]){
   const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.goto('http://127.0.0.1:8765/');
   await page.locator('#sessions button').filter({hasText:'20261023_073854'}).click();
   await page.waitForFunction(()=>document.querySelector('#sign-status').textContent==='证据层已关闭');
   if(await page.locator('#sign-visible').isChecked())throw Error('Not default-off');
   await page.locator('#sign-visible').check();
   await page.locator('#sign-mode').selectOption('joint');
   const seek=async t=>{
    await page.locator('#video').evaluate((v,t)=>{v.pause();v.currentTime=t;},t);
    await page.waitForFunction(t=>{const v=document.querySelector('#video');return !v.seeking&&v.readyState>=2&&Math.abs(v.currentTime-t)<.01;},t);
   };
   const contains=async text=>page.waitForFunction(text=>document.querySelector('#sign-evidence').textContent.includes(text),text);
   await seek(1749.6);await contains('单帧候选 1 帧');
   await seek(1750.2);await contains('重复观测 2 帧');
   await seek(1749.6);await contains('单帧候选 1 帧');
   await seek(1751.5);await page.waitForFunction(()=>document.querySelector('#sign-status').textContent.includes('过期'));
   await seek(2029.6);await contains('类型冲突');
   await seek(2031.1);await contains('重复观测 3 帧');await contains('读数 60');
   await page.locator('#sign-mode').selectOption('ocr');await contains('附加原文');
   await page.locator('#sign-mode').selectOption('joint');await contains('联合证据');
   await seek(2900.1);await contains('未读到可信数字');
   if((await page.locator('#sign-evidence').textContent()).includes('读数 60'))throw Error('Stale value');
   await page.locator('#sign-status').scrollIntoViewIfNeeded();
   await page.screenshot({path:path.resolve(`adas-recorder/reports/20261024_sign_joint/replay-${width}.png`)});
   if(await page.locator('#sign-evidence').evaluate(e=>e.scrollWidth>e.clientWidth+1))throw Error('Overflow');
   await seek(2901);await page.waitForFunction(()=>document.querySelector('#sign-evidence').textContent==='');
   await page.locator('#sessions button').filter({hasText:'20261022_180717'}).click();
   await page.waitForFunction(()=>document.querySelector('#sign-status').textContent.includes('暂无'));
   await page.locator('#sign-mode').selectOption('joint');
   if(await page.locator('#sign-visible').isChecked())throw Error('Stale toggle');
   if(await page.locator('#sign-evidence').textContent())throw Error('Stale evidence');
   if(errors.length)throw Error(errors.join('\n'));
   console.log(JSON.stringify({width,pass:true}));await page.close();
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
