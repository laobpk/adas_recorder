const {chromium}=require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async()=>{const b=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});try{for(const width of [390,1440]){
 const p=await b.newPage({viewport:{width,height:1000}}),errors=[];p.on('pageerror',e=>errors.push(e.message));await p.goto('http://127.0.0.1:8765/');await p.waitForSelector('#demo-lane-new-commute');
 await p.locator('#demo-lane-new-commute').click();await p.waitForFunction(()=>document.querySelector('#summary-road-state').textContent.includes('有 4 处线形候选'));
 await p.locator('#driving-summary').scrollIntoViewIfNeeded();await p.screenshot({path:`reports/20261101_road_state/ui-${width}.png`});
 await p.locator('#video').evaluate(v=>v.currentTime=30.021);await p.waitForFunction(()=>document.querySelector('#summary-road-state').textContent.includes('本帧未检出线形候选'));
 await p.locator('#video').evaluate(v=>v.currentTime=40);await p.waitForFunction(()=>document.querySelector('#summary-road-state').textContent.includes('没有对应道路预测'));
 await p.locator('#demo-signal-baseline').click();await p.waitForFunction(()=>document.querySelector('#summary-road-state').textContent.includes('本结果未分析车道线'));
 if(!(await p.locator('#summary-road-state').textContent()).includes('未提供道路区域'))throw Error('Missing road conflated with empty mask');
 if(errors.length)throw Error(errors.join('\n'));console.log('PASS',width);await p.close();
 }}finally{await b.close()}})().catch(e=>{console.error(e);process.exit(1)});
