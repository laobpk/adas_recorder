const {chromium}=require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{for(const width of [390,1440]){
  const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://127.0.0.1:8765/');
  await page.waitForSelector('#sessions button');
  await page.evaluate(()=>selectSession('20261031_175639'));
  await page.waitForFunction(()=>document.querySelector('#recording-quality').textContent.includes('28763'));
  const text=await page.locator('#recording-quality').textContent();
  if(!text.includes('802')||!text.includes('47.3')||!text.includes('STOP至保存 未知'))throw Error(text);
  if(!(await page.locator('#summary').textContent()).includes('相机回调'))throw Error('Callback mislabeled');
  await page.locator('#recording-quality summary').click();
  await page.locator('#recording-quality').scrollIntoViewIfNeeded();
  await page.screenshot({path:`reports/20261101_recording_quality/ui-${width}.png`});
  await page.evaluate(()=>selectSession('20261031_133451'));
  await page.waitForFunction(()=>document.querySelector('#recording-quality').textContent.includes('尚未生成'));
  if((await page.locator('#recording-quality').textContent()).includes('28763'))throw Error('Leaked previous session');
  await page.route('**/api/recording-quality/20261031_175639',r=>r.fulfill({json:{status:'stale',report:null}}));
  await page.evaluate(()=>selectSession('20261031_175639'));
  await page.waitForFunction(()=>document.querySelector('#recording-quality').textContent.includes('旧质量报告已隐藏'));
  if(errors.length)throw Error(errors.join('\n'));
  console.log('PASS',width);await page.close();
 }}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
