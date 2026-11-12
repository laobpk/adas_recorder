const fs=require('fs');
const {chromium}=require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async()=>{const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});try{
for(const width of [1440,390]){
 const p=await browser.newPage({viewport:{width,height:1000},acceptDownloads:true}),errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.goto('http://127.0.0.1:8765/');await p.locator('#demo-dual-window').click();
 await p.waitForFunction(()=>document.querySelector('#sign-conditions')?.textContent.includes('观测 80'));
 const downloadPromise=p.waitForEvent('download');await p.locator('#sign-export').click();const download=await downloadPromise;
 const path=`adas-recorder/reports/20261029_sign_export/export-${width}.json`;await download.saveAs(path);
 const doc=JSON.parse(fs.readFileSync(path,'utf8'));
 if(doc.schemaVersion!==2||doc.sessionId!=='20261022_073907'||doc.snapshots.length!==26||doc.registeredWindows.length!==2||!doc.conditionRegistrySha256)throw Error('Invalid export contract');
 const records=doc.snapshots.flatMap(s=>s.conditionRecords||[]);
 if(records.length!==5||records.some(r=>r.applicability.effectiveSpeedLimitKmh!==null||r.conditionAssessment.status!=='unverified'))throw Error('Real export changed');
 await p.locator('#sign-export').scrollIntoViewIfNeeded();await p.screenshot({path:`adas-recorder/reports/20261029_sign_export/export-${width}.png`});
 await p.locator('#demo-attention-night').click();await p.waitForFunction(()=>document.querySelector('#title').textContent==='20261020_202922');
 if(await p.locator('#sign-export').isVisible())throw Error('Cross-session export');
 // Inject a labeled synthetic response only in this browser test; production data unchanged.
 const fixture=structuredClone(doc);fixture.syntheticTestFixture=true;
 for(const snapshot of fixture.snapshots){for(const r of snapshot.conditionRecords||[]){if(r.observation.acceptedReading===80){
  r.conditions.push({...structuredClone(r.conditions[0]),id:'synthetic-conflict',value:'ramp'});
  r.conditionAssessment={status:'conflict',conflicts:[{kind:'branch',values:['main_road','ramp']}]};
  r.applicability.reason='condition_conflict';
 }}}
 await p.route('**/api/temporal-sign-evidence/20261022_073907',route=>route.fulfill({json:fixture}));
 await p.locator('#demo-dual-window').click();await p.waitForFunction(()=>document.querySelector('#sign-conditions')?.textContent.includes('条件冲突'));
 if(!(await p.locator('#sign-conditions').textContent()).includes('有效限速未知'))throw Error('Conflict resolved silently');
 await p.locator('#sign-conditions').scrollIntoViewIfNeeded();await p.screenshot({path:`adas-recorder/reports/20261029_sign_export/synthetic-conflict-${width}.png`});
 if(errors.length)throw Error(errors.join('\n'));console.log(JSON.stringify({width,pass:true}));await p.close();
}}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
