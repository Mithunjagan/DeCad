const assert=require('node:assert/strict');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const path=require('node:path');
const fs=require('node:fs');
const output=process.env.UI_OUTPUT_DIR||path.resolve(__dirname,'../../evidence/studio-ui');fs.mkdirSync(output,{recursive:true});
const base=process.env.UI_BASE_URL || 'http://localhost:3100';
(async()=>{
 const browser=await chromium.launch({headless:true,...(process.env.UI_BROWSER_CHANNEL?{channel:process.env.UI_BROWSER_CHANNEL}:{})});
 const context=await browser.newContext({viewport:{width:1440,height:900}});const page=await context.newPage();const errors=[];page.on('pageerror',error=>errors.push(error.message));
 const overflow=async()=>page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth,body:document.body.scrollWidth}));
 await page.goto(base,{waitUntil:'domcontentloaded'});
 await page.getByRole('heading',{name:/Schematic images/}).waitFor();
 for(const width of [1440,1024,768,390,360,320]){
   await page.setViewportSize({width,height:width<600?844:900});
   const size=await overflow();assert(size.scroll<=width,`Welcome overflow at ${width}: ${JSON.stringify(size)}`);
   await page.screenshot({path:path.join(output,`welcome-${width}.png`),fullPage:true});
 }
 await page.setViewportSize({width:1440,height:900});
 await page.getByRole('button',{name:'Open local workspace',exact:true}).click();
 await page.locator('.app').waitFor();await page.waitForFunction(()=>!document.querySelector('.project-loading'),{},{timeout:30000});await page.waitForTimeout(700);
 console.log('Live local session opened; projects:',await page.locator('.project-item-card').count());
 for(const width of [1920,1440,1280,1024,900,768,390,360,320]){
   await page.setViewportSize({width,height:width<600?844:900});
   const size=await overflow();assert(size.scroll<=width,`Workspace overflow at ${width}: ${JSON.stringify(size)}`);
   assert(await page.locator('.center-editor-container').isVisible(),`Workspace hidden at ${width}`);
   for(const button of await page.locator('.top-navbar button:visible').all()){const bounds=await button.boundingBox();assert(bounds.x>=0&&bounds.x+bounds.width<=width,`Header button clipped at ${width}`);}
   await page.screenshot({path:path.join(output,`workspace-${width}.png`),fullPage:true});
   if(width>900){const bounds=await page.locator('.assistant-settings').boundingBox();assert(bounds.x+bounds.width<=width,`Assistant settings clipped at ${width}`);}
   if(width<=900){
     await page.getByRole('button',{name:'Assistant',exact:true}).click();
     assert(await page.locator('.right-assistant-sidebar').isVisible());
     const bounds=await page.locator('.assistant-settings').boundingBox();assert(bounds.x>=0&&bounds.x+bounds.width<=width,`Assistant settings clipped at ${width}`);
     await page.locator('.assistant-settings summary').click();assert(await page.getByLabel('Output software').isVisible());await page.locator('.assistant-settings summary').click();
     assert(!await page.locator('.center-editor-container').isVisible());
     await page.screenshot({path:path.join(output,`assistant-${width}.png`),fullPage:true});
     await page.getByRole('button',{name:'Projects',exact:true}).click();
     assert(await page.locator('.left-nav-sidebar').isVisible());
     await page.getByRole('button',{name:'Workspace',exact:true}).click();
   }
 }
 await page.setViewportSize({width:1440,height:900});
 await page.keyboard.press('Control+k');await page.getByRole('combobox',{name:'Search commands and projects'}).fill('new project');await page.keyboard.press('Enter');
 await page.getByRole('dialog',{name:'New circuit project'}).waitFor();
 await page.keyboard.press('Escape');assert.equal(await page.getByRole('dialog').count(),0);
 await page.getByRole('button',{name:'Focus',exact:true}).click();assert(!await page.locator('.left-nav-sidebar').isVisible());assert(!await page.locator('.right-assistant-sidebar').isVisible());
 await page.getByRole('button',{name:'Show panels',exact:true}).click();
 await page.locator('.starter-prompt').first().click();assert.equal(await page.getByRole('textbox',{name:'Circuit command'}).inputValue(),'create a voltage divider');
 await page.getByRole('textbox',{name:'Circuit command'}).fill('');
 await page.getByLabel('Color theme').selectOption('theme-daylight');await page.waitForTimeout(350);await page.screenshot({path:path.join(output,'workspace-light.png'),fullPage:true});
 await page.reload({waitUntil:'domcontentloaded'});await page.locator('.app.theme-daylight').waitFor();assert.equal(await page.getByLabel('Color theme').inputValue(),'theme-daylight');await page.getByLabel('Color theme').selectOption('theme-forge');
 for(const tab of ['BOM','Nets','Checks','History','Source','Schematic']) {await page.locator('.tab-btn').filter({hasText:new RegExp(`^${tab}`)}).click();await page.waitForTimeout(250);}
 await page.keyboard.press('Control+k');await page.getByRole('combobox',{name:'Search commands and projects'}).fill('no command matches');assert(await page.getByText('No matching commands.').count());await page.keyboard.press('Escape');

 // UI-only recognition fixture: exercise review without writing to a real project.
 const sample={components:[{ref:'R1',value:'10k',library:'Device:R'},{ref:'V1',value:'5',library:'Simulation_SPICE:VDC'}],nets:[{name:'VIN',nodes:[{ref:'V1',pin:'1'},{ref:'R1',pin:'1'}]},{name:'GND',nodes:[{ref:'V1',pin:'2'},{ref:'R1',pin:'2'}]}]};
 await page.route('**/api/ai/chat',route=>route.fulfill({json:{reply:'UI test proposal: review before applying.',proposal:sample}}));
 await page.getByRole('textbox',{name:'Circuit command'}).fill('UI review fixture');await page.getByRole('button',{name:'Send command'}).click();
 await page.getByRole('dialog',{name:'Review circuit',exact:true}).waitFor();
 for(const width of [1440,768,390,320]){
   await page.setViewportSize({width,height:844});
   const box=await page.getByRole('dialog').boundingBox();assert(box.x>=0&&box.x+box.width<=width,`Review dialog overflow at ${width}`);
   await page.screenshot({path:path.join(output,`review-${width}.png`),fullPage:true});
 }
 await page.getByLabel('Review export target').selectOption('kicad');
 assert(await page.getByRole('button',{name:'Import into KiCad project',exact:true}).isDisabled());
 await page.getByLabel('I checked the component values').check();assert(await page.getByRole('button',{name:'Import into KiCad project',exact:true}).isEnabled());
 await page.keyboard.press('Escape');assert.equal(await page.getByRole('dialog').count(),0);
 await page.setViewportSize({width:1440,height:900});

 // Reopen a saved source review and edit its electrical graph through the overlay.
 const refs=['R1','R2','R3','R4'],node=ref=>({ref,pin:'1'});
 let wireReview={
   components:refs.map(ref=>({ref,value:'1k',library:'Device:R'})),
   nets:[{name:'CLK',nodes:refs.slice(0,2).map(node)},{name:'RET',nodes:[{...node('R3'),confidence:.35},node('R4')]}],
   image_metadata:{source_size:[100,100],review_source:{name:'wire-review.png',path:'/review-wire-fixture.png'},
     pin_anchors:[[10,25],[70,25],[10,65],[70,65]].map(([x,y],i)=>({...node(refs[i]),x,y,physical_net:i<2?1:2})),
     wires:[[10,30],[30,50],[50,70]].map(([start,end],id)=>({id,p0:[start,25],p1:[end,25],traced_physical_net:1}))},
 };
 const image=await page.evaluate(()=>{
   const canvas=document.createElement('canvas');canvas.width=100;canvas.height=100;
   const drawing=canvas.getContext('2d');drawing.fillStyle='white';drawing.fillRect(0,0,100,100);
   return canvas.toDataURL('image/png').split(',')[1];
 });
 let revision=1;
 await page.route('**/api/review-wire-fixture.png',route=>route.fulfill({contentType:'image/png',body:Buffer.from(image,'base64')}));
 await page.route('**/api/projects/*/review',route=>{
   if(route.request().method()==='PUT'){
     const body=route.request().postDataJSON();
     assert.equal(body.expected_revision,String(revision));
     wireReview=body.circuit;revision++;
   }
   return route.fulfill({json:{circuit:wireReview,revision:String(revision)}});
 });
 await page.getByRole('button',{name:'Saved review',exact:true}).click();
 const review=page.getByRole('dialog',{name:'Review circuit',exact:true});
 await review.getByRole('tab',{name:/^Components/}).click();
 await page.keyboard.press('v');
 const pin=ref=>review.getByRole('button',{name:`${ref} pin 1`,exact:true});
 const legend=review.getByRole('complementary',{name:'Nets and wiring flags'});
 const clk=count=>legend.getByRole('button',{name:`CLK ${count} pins`,exact:true});
 await clk(2).hover();
 assert.equal(await pin('R2').getAttribute('data-net-highlight'),'highlighted');
 assert.equal(await pin('R4').getAttribute('data-net-highlight'),'dimmed');
 assert.equal(await pin('R3').locator('circle').last().getAttribute('fill'),'#f59e0b');
 await pin('R1').click();
 await page.keyboard.press('Escape');
 assert(await review.isVisible());
 assert.equal(await review.getByRole('region',{name:'Selected net actions'}).count(),0);
 await pin('R1').click();await pin('R3').click();
 await review.getByRole('button',{name:'Connect',exact:true}).click();await clk(4).waitFor();
 await review.getByRole('button',{name:'Undo',exact:true}).click();await clk(2).waitFor();
 await pin('R1').click();await pin('R3').click();
 await page.keyboard.press('c');await clk(4).waitFor();
 await page.keyboard.press('Control+z');await clk(2).waitFor();
 await page.keyboard.press('Control+Shift+z');await clk(4).waitFor();
 await page.keyboard.press('x');
 const sheet=await review.getByAltText('Source schematic for fixing').boundingBox();
 await page.mouse.click(sheet.x+sheet.width*.4,sheet.y+sheet.height*.25);
 await legend.getByRole('button',{name:'SPLIT_1 1 pins',exact:true}).waitFor();
 await pin('R4').click();
 await review.getByRole('button',{name:'Disconnect pin from net',exact:true}).click();
 await clk(2).click();
 await review.getByLabel('Net name',{exact:true}).fill('CPU_CLK');
 await review.getByRole('button',{name:'Rename net',exact:true}).click();
 await review.getByRole('button',{name:'Save review',exact:true}).click();
 await review.getByText('Review saved. Reopen it from Saved review.').waitFor();
 await review.getByRole('button',{name:'Close dialog'}).click();
 await page.getByRole('button',{name:'Saved review',exact:true}).click();
 await review.waitFor();
 await page.keyboard.press('v');
 await legend.getByRole('button',{name:'CPU_CLK 2 pins',exact:true}).waitFor();
 await review.getByRole('button',{name:'Close dialog'}).click();
 await page.unroute('**/api/projects/*/review');
 await page.unroute('**/api/review-wire-fixture.png');

 await page.locator('.tab-btn').filter({hasText:/^Nets/}).click();
 await page.getByTitle('Download in chosen format').click();
 await page.getByRole('button',{name:/PCB autorouter Specctra DSN/}).click();
 await page.getByRole('dialog',{name:'Export PCB and Specctra DSN',exact:true}).waitFor();
 for(const width of [1440,390]){await page.setViewportSize({width,height:844});await page.screenshot({path:path.join(output,`pcb-export-${width}.png`),fullPage:true});const box=await page.getByRole('dialog').boundingBox();assert(box.x>=0&&box.x+box.width<=width);}
 await page.keyboard.press('Escape');
 await page.setViewportSize({width:390,height:844});await page.getByRole('button',{name:'Account menu'}).click();await page.getByRole('button',{name:'Link GitHub account',exact:true}).click();await page.getByRole('dialog',{name:'Connect GitHub',exact:true}).waitFor();await page.screenshot({path:path.join(output,'github-dialog-390.png'),fullPage:true});await page.keyboard.press('Escape');
 // Empty workspace uses the same real UI with a read-only project-list fixture.
 const emptyPage=await context.newPage();await emptyPage.route('**/api/projects',route=>route.request().method()==='GET'?route.fulfill({json:[]}):route.continue());await emptyPage.goto(base,{waitUntil:'domcontentloaded'});await emptyPage.getByRole('button',{name:'Create your first project',exact:true}).waitFor();await emptyPage.screenshot({path:path.join(output,'empty-workspace.png'),fullPage:true});await emptyPage.close();
 assert.deepEqual(errors,[],'Browser runtime errors');console.log('PASS: live session, 9 workspace widths, 6 welcome widths, mobile panels, command palette, project dialog, focus mode, prompt presets, persistent light theme, view tabs, reviewed-circuit gates (fixture), live PCB dialog, GitHub dialog, empty workspace (fixture); no browser errors.');
 await browser.close();
})().catch(error=>{console.error(error);process.exit(1);});
