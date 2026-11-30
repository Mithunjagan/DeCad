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
  const upload=await context.request.post(`${api}/projects/${name}/attachments?name=${encodeURIComponent(path.basename(image).replace(/\s+/g,'_'))}`,{data:fs.readFileSync(image)});
  assert(upload.ok());const attachment=(await upload.json()).path.replace(/^references\//,'');
  const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/api/ai/chat',route=>route.fulfill({json:{reply:'Review the recognized circuit.',route:'import_review',proposal:recognized,edits:[]}}));
  await page.goto('http://localhost:3100',{waitUntil:'domcontentloaded',timeout:180000});
  await page.locator('.project-item-card').filter({hasText:name}).locator('.project-select').click({timeout:120000});
  await page.locator('.composer-textarea').fill(`Analyze the attached schematic [Attached: ${attachment}]`);
  await page.getByRole('button',{name:'Send command'}).click();
  const dialog=page.getByRole('dialog',{name:'Review circuit',exact:true});await dialog.waitFor({timeout:60000});
  await dialog.getByRole('tab',{name:/Fix on sheet/}).click();
  await dialog.locator('img[alt="Source schematic for fixing"]').waitFor({timeout:60000});
  await page.waitForFunction(()=>document.querySelector('img[alt="Source schematic for fixing"]')?.complete);
  const started=Date.now();
  for(let i=0;i<3;i++){await dialog.getByRole('button',{name:'Zoom in'}).click();actions++;}
  const pinAt=async(ref,pin)=>{
   const g=dialog.locator('svg g').filter({has:page.locator('title').getByText(new RegExp(`^${ref}\\.${pin} ·`))}).first();
   await g.scrollIntoViewIfNeeded();const box=await g.locator('circle').first().boundingBox();return [box.x+box.width/2,box.y+box.height/2];
  };
  const partAt=async ref=>{const g=dialog.locator('svg g').filter({has:page.locator('text').getByText(new RegExp(`^${ref} `))}).first();await g.scrollIntoViewIfNeeded();const box=await g.locator('rect').boundingBox();return [box.x+8,box.y+box.height/2];};
  const type=async(locator,text)=>{await locator.fill(text);typed+=text.length;};
  for(const step of steps){
   const t=Date.now();
   if(step.kind==='rename'||step.kind==='move'){
    const [x,y]=await pinAt(step.ref,step.pin);await page.mouse.dblclick(x,y);actions++;
    const input=dialog.locator('form input[list="quick-nets"]');await input.waitFor();await type(input,step.net);
    await input.press(step.kind==='rename'?'Shift+Enter':'Enter');actions++;
   }else if(step.kind==='value'||step.kind==='assign'){
    const [x,y]=await partAt(step.ref);await page.mouse.click(x,y);actions++;
    if(step.kind==='value'){const input=dialog.getByLabel(`${step.ref} value`);await type(input,step.value);await input.press('Enter');}
    else{await type(dialog.getByLabel(`${step.ref} pin number`),step.pin);await type(dialog.getByLabel(`${step.ref} pin net`),step.net);await dialog.getByLabel(`${step.ref} pin net`).press('Enter');}
    actions++;
   }else if(step.kind==='add'){
    await page.keyboard.press('a');actions++;
    const view=await dialog.locator('img[alt="Source schematic for fixing"]').boundingBox();
    await page.mouse.click(view.x+Math.min(view.width-40,60+steps.indexOf(step)*25),view.y+60);actions++;
    await type(dialog.getByLabel('Reference'),step.ref);await type(dialog.getByLabel('Part / value'),step.value);
    await dialog.getByLabel('Part / value').press('Enter');actions++;
   }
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
   estimated_human_seconds:+human.toFixed(1),human_model:'scripted time + 2.5 s per pointer action + 0.25 s per typed character',page_errors:errors,steps:log};
  fs.writeFileSync(path.join(out,'timing.json'),JSON.stringify(report,null,1));
  console.log(JSON.stringify({...report,steps:undefined}));
 }finally{
  await context.request.delete(`${api}/projects/${name}`).catch(()=>{});
  await browser.close();
 }
})().catch(e=>{console.error(e);process.exit(1);});
