// Time a full correction of one recognized sample in the real review UI ("Fix on sheet").
// Needs the native stack running (backend 8100, `npx next dev -p 3100`). No OCR runs: the chat
// request is answered with a saved recognition result, then every fix the ground truth calls for
// is made through the sheet editor with real clicks and keystrokes. The saved review is written
// to --out for scoring (tools/eval/score_review.py).
//
//   node tools/eval/time_quick_fix.cjs --recognized <recognized.json> --image <sheet.jpg> --truth tools/eval/ground_truth/S4.json --out <dir>
const assert=require('node:assert/strict'),fs=require('fs'),path=require('path');
const {chromium}=require(path.join(process.env.APPDATA,'npm/node_modules/openclaw/node_modules/playwright-core'));
const arg=k=>{const i=process.argv.indexOf(`--${k}`);return i>0?process.argv[i+1]:null;};
const recognized=JSON.parse(fs.readFileSync(arg('recognized'),'utf8')),truth=JSON.parse(fs.readFileSync(arg('truth'),'utf8'));
const image=arg('image'),out=path.resolve(arg('out')||'tmp/quick-fix-timing');fs.mkdirSync(out,{recursive:true});
const WILDCARD=new Set(['PROM','CONNECTOR','SWITCH','UNKNOWN']);

// ---- what has to change, decided from the ground truth (what a reviewer reads off the sheet)
function plan(c){
 const pinNet=new Map();c.nets.forEach(n=>n.nodes.forEach(p=>pinNet.set(`${p.ref}.${p.pin}`,n.name)));
 const anchors=new Set((c.image_metadata?.pin_anchors||[]).map(a=>`${a.ref}.${a.pin}`));
 const parts=new Map(c.components.map(x=>[x.ref,x]));
 const steps=[];
 for(const [ref,value] of Object.entries(truth.components)){
  if(!parts.has(ref))steps.push({kind:'add',ref,value:WILDCARD.has(value)?value:value});
  else if(!WILDCARD.has(value)&&String(parts.get(ref).value).toUpperCase()!==value.toUpperCase())steps.push({kind:'value',ref,value});
 }
 const renamed=new Set();
 for(const [key,label] of Object.entries(truth.pins)){
  const current=pinNet.get(key);if(current&&current.toUpperCase()===label.toUpperCase())continue;
  const [ref,pin]=key.split('.');
  if(!anchors.has(key)){steps.push({kind:'assign',ref,pin,net:label});continue;}
  // Rename the whole net when every checked pin on it should carry this label.
  const members=Object.entries(truth.pins).filter(([k])=>pinNet.get(k)===current);
  if(current&&members.every(([,l])=>l===label)){if(!renamed.has(current)){renamed.add(current);steps.push({kind:'rename',ref,pin,net:label,from:current});}continue;}
  steps.push({kind:'move',ref,pin,net:label});
 }
 return steps;
}

(async()=>{
 const steps=plan(recognized);
 console.log(`plan: ${steps.length} fixes`,Object.entries(steps.reduce((a,s)=>({...a,[s.kind]:(a[s.kind]||0)+1}),{})).map(([k,v])=>`${k} ${v}`).join(', '));
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--disable-gpu','--disable-extensions','--renderer-process-limit=1']});
 const context=await browser.newContext({viewport:{width:1600,height:1000}});
 const api='http://localhost:3100/api',name='timing-'+Date.now();
 const errors=[],log=[];let actions=0,typed=0;
 try{
  assert((await context.request.get(api+'/auth/dev')).ok());assert((await context.request.post(api+'/projects',{data:{name}})).ok());
  const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(m.type()==='error')errors.push('console: '+m.text().slice(0,300));});
  await page.route('**/api/ai/chat',route=>route.fulfill({json:{reply:'Review the recognized circuit.',route:'import_review',proposal:recognized,edits:[]}}));
  await page.goto('http://localhost:3100',{waitUntil:'domcontentloaded',timeout:180000});
  await page.locator('.project-item-card').filter({hasText:name}).locator('.project-select').click({timeout:120000});
  // The real upload flow: choosing a file uploads it and sends it for recognition.
  await page.locator('input[type=file][multiple]').setInputFiles(image);
  const dialog=page.getByRole('dialog',{name:'Review circuit',exact:true});
  try{await dialog.waitFor({timeout:60000});}catch(e){await page.screenshot({path:path.join(out,'no-dialog.png')});console.log('page text:',(await page.locator('body').innerText()).slice(-1500));throw e;}
  await dialog.getByRole('tab',{name:/Fix on sheet/}).click();
  await dialog.locator('img[alt="Source schematic for fixing"]').waitFor({timeout:60000});
  await page.waitForFunction(()=>document.querySelector('img[alt="Source schematic for fixing"]')?.complete);
  const opened=Date.now();
  await dialog.getByRole('button',{name:/^Connect/}).waitFor({state:'visible'});
  await page.waitForFunction(()=>![...document.querySelectorAll('[role=toolbar] button')].find(b=>b.textContent.startsWith('Connect'))?.disabled,null,{timeout:600000});
  const lockedSeconds=(Date.now()-opened)/1000;console.log('editing unlocked after',lockedSeconds,'s');
  if(process.env.QF_DEBUG){
   const info=await page.evaluate(()=>{const t=[...document.querySelectorAll('svg text')].find(e=>e.textContent.startsWith('U31 '));if(!t)return 'no text';t.scrollIntoView({block:'center'});const r=t.getBoundingClientRect();const el=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
    const chain=[];for(let e=el;e&&chain.length<6;e=e.parentElement)chain.push(e.tagName+'.'+(e.getAttribute('class')||''));return {rect:[r.x,r.y,r.width,r.height],chain,gHasOnClick:!!t.parentElement};});
   console.log('DEBUG',JSON.stringify(info));
   await page.evaluate(()=>{const t=[...document.querySelectorAll('svg text')].find(e=>e.textContent.startsWith('U31 '));t.dispatchEvent(new MouseEvent('click',{bubbles:true}));});
   await page.waitForTimeout(500);
   console.log('DEBUG after part dispatch: popovers',await page.locator('[class*=quickPopover]').count(),'note',await dialog.locator('[class*=quickNote]').innerText());
   const pin=dialog.locator('svg g[class*=quickPin]').first();await pin.locator('circle').last().click({force:true});await page.waitForTimeout(500);
   console.log('DEBUG after pin click: note',await dialog.locator('[class*=quickNote]').innerText());
   console.log('DEBUG page errors',JSON.stringify(errors));
   console.log('DEBUG buttons',JSON.stringify(await dialog.locator('[role=toolbar] button').evaluateAll(bs=>bs.map(b=>[b.textContent.trim().slice(0,12),b.disabled]))));
   console.log('DEBUG footer',await dialog.locator('footer').innerText());
  }
  const started=Date.now();
  for(let i=0;i<3;i++){await dialog.getByRole('button',{name:'Zoom in'}).click();actions++;}
  const pinG=(ref,pin)=>dialog.locator('svg g').filter({has:page.locator('title').getByText(new RegExp(`^${ref}\\.${pin} ·`))}).first();
  const partG=ref=>dialog.locator('svg g').filter({has:page.locator('text').getByText(new RegExp(`^${ref} `))}).first();
  const type=async(locator,text)=>{await locator.fill(text);typed+=text.length;};
  for(const step of steps){
   const t=Date.now();
   try{
   if(step.kind==='rename'||step.kind==='move'){
    await pinG(step.ref,step.pin).locator('circle').last().dblclick({timeout:10000});actions++;
    const input=dialog.locator('form input[list="quick-nets"]');await input.waitFor();await type(input,step.net);
    await input.press(step.kind==='rename'?'Shift+Enter':'Enter');actions++;
   }else if(step.kind==='value'||step.kind==='assign'){
    await partG(step.ref).locator('text').click({timeout:10000});actions++;
    if(step.kind==='value'){const input=dialog.getByLabel(`${step.ref} value`);await type(input,step.value);await input.press('Enter');}
    else{await type(dialog.getByLabel(`${step.ref} pin number`),step.pin);await type(dialog.getByLabel(`${step.ref} pin net`),step.net);await dialog.getByLabel(`${step.ref} pin net`).press('Enter');}
    actions++;
   }else if(step.kind==='add'){
    await page.keyboard.press('a');actions++;
    const view=await dialog.locator('[class*=quickViewport]').boundingBox();
    const n=steps.filter(x=>x.kind==='add').indexOf(step);
    for(const dy of [.06,.2,.34,.48]){
     await page.mouse.click(view.x+view.width*(.08+.17*n),view.y+view.height*dy);
     if(await dialog.getByLabel('Reference').count())break;
     await page.keyboard.press('Escape');await page.keyboard.press('a');
    }
    actions++;
    await type(dialog.getByLabel('Reference'),step.ref);await type(dialog.getByLabel('Part / value'),step.value);
    await dialog.getByLabel('Part / value').press('Enter');actions++;
   }
   }catch(e){console.log('popovers',await page.locator('[class*=quickPopover]').count(),'labels',await page.locator('[class*=quickPopover] label').allInnerTexts(),'note',await dialog.locator('[class*=quickNote]').innerText());await page.screenshot({path:path.join(out,`fail-${step.kind}-${step.ref}.png`)});console.log('failed step',JSON.stringify(step));throw e;}
   log.push({...step,ms:Date.now()-t,note:await dialog.locator('p[role=status]').first().textContent()});
  }
  const elapsed=(Date.now()-started)/1000;
  await page.getByText('All fixes saved.').waitFor({timeout:30000});
  const saved=await (await context.request.get(`${api}/projects/${name}/review`)).json();
  fs.writeFileSync(path.join(out,'reviewed.json'),JSON.stringify(saved.circuit));
  await page.screenshot({path:path.join(out,'after-fixes.png')});
  // Human estimate: 2.5 s to find and aim per pointer action plus 0.25 s per typed character.
  const human=elapsed+actions*2.5+typed*0.25;
  const report={sample:arg('truth'),fixes:steps.length,actions,typed_characters:typed,scripted_seconds:+elapsed.toFixed(1),
   estimated_human_seconds:+human.toFixed(1),editing_locked_after_open_seconds:lockedSeconds,human_model:'scripted time + 2.5 s per pointer action + 0.25 s per typed character',page_errors:errors,steps:log};
  fs.writeFileSync(path.join(out,'timing.json'),JSON.stringify(report,null,1));
  console.log(JSON.stringify({...report,steps:undefined}));
 }finally{
  await context.request.delete(`${api}/projects/${name}`).catch(()=>{});
  await browser.close();
 }
})().catch(e=>{console.error(e);process.exit(1);});
