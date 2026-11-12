const {chromium}=require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const path=require('path');
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try {
  const page=await browser.newPage({viewport:{width:Number(process.argv[6]||1440),height:1050}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://127.0.0.1:8765/');
  // Load the actual session through its existing navigation, not a synthetic video.
  const entry=page.locator('#sessions button').filter({hasText:process.argv[7]||'20261021_073437'});
  await entry.click();
  const id=process.argv[2]||'5f9af9f1-2257-4a20-85ef-c736a42fed7e';
  await page.waitForFunction(id=>[...document.querySelector('#pred-history').options].some(o=>o.value===id),id);
  await page.selectOption('#pred-history','');await page.selectOption('#pred-history',id);
  await page.waitForFunction(()=>document.querySelector('#pred-frame').textContent.includes('个目标')&&!document.querySelector('#video').seeking);
  const label=await page.locator('#pred-history option:checked').textContent();
  if(!label.includes(process.argv[3]||'不含行人标牌'))throw Error('Missing scope label');
  const pixels=await page.locator('#perception-overlay').evaluate(c=>c.getContext('2d').getImageData(0,0,c.width,c.height).data.some((v,i)=>i%4===3&&v>0));
  if(!pixels)throw Error('Empty overlay');
  if(process.argv[5]==='road') {
    await page.locator('#pred-objects').uncheck();await page.locator('#pred-lanes').uncheck();
    await page.locator('#pred-road').check();
    const road=await page.locator('#perception-overlay').evaluate(c=>c.getContext('2d').getImageData(0,0,c.width,c.height).data.some((v,i)=>i%4===3&&v>0));
    if(!road)throw Error('Empty road-only overlay');
    await page.locator('#pred-road').uncheck();
    const empty=await page.locator('#perception-overlay').evaluate(c=>c.getContext('2d').getImageData(0,0,c.width,c.height).data.every((v,i)=>i%4!==3||v===0));
    if(!empty)throw Error('Road toggle did not clear');
    await page.locator('#pred-road').check();await page.locator('#pred-objects').check();await page.locator('#pred-lanes').check();
  }
  await page.screenshot({path:path.resolve(process.argv[4]||'adas-recorder/reports/20261022_yolop_objects_filtered/ui-day.png')});
  if(process.argv[5]==='road') {
    await page.selectOption('#pred-history',process.argv[8]||'5f9af9f1-2257-4a20-85ef-c736a42fed7e');
    await page.waitForFunction(()=>document.querySelector('#pred-road').disabled);
  }
  if(errors.length)throw Error(errors.join('\n'));
  console.log('PASS: actual session, scoped YOLOP label, nonempty overlay, no page errors');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
