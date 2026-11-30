// Exercise the compiled frontend against real review endpoints without a listening server.
// Capture routes are fixtures. The isolated TestClient workspace is cleaned on exit.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const root = path.resolve(__dirname, '../..');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE ||
 path.join(process.env.APPDATA, 'npm/node_modules/openclaw/node_modules/playwright-core'));
const build = path.join(root,'frontend/.next');
const origin = 'http://localhost:3100';
const cases = [[1,'U10'],[4,'U31'],[2,'U76']];
const output = [];

function appClient() {
 const proc = spawn(path.join(root,'backend/.venv/Scripts/python.exe'),[path.join(__dirname,'browser-api.py')],
  {cwd:root, windowsHide:true, stdio:['pipe','pipe','inherit']});
 const pending = new Map();
 let id = 0;
 const done = new Promise(resolve=>proc.once('close',resolve));
 proc.on('close',code=>{for(const request of pending.values())request.reject(Error(`TestClient exited (${code}).`));});
 createInterface({input:proc.stdout}).on('line',line=>{
  const response = JSON.parse(line), request = pending.get(response.id);
  if(!request)return;
  pending.delete(response.id);
  if(response.error)request.reject(Error(response.error));
  else request.resolve({status:response.status, contentType:response.contentType, body:Buffer.from(response.body,'base64')});
 });
 return {done,close:()=>proc.stdin.end(),request(method,url,body,headers) {
  return new Promise((resolve,reject)=>{
   pending.set(++id,{resolve,reject});
   proc.stdin.write(JSON.stringify({id,method,url,body:body?.toString('base64'),headers})+'\n');
  });
 }};
}

function staticFile(pathname) {
 if(pathname==='/')return path.join(build,'server/app/index.html');
 if(pathname.startsWith('/_next/static/'))return path.join(build,pathname.slice('/_next/'.length));
 return path.join(root,'frontend/public',pathname.replace(/^\//,''));
}

const mime = {'.html':'text/html','.css':'text/css','.js':'text/javascript','.svg':'image/svg+xml','.ico':'image/x-icon',
 '.woff2':'font/woff2','.png':'image/png','.jpeg':'image/jpeg','.jpg':'image/jpeg'};
const getJson = response => JSON.parse(response.body.toString('utf8'));

async function runCase(browser, client, sample, ref,receipt) {
 const pid = `Overnight-S${sample}`;
 assert.equal((await client.request('POST','/projects',Buffer.from(JSON.stringify({name:pid})),{'content-type':'application/json'})).status,200);
 const context = await browser.newContext({viewport:{width:1500,height:950},acceptDownloads:true});
 const page = await context.newPage();
 const errors = [];
 page.on('pageerror',e=>errors.push(e.message));
 let expectedValue, exported=false, opened=false;
 const revision='a'.repeat(64);
 const nets=[{name:'REHEARSAL',nodes:[{ref:'U1',pin:'01'}]},{name:'POWER',nodes:[{ref:'U2',pin:'2'},{ref:'J1',pin:'B01'}]},
  {name:'NC',nodes:[{ref:'R1',pin:'2'}]}];
 const nativeText = 'FILE_TYPE = EXPANDEDNETLIST;\n'+nets.map(net=>`NET_NAME\n'${net.name}'\n`+net.nodes.map(n=>`NODE_NAME\t${n.ref} ${n.pin}\n`).join('')).join('');
 const xmlText = '<export><nets><net name="REHEARSAL"><node ref="U1" pin="01"/></net></nets></export>';
 await page.route('**/*',async route=>{
  const request=route.request(),url=new URL(request.url()),p=url.pathname;
  if(url.origin!==origin)return route.abort();
  if(p.endsWith('/events'))return route.abort();
  if(p==='/api/vision/status')return route.fulfill({json:{ready:false}});
  if(p.endsWith('/export/orcad-dsn')){
   const body=request.postDataJSON();
   assert(body.preserve_connections);
   assert.equal(body.circuit.components.find(c=>c.ref===ref).value,expectedValue);
   assert(body.circuit.image_metadata.review_source.path.includes(pid));
   exported=true;
   return route.fulfill({contentType:'application/zip',headers:{'X-Verification':'Capture fixture'},body:Buffer.from('fixture')});
  }
  if(p.endsWith('/orcad'))return route.fulfill({json:{available:true,capture:true,design:exported?{design:pid+'.DSN',passed:true,components:1,checked_pins:1,nets:1}:null}});
  if(p.endsWith('/orcad/open')){opened=true;return route.fulfill({json:{status:'Opened in OrCAD Capture',path:pid+'.opj'}});}
  if(p.endsWith('/orcad/netlist/generate'))return route.fulfill({json:{filename:'pstxnet.dat',seconds:0.1,text:nativeText,nets,revision,warnings:[]}});
  if(p.endsWith(`/orcad/netlist/${revision}/file`)){
   const xml=url.searchParams.get('format')==='kicad-xml';
   return route.fulfill({headers:{'content-disposition':`attachment; filename="${xml?pid+'-capture-netlist.xml':'pstxnet.dat'}"`},
    contentType:xml?'application/xml':'application/octet-stream',body:xml?xmlText:nativeText});
  }
  if(p.endsWith('/orcad/netlist'))return route.fulfill({json:{nets:[],parts:[]}});
  if(p.endsWith('/orcad/preview.svg'))return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg"/>'});
  if(p.startsWith('/api/')){
   const started=performance.now();
   const body=request.postDataBuffer();
   const type=request.headers()['content-type'];
   const response=await client.request(request.method(),p.slice(4)+url.search,body,type?{'content-type':type}:{});
   if(p.endsWith('/attachments')||p.endsWith('/review/load')){
    (receipt.loadRequests||=[]).push({route:p.split('/').at(-1),seconds:(performance.now()-started)/1000});
   }
   return route.fulfill(response);
  }
  const file=staticFile(p);
  if(fs.statSync(file,{throwIfNoEntry:false})?.isFile())return route.fulfill({path:file,contentType:mime[path.extname(file)]});
  return route.fulfill({status:404});
 });

 try {
  await page.goto(origin,{waitUntil:'domcontentloaded'});
  await page.locator('.project-item-card').filter({hasText:pid}).locator('.project-select').click();
  await page.getByRole('button',{name:'Load saved recognition',exact:true}).click();
  const loader=page.getByRole('dialog',{name:'Load saved recognition'});
  const saved=path.join(root,`evidence/fresh-20261130-step1/original/S${sample}/recognized.json`);
  await loader.getByLabel('Recognition JSON').setInputFiles(saved);
  await loader.getByLabel('Matching source sheet').setInputFiles(path.join(root,`samples/orcad/Sample ${sample}.jpg.jpeg`));
  const start=performance.now();
  await loader.getByRole('button',{name:'Open review',exact:true}).click();
  const review=page.getByRole('dialog',{name:'Review circuit',exact:true});
  await review.waitFor({timeout:45000});
  receipt.reviewSeconds=(performance.now()-start)/1000;
  await review.getByRole('img',{name:'Source schematic for fixing'}).waitFor();
  receipt.sheetSeconds=(performance.now()-start)/1000;
  await page.waitForFunction(()=>document.querySelector('img[alt="Source schematic for fixing"]')?.naturalWidth>0);
  receipt.imageDecodedSeconds=(performance.now()-start)/1000;
  await review.getByRole('button',{name:'Compare source',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('img[alt^="Original schematic for comparison"]')?.naturalWidth>0);
  await review.getByRole('button',{name:'Review regions',exact:true}).click();
  const overlay=review.getByRole('button',{name:`Select component ${ref}`,exact:true}).first();
  await overlay.hover();
  await review.getByRole('region',{name:`${ref} source details`,exact:true}).waitFor();
  receipt.hover=true;
  await review.getByRole('tab',{name:'Fix on sheet'}).click();
  await review.locator('svg text').filter({hasText:new RegExp(`^${ref} `)}).click();
  const value=review.getByRole('textbox',{name:`${ref} value`,exact:true});
  expectedValue=(await value.inputValue())+'-QA';
  await value.fill(expectedValue);
  await review.getByRole('button',{name:'Save',exact:true}).click();
  await review.getByRole('status').filter({hasText:'All fixes saved'}).waitFor({timeout:15000});
  const savedDraft=getJson(await client.request('GET',`/projects/${pid}/review`));
  assert.equal(savedDraft.circuit.components.find(c=>c.ref===ref).value,expectedValue);
  receipt.quickFix=true;

  await review.getByLabel('Review export target').selectOption('orcad-observed');
  await review.getByRole('checkbox',{name:/I checked the component values/}).check();
  await review.getByRole('button',{name:'Generate & verify OrCAD .DSN'}).click();
  const result=page.getByRole('dialog',{name:'OrCAD Capture design'});
  await result.getByRole('button',{name:'Open in OrCAD Capture',exact:true}).click();
  await result.getByRole('status').filter({hasText:'Opened in OrCAD Capture'}).waitFor();
  await result.getByRole('button',{name:'Generate netlist',exact:true}).click();
  const netlist=result.getByRole('region',{name:'Generated Capture PCB netlist'});
  await netlist.waitFor();
  assert.match(await netlist.innerText(),/2 nets · 3 connected pins · 1 open pin/);
  await netlist.getByRole('searchbox',{name:'Filter Capture nets'}).fill('u1.01');
  assert.equal(await netlist.getByRole('rowheader').allTextContents().then(x=>x.join('')),'REHEARSAL');
  await netlist.getByRole('searchbox',{name:'Filter Capture nets'}).fill('unmatched-signal');
  assert(await netlist.getByText('No matching Capture nets.').isVisible());
  await netlist.getByText('Raw pstxnet.dat',{exact:true}).click();
  assert.equal(await netlist.getByLabel('pstxnet.dat',{exact:true}).textContent(),nativeText);
  for(const [label,filename,content] of [['Download pstxnet.dat','pstxnet.dat',nativeText],['Download KiCad XML',pid+'-capture-netlist.xml',xmlText]]){
   const downloaded=page.waitForEvent('download');
   await netlist.getByRole('button',{name:label}).click();
   const file=await downloaded;
   assert.equal(file.suggestedFilename(),filename);
   assert.equal(fs.readFileSync(await file.path(),'utf8'),content);
  }
  receipt.viewer=true;
  assert(exported&&opened);
  receipt.captureFixtures=true;
  await result.getByRole('button',{name:'Close',exact:true}).click();
  await page.getByRole('button',{name:'Saved review',exact:true}).click();
  await review.waitFor();
  await review.getByRole('tab',{name:/Components/}).click();
  assert.equal(await review.getByRole('textbox',{name:`${ref} value`,exact:true}).inputValue(),expectedValue);
  assert.deepEqual(errors,[]);
  receipt.realReview=true;
  receipt.passed=true;
 } finally {await context.close();}
}

async function verifyPortrait(browser,client,fixture) {
 const pid='Overnight-Portrait';
 const proposal=JSON.parse(fs.readFileSync(fixture,'utf8'));
 assert(proposal.image_metadata.intake.source_size[1]>proposal.image_metadata.intake.source_size[0]);
 assert.equal((await client.request('POST','/projects',Buffer.from(JSON.stringify({name:pid})),{'content-type':'application/json'})).status,200);
 const page=await browser.newPage({viewport:{width:1500,height:950}});
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 try{
  await page.route('**/*',async route=>{
   const request=route.request(),url=new URL(request.url()),p=url.pathname;
   if(url.origin!==origin||p.endsWith('/events'))return route.abort();
   if(p==='/api/vision/status')return route.fulfill({json:{ready:false}});
   if(p==='/api/ai/chat')return route.fulfill({json:{proposal,reply:'Review the recognized circuit.'}});
   if(p.startsWith('/api/')){
    const type=request.headers()['content-type'];
    return route.fulfill(await client.request(request.method(),p.slice(4)+url.search,request.postDataBuffer(),type?{'content-type':type}:{}));
   }
   const file=staticFile(p);
   if(fs.statSync(file,{throwIfNoEntry:false})?.isFile())return route.fulfill({path:file,contentType:mime[path.extname(file)]});
   return route.fulfill({status:404});
  });
  await page.goto(origin,{waitUntil:'domcontentloaded'});
  await page.locator('.project-item-card').filter({hasText:pid}).locator('.project-select').click();
  await page.locator('input[type=file][multiple]').setInputFiles(path.join(__dirname,'variants/S1/rotate-90.jpg'));
  const review=page.getByRole('dialog',{name:'Review circuit',exact:true});
  await review.getByText(/This upload is in portrait orientation/).waitFor({timeout:45000});
  await review.getByRole('button',{name:'Close dialog'}).click();
  await page.getByRole('button',{name:'Rotate 90° and re-run',exact:true}).waitFor();
  assert.deepEqual(errors,[]);
  return {portraitNotice:true,rotateActionVisible:true,replayedProposal:true,pageErrors:errors};
 }finally{await page.context().close();}
}

(async()=>{
 const client=appClient();
 let browser;
 try{
  assert(fs.existsSync(path.join(build,'server/app/index.html')),'Run npm run build in frontend first.');
  browser=await chromium.launch({channel:'msedge',headless:true,args:['--disable-gpu','--disable-extensions','--renderer-process-limit=1']});
  if(process.argv[2]==='--portrait-fixture'){
   const result=await verifyPortrait(browser,client,process.argv[3]);
   fs.writeFileSync(path.join(__dirname,'portrait-browser.json'),JSON.stringify(result,null,2)+'\n');
   console.log(JSON.stringify(result));
   return;
  }
  for(const [sample,ref] of cases){
   const receipt={sample:`S${sample}`,ref,passed:false};
   try{await runCase(browser,client,sample,ref,receipt);}
   catch(error){receipt.error=error.message;process.exitCode=1;}
   output.push(receipt);
   console.log(JSON.stringify(receipt));
   fs.writeFileSync(path.join(__dirname,'saved-browser.json'),JSON.stringify(output,null,2));
  }
 }finally{if(browser)await browser.close();client.close();assert.equal(await client.done,0);}
})().catch(e=>{console.error(e);process.exitCode=1;});
