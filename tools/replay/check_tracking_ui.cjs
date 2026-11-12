const {chromium}=require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const path=require('path');
(async()=>{
 const [sid,id,original,output,width='1440',time,requiredId]=process.argv.slice(2);
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:Number(width),height:1100}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
   window.drawCalls={labels:[],boxes:0};
   const text=CanvasRenderingContext2D.prototype.fillText,box=CanvasRenderingContext2D.prototype.strokeRect;
   CanvasRenderingContext2D.prototype.fillText=function(value,...args){if(this.canvas.id==='perception-overlay')window.drawCalls.labels.push(value);return text.call(this,value,...args);};
   CanvasRenderingContext2D.prototype.strokeRect=function(...args){if(this.canvas.id==='perception-overlay')window.drawCalls.boxes++;return box.apply(this,args);};
  });
  await page.goto('http://127.0.0.1:8765/');
  await page.locator('#sessions button').filter({hasText:sid}).click();
  await page.waitForFunction(id=>[...document.querySelector('#pred-history').options].some(o=>o.value===id),id);
  await page.selectOption('#pred-history','');await page.selectOption('#pred-history',id);
  await page.waitForFunction(()=>document.querySelector('#pred-frame').textContent.includes('个目标')&&!document.querySelector('#video').seeking);
  if(time!==undefined){
   await page.locator('#video').evaluate((video,time)=>{video.currentTime=Number(time);},time);
   await page.waitForFunction(time=>!document.querySelector('#video').seeking&&Math.abs(document.querySelector('#video').currentTime-Number(time))<.01,time);
  }
  if(await page.locator('#pred-tracks').isChecked()||await page.locator('#pred-tracks').isDisabled())throw Error('Wrong initial track state');
  const sample=async checked=>page.evaluate(checked=>{
    window.drawCalls={labels:[],boxes:0};
    const toggle=document.querySelector('#pred-tracks');toggle.checked=checked;toggle.dispatchEvent(new Event('change'));
    return window.drawCalls;
  },checked);
  const before=await sample(false),after=await sample(true);
  const status=await page.locator('#pred-frame').textContent();
  if(!status.includes('机动车已关联')||!status.includes('未关联'))throw Error('Missing association status');
  if(before.boxes===0||before.boxes!==after.boxes)throw Error('Track toggle changed detection boxes');
  if(before.labels.some(s=>/#\d+:\d+/.test(s))||!after.labels.some(s=>/#\d+:\d+/.test(s)))throw Error('Missing/incorrect track labels');
  if(requiredId&&!after.labels.some(s=>s.includes('#'+requiredId+' ')))throw Error('Expected regression target ID missing');
  const nonblank=await page.locator('#perception-overlay').evaluate(c=>c.getContext('2d').getImageData(0,0,c.width,c.height).data.some((v,i)=>i%4===3&&v>0));
  if(!nonblank)throw Error('Blank overlay');
  await page.screenshot({path:path.resolve(output)});
  await page.selectOption('#pred-history',original);
  await page.waitForFunction(()=>document.querySelector('#pred-tracks').disabled);
  if(await page.locator('#pred-tracks').isChecked())throw Error('Stale track checkbox');
  if(errors.length)throw Error(errors.join('\n'));
  console.log(JSON.stringify({pass:true,boxes:after.boxes,labelCount:after.labels.length,viewport:Number(width)}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
