const {chromium} = require('C:/Users/17998/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const path = require('path');
(async()=>{
  const browser = await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
  try {
    for(const width of [1440,390]) {
      const page=await browser.newPage({viewport:{width,height:1050}});
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.addInitScript(()=>{
        window.drawnLabels=[];
        const original=CanvasRenderingContext2D.prototype.fillText;
        CanvasRenderingContext2D.prototype.fillText=function(text,...args){
          if(this.canvas.id==='perception-overlay') window.drawnLabels.push(text);
          return original.call(this,text,...args);
        };
      });
      await page.goto('http://127.0.0.1:8765/');await page.waitForSelector('#sessions button');await page.evaluate(()=>selectSession('20261021_073437'));
      const id='28c52911-0e81-476a-9ce0-88c446e8090a';
      await page.waitForFunction(id=>[...document.querySelector('#pred-history').options].some(o=>o.value===id),id);
      await page.selectOption('#pred-history','');
      await page.selectOption('#pred-history',id);
      await page.waitForFunction(()=>document.querySelector('#pred-frame').textContent.includes('个目标'));
      await page.waitForFunction(()=>window.drawnLabels.some(t=>t.startsWith('机动车 ')));
      const pixels=await page.locator('#perception-overlay').evaluate(c=>{
        const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;return d.some((v,i)=>i%4===3&&v>0);
      });
      if(!pixels) throw Error('Empty overlay');
      await page.screenshot({path:path.resolve(`reports/20261101_label_layout/ui-${width}.png`)});
      // Controlled browser-only fixture exercises rare classes without changing stored predictions.
      await page.route(`**/api/perception/20261021_073437/${id}`,async route=>{
        const response=await route.fetch(); const data=await response.json();
        for(const f of data.frames) f.objects=[
          {classId:7,label:'truck',score:.9,box:[.1,.5,.25,.8]},
          {classId:5,label:'bus',score:.8,box:[.4,.5,.55,.8]},
          {classId:9,label:'traffic light',score:.9,box:[.7,.5,.8,.65]}];
        await route.fulfill({response,json:data});
      });
      await page.selectOption('#pred-history','');
      await page.evaluate(()=>window.drawnLabels=[]);
      await page.selectOption('#pred-history',id);
      await page.waitForFunction(()=>window.drawnLabels.some(t=>t.includes('交通灯候选（未核实）')));
      await page.evaluate(()=>window.drawnLabels=[]);
      await page.selectOption('#pred-label-mode','model');
      await page.waitForFunction(()=>window.drawnLabels.some(t=>t.startsWith('truck '))&&window.drawnLabels.some(t=>t.startsWith('bus ')));
      if(errors.length) throw Error(errors.join('\n'));
      console.log(`PASS ${width}: real overlay, grouped vehicles, model toggle, unverified signal fixture`);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
