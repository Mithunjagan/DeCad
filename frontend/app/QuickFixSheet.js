'use client';
import {useEffect,useMemo,useRef,useState} from 'react';
import {connectPins,disconnectPin,deleteWire,renameNet,movePin,setValue,addPart,nextRef,sheetGeometry,netlistText,lowConfidence,reviewQueue} from './quick-fix.mjs';
import {mergeNets, renameComponent, removeComponent} from './review-model.mjs';
import {acceptReviewFlag, addICBody, assignWireEnd, bodySide, deleteObservedPin, pinsBetween, renumberPins} from './bulk-review.mjs';
import {reviewFlags} from './review-flags.mjs';
import {mergeLabelPins, netByPhysicalRoot, sheetNetLabel, wiringFlagOrder} from './wiring-review.mjs';
import styles from './CircuitReview.module.css';

const MODES=[['connect','Connect','C','Click a pin, then the pin it should join. Connecting two nets merges them.'],
 ['disconnect','Disconnect','D','Click a pin to remove it from its net.'],
 ['wire','Delete wire','W','Click a wire segment; its net splits where the wire was.'],
 ['edit','Edit','E','Click a pin to type its net (Enter moves the pin, Shift+Enter renames the whole net), or a part tag to change its value. Double-click works in any mode.'],
 ['add','Add part','A','Click where the missed part sits on the sheet.'],
 ['renumber','Renumber IC side','R','Select the first and last pin along one IC side.'],
 ['box','Box missing IC','B','Drag a box around the missing IC body.'],
 ['nets','Nets','V','Click a wire, pin or net name, then choose the net to merge into it.']];
const PIN_COUNTS={R:2,C:2,L:2,D:2,F:2,Y:2,Q:3,S:2,SW:2};
const hue=i=>`hsl(${(i*137.507764)%360} 70% 42%)`;

function Popover({at,children,onClose}){
 const ref=useRef(null);
 useEffect(()=>{ref.current?.querySelector('input,select')?.focus();},[]);
 return <div ref={ref} className={styles.quickPopover} style={{left:`${Math.min(at[0],78)}%`,top:`${Math.min(at[1],82)}%`}} onKeyDown={e=>{if(e.key==='Escape'){e.stopPropagation();onClose();}}} onClick={e=>e.stopPropagation()}>{children}</div>;
}

export default function QuickFixSheet({circuit,update,undo,canUndo,sourceUrl,busy,request,page=1,pages=[],onPage,packageLimits,onPart,onNet}){
 const [mode,setMode]=useState('connect'),[pending,setPending]=useState(null),[popover,setPopover]=useState(null);
 const [zoom,setZoom]=useState(1),[width,setWidth]=useState(null),[issue,setIssue]=useState(null),[note,setNote]=useState('');
 const [suggestions,setSuggestions]=useState([]),viewport=useRef(null);
 const [draw,setDraw]=useState(null),drag=useRef(null),[assignRef,setAssignRef]=useState(null);
 const [image,setImage]=useState(null),[mergeFrom,setMergeFrom]=useState(null),[mergeLabel,setMergeLabel]=useState('');
 const selectMode=key=>{setMode(key);setPending(null);setPopover(null);setAssignRef(null);setMergeFrom(null);setNote('');};
 const meta=circuit.image_metadata||{};
 const geometry=useMemo(()=>{
  const g=sheetGeometry(circuit,page),hidden=new Set(meta.deleted_wires||[]);
  const manual=(meta.manual_anchors||[]).filter(a=>(a.page||1)===page&&circuit.components.some(c=>c.ref===a.ref));
  const manualPins=manual.map(a=>({ref:a.ref,pin:String(a.pin),at:a.at,physical:null,manual:true,
   body:g.bodies.find(b=>b.ref===a.ref)?.bounds}));
  const manualKeys=new Set(manualPins.map(p=>JSON.stringify([p.ref,p.pin])));
  const pins=[...g.pins.filter(p=>!manualKeys.has(JSON.stringify([p.ref,p.pin]))),...manualPins].map(p=>({...p,side:bodySide(p.at,p.body,p.direction)}));
  return {...g,page,wires:g.wires.filter(w=>!hidden.has(w.id)),pins};
 },[circuit,page]);
 const pageMeta=meta.pages?.find(p=>p.page===page)?.metadata||meta;
 const size=pageMeta.source_size||(pageMeta.width&&pageMeta.height?[pageMeta.width,pageMeta.height]:
  image?.url===sourceUrl?image.size:null);
 const canDraw=!!sourceUrl&&!!size?.[0];
 const aspect=size?.[0]&&size?.[1]?size[0]/size[1]:null;
 const netIndex=useMemo(()=>{const m=new Map();circuit.nets.forEach((n,i)=>n.nodes.forEach(p=>m.set(`${p.ref}\u0000${p.pin}`,i)));return m;},[circuit.nets]);
 const weak=useMemo(()=>lowConfidence(circuit),[circuit]);
 const flags=useMemo(()=>reviewFlags(circuit,geometry,page,packageLimits),[circuit,geometry,page,packageLimits]);
 const queue=useMemo(()=>reviewQueue(circuit,geometry,weak,netIndex,undefined,flags),[circuit,geometry,weak,netIndex,flags]);
 const wiringFlags=useMemo(()=>wiringFlagOrder(flags),[flags]);
 const activeQueue=mode==='nets'?wiringFlags:queue;
 const focus=activeQueue.find(item=>item.id===issue)||activeQueue[0];
 const roots=useMemo(()=>netByPhysicalRoot(circuit,geometry.pins,pageMeta,page),[circuit,geometry.pins,pageMeta,page]);
 const sheetNetIndexes=useMemo(()=>new Set([...roots.values(),...geometry.pins.map(p=>netIndex.get(`${p.ref}\u0000${p.pin}`))]),[geometry.pins,netIndex,roots]);
 const legend=useMemo(()=>circuit.nets.map((net,index)=>({net,index,onSheet:sheetNetIndexes.has(index)}))
  .sort((a,b)=>Number(b.onSheet)-Number(a.onSheet)||a.net.name.localeCompare(b.net.name)),[circuit.nets,sheetNetIndexes]);
 const labelChoices=useMemo(()=>[...new Set([...circuit.nets.map(n=>sheetNetLabel(circuit,n.name,page)),
  ...(pageMeta.external_labels||[]).map(label=>label.text?.trim())].filter(Boolean))].sort(),[circuit,page,pageMeta]);
 const pinNet=p=>netIndex.get(`${p.ref}\u0000${p.pin}`)??-1;
 const selectedNet=mode==='nets'?circuit.nets.indexOf(mergeFrom):pending?pinNet(pending):popover?.kind==='net'?popover.net:-1;
 // Keep markers a constant on-screen size whatever the zoom.
 const scale=width&&size?.[0]?width*zoom/size[0]:.1;
 const px=v=>v/scale,toXY=([x,y])=>[x*size[0]/100,y*size[1]/100];
 useEffect(()=>{
  const el=viewport.current;if(!el||!aspect)return;
  const measure=()=>setWidth(Math.max(200,Math.min(el.clientWidth-16,(el.clientHeight-16)*aspect)));
  measure();const observer=new ResizeObserver(measure);observer.observe(el);return()=>observer.disconnect();
 },[aspect,sourceUrl]);
 useEffect(()=>{
  const onKey=e=>{
   if(busy||e.defaultPrevented||e.target.closest?.('input,select,textarea,[contenteditable=true]')||
      e.ctrlKey||e.metaKey||e.altKey||e.repeat)return;
   const key=e.key.toLowerCase(),hit=MODES.find(([,,k])=>k.toLowerCase()===key);
   if(key==='escape'&&mode==='nets'&&mergeFrom){setMergeFrom(null);say('Net selection cleared.');e.preventDefault();return;}
   if(hit&&canDraw){selectMode(hit[0]);e.preventDefault();}
   else if(key==='n'){jump();e.preventDefault();}
   else if(key==='enter'&&!e.target.closest?.('button,a,summary')&&focus){accept();e.preventDefault();}
   else if(key==='delete'&&deletable){deleteFlag();e.preventDefault();}
  };
  window.addEventListener('keydown',onKey);return()=>window.removeEventListener('keydown',onKey);
 });
 const say=setNote;
 const livePart=focus?.ref?circuit.components.findIndex(c=>c.ref===focus.ref):-1;
 const deletable=focus?.pin?livePart>=0:livePart>=0&&circuit.components.length>1;
 const accept=()=>{
  update(acceptReviewFlag(circuit,focus));setIssue(null);setPending(null);setPopover(null);say('Flag accepted.');
 };
 const deleteFlag=()=>{
  const next=focus.pin?deleteObservedPin(circuit,focus.ref,focus.pin):removeComponent(circuit,livePart);
  update(acceptReviewFlag(next,focus));setIssue(null);setPending(null);setPopover(null);say(focus.pin?`Deleted ${focus.ref}.${focus.pin}.`:`Deleted ${focus.ref}.`);
 };
 const atEvent=(event,stage)=>{
  const box=stage.getBoundingClientRect();
  return [(event.clientX-box.left)/box.width*100,(event.clientY-box.top)/box.height*100]
   .map(v=>Math.min(100,Math.max(0,v)));
 };
 const boxBounds=([a,b])=>[Math.min(a[0],b[0]),Math.min(a[1],b[1]),Math.max(a[0],b[0]),Math.max(a[1],b[1])];
 const drawStart=e=>{
  if(busy||mode!=='box'||e.button!==0||e.target.closest?.('form,button'))return;
  const at=atEvent(e,e.currentTarget);
  e.currentTarget.setPointerCapture(e.pointerId);drag.current={start:at,x:e.clientX,y:e.clientY};
  setPopover(null);setDraw([at,at]);
 };
 const drawMove=e=>{if(drag.current)setDraw([drag.current.start,atEvent(e,e.currentTarget)]);};
 const drawEnd=e=>{
  if(!drag.current)return;
  const {start,x,y}=drag.current;drag.current=null;setDraw(null);
  if(Math.min(Math.abs(e.clientX-x),Math.abs(e.clientY-y))<6){say('Drag across the IC body to draw a box.');return;}
  const bounds=boxBounds([start,atEvent(e,e.currentTarget)]);
  setPopover({kind:'ic',bounds,at:[bounds[2],bounds[1]],ref:'',value:''});
 };
 const addIC=e=>{
  e.preventDefault();
  try{
   update(addICBody(circuit,{...popover,page}));
   const ref=popover.ref.trim().toUpperCase();
   setPopover(null);setAssignRef(ref);setMode('assign');say(`${ref} added. Click a wire end and confirm its pin and net.`);
  }catch(err){say(err.message);}
 };
 const openAssignment=(at,physical,direct=-1)=>{
  const indices=new Set(physical==null?[]:geometry.pins.filter(p=>p.physical===physical).map(pinNet).filter(i=>i>=0));
  const index=direct>=0?direct:indices.size===1?indices.values().next().value:-1;
  setPopover({kind:'assign',at,pin:'',name:circuit.nets[index]?.name||''});
 };
 const saveAssignment=e=>{
  e.preventDefault();
  try{
   const next=assignWireEnd(circuit,{ref:assignRef,page,at:popover.at,pin:popover.pin,net:popover.name});
   update(next);say(`Connected ${assignRef}.${popover.pin.trim()} to ${popover.name.trim()}. Click the next wire end.`);
   setPopover(null);
  }catch(err){say(err.message);}
 };
 const pickRange=p=>{
  if(!p.body){say('Choose a pin with a located IC body.');return;}
  if(!pending){setPending(p);say(`${p.ref}.${p.pin} selected. Click the last pin on this side.`);return;}
  try{
   const pins=pinsBetween(geometry.pins,pending,p);
   setPopover({kind:'range',at:p.at,ref:p.ref,pins,first:'',last:''});
   setPending(null);
  }catch(err){say(err.message);}
 };
 const applyRange=e=>{
  e.preventDefault();
  try{
   update(renumberPins(circuit,popover.ref,popover.pins,popover.first,popover.last));
   say(`Renumbered ${popover.pins.length} pins on ${popover.ref}.`);setPopover(null);
  }catch(err){say(err.message);}
 };
 const pickMergeNet=index=>{
  if(index==null||index<0){say('Choose a wire or pin with an assigned net.');return;}
  const clicked=circuit.nets[index];
  if(selectedNet<0){setMergeFrom(clicked);say(`${clicked.name} selected. Click the net to merge into it.`);return;}
  setMergeFrom(null);
  if(selectedNet===index){say('Net selection cleared.');return;}
  update(mergeNets(circuit,index,selectedNet));
  say(`Merged ${clicked.name} into ${mergeFrom.name}.`);
 };
 const applyLabelMerge=event=>{
  event.preventDefault();
  const label=mergeLabel.trim(),next=mergeLabelPins(circuit,label,page);
  if(next===circuit){say(label?'No additional pins found with that label.':'Enter the net label printed on the sheet.');return;}
  update(next);setMergeFrom(null);say(`Updated pins for ${label}.`);
 };
 const clickPin=(p,event)=>{
  event.stopPropagation();if(busy)return;
  if(mode==='nets'){pickMergeNet(pinNet(p));return;}
  if(mode==='renumber'){pickRange(p);return;}
  if(mode==='assign'){openAssignment(p.at,p.physical,pinNet(p));return;}
  if(mode==='box')return;
  if(mode==='connect'){
   if(!pending){setPending(p);say(`${p.ref}.${p.pin} selected. Click the pin it connects to.`);return;}
   if(pending.ref===p.ref&&pending.pin===p.pin){setPending(null);return;}
   const next=connectPins(circuit,pending,p);
   update({...next,image_metadata:{...next.image_metadata,manual_links:[...(meta.manual_links||[]),{page,a:{ref:pending.ref,pin:pending.pin},b:{ref:p.ref,pin:p.pin}}]}});
   say(`Connected ${pending.ref}.${pending.pin} to ${p.ref}.${p.pin}.`);
   setPending(event.shiftKey?pending:null);
  }else if(mode==='disconnect'){
   if(pinNet(p)<0){say(`${p.ref}.${p.pin} is already unconnected.`);return;}
   const next=disconnectPin(circuit,p.ref,p.pin);
   const links=(meta.manual_links||[]).filter(l=>![l.a,l.b].some(q=>q.ref===p.ref&&String(q.pin)===p.pin));
   update({...next,image_metadata:{...next.image_metadata,manual_links:links}});say(`Disconnected ${p.ref}.${p.pin}.`);
  }else if(mode==='edit')openPin(p);
 };
 const openPin=p=>{const index=pinNet(p);setPending(null);setPopover({kind:'net',ref:p.ref,pin:p.pin,net:index,at:p.at,name:index<0?'':circuit.nets[index].name});};
 const applyNet=(whole)=>{
  const p=popover,name=p.name.trim();
  const next=whole&&p.net>=0?renameNet(circuit,p.net,name):movePin(circuit,p.ref,p.pin,name);
  if(next===circuit)say(name?'Nothing changed.':'Type a net name.');
  else{update(next);say(whole?`Net renamed to ${name}${circuit.nets.some(n=>n.name===name)?' (merged with the existing net)':''}.`:`${p.ref}.${p.pin} moved to ${name}.`);}
  setPopover(null);
 };
 const clickWire=(w,event)=>{
  if(busy)return;
  if(mode==='nets'){
   event.stopPropagation();
   if(roots.get(w.physical)===null)say('This trace contains pins from different nets. Choose a pin or a net name.');
   else pickMergeNet(roots.get(w.physical));
   return;
  }
  if(mode==='assign'){
   const stage=event.currentTarget.closest('svg').parentElement;
   const box=stage.getBoundingClientRect(),at=atEvent(event,stage);
   const distance=p=>Math.hypot((at[0]-p[0])*box.width/100,(at[1]-p[1])*box.height/100);
   const end=distance(w.a)<=distance(w.b)?w.a:w.b;
   event.stopPropagation();
   if(distance(end)<=16)openAssignment(end,w.physical);
   else say('Click the end of the wire where it meets the IC.');
   return;
  }
  if(busy||mode!=='wire')return;
  event.stopPropagation();
  const next=deleteWire(circuit,geometry,w.id);
  update({...next,image_metadata:{...next.image_metadata,deleted_wires:[...(meta.deleted_wires||[]),w.id]}});
  say(next===circuit?'Wire hidden; the net stays connected through other wires.':'Wire deleted; the net was split.');
 };
 const clickPart=(part,event)=>{
  if(['assign','box','renumber','nets'].includes(mode))return;
  event.stopPropagation();if(busy)return;
  const c=circuit.components.find(x=>x.ref===part.ref);if(!c)return;
  setPopover({kind:'value',ref:c.ref,newRef:c.ref,at:part.at,value:c.value});
 };
 const clickSheet=event=>{
  if(busy||mode==='box')return;
  const at=atEvent(event,event.currentTarget);
  if(mode==='assign'){openAssignment(at,null);return;}
  if(mode==='nets'&&mergeFrom){setMergeFrom(null);say('Net selection cleared.');return;}
  setPending(null);
  if(mode!=='add'){setPopover(null);return;}
  setPopover({kind:'add',at,ref:'',value:'',pins:''});setSuggestions([]);
 };
 useEffect(()=>{
  if(popover?.kind!=='add'||String(popover.value).length<2)return;
  let live=true;const t=setTimeout(()=>request(`/catalog/parts?q=${encodeURIComponent(popover.value)}`).then(r=>r.json()).then(j=>{if(live)setSuggestions(j.items||[]);}).catch(()=>{}),180);
  return()=>{live=false;clearTimeout(t);};
 },[popover?.kind,popover?.value,request]);
 const applyAdd=()=>{
  const p=popover,count=Math.max(0,Math.min(200,parseInt(p.pins,10)||0)),ref=p.ref.trim().toUpperCase();
  if(!/^[A-Z][A-Z0-9_]*\d+$/.test(ref)){say('Enter a reference such as U12 or R7.');return;}
  if(circuit.components.some(c=>c.ref===ref)){say(`${ref} already exists. Pick another reference.`);return;}
  const pins=Array.from({length:count},(_,i)=>String(i+1));
  const next=addPart(circuit,{ref,value:p.value.trim().toUpperCase()||'UNKNOWN',x:p.at[0]/100,y:p.at[1]/100,pins});
  // Lay out clickable pin anchors in a small grid at the click so the part can be wired at once.
  const perRow=Math.min(10,Math.max(1,count)),gap=1.1;
  const anchors=pins.map((pin,i)=>({page,ref,pin,at:[p.at[0]+(i%perRow-(perRow-1)/2)*gap,p.at[1]+1.4+Math.floor(i/perRow)*1.6]}));
  update({...next,image_metadata:{...next.image_metadata,manual_anchors:[...(meta.manual_anchors||[]),...anchors]}});
  setPopover(null);setMode('connect');say(`Added ${ref}. Its ${count} pins are under the click; connect them with C.`);
 };
 const jump=()=>{
  if(!activeQueue.length)return;
  const index=(activeQueue.findIndex(item=>item.id===issue)+1)%activeQueue.length;
  locateFlag(activeQueue[index]);
 };
 const locateFlag=item=>{
  setIssue(item.id);setPending(null);setPopover(null);setMergeFrom(null);
  viewport.current?.focus({preventScroll:true});
  if(!item.at)return;
  setZoom(z=>Math.max(z,4));
  requestAnimationFrame(()=>{
   const el=viewport.current,stage=el?.firstElementChild;if(!stage)return;
   el.scrollTo({left:item.at[0]/100*stage.offsetWidth-el.clientWidth/2,top:item.at[1]/100*stage.offsetHeight-el.clientHeight/2,behavior:'smooth'});
  });
 };
 const download=()=>{const blob=new Blob([netlistText(circuit)],{type:'text/plain'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='review-netlist.txt';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
 const links=(meta.manual_links||[]).filter(l=>(l.page||1)===page).map((l,i)=>{const a=geometry.pins.find(p=>p.ref===l.a.ref&&p.pin===String(l.a.pin)),b=geometry.pins.find(p=>p.ref===l.b.ref&&p.pin===String(l.b.pin));return a&&b?{i,a:a.at,b:b.at,net:pinNet(a)===pinNet(b)?pinNet(a):-1}:null;}).filter(Boolean);
 return <div className={styles.quickFix}>
  <div className={styles.quickTools} role="toolbar" aria-label="Sheet fix tools">
   {MODES.map(([key,label,shortcut,help])=><button key={key} aria-pressed={mode===key} title={`${help} (${shortcut})`} disabled={busy||!canDraw} onClick={()=>selectMode(key)}>{label} <kbd>{shortcut}</kbd></button>)}
   {mode==='assign'&&<button disabled={busy} onClick={()=>selectMode('edit')}>Finish assigning {assignRef}</button>}
   <span className={styles.quickSep}/>
   <button disabled={busy||!canUndo} onClick={undo} title="Undo (Ctrl+Z)">Undo</button>
   <button disabled={busy||!activeQueue.length} onClick={jump} title="Next flag (N)">Next flag <kbd>N</kbd> <span className={styles.quickCount}>{activeQueue.length}</span></button>
   {pages.length>1&&<label>Page <select aria-label="Fix sheet page" value={page} onChange={e=>{onPage(+e.target.value);setIssue(null);selectMode(mode==='nets'?'nets':'connect');}}>{pages.map(p=><option key={p}>{p}</option>)}</select></label>}
   <span className={styles.quickSep}/>
   <button aria-label="Zoom out" onClick={()=>setZoom(z=>Math.max(1,z/1.5))}>−</button><button onClick={()=>{setZoom(1);viewport.current?.scrollTo(0,0);}}>Fit</button><button aria-label="Zoom in" onClick={()=>setZoom(z=>Math.min(16,z*1.5))}>+</button><span className={styles.hint}>{Math.round(zoom*100)}%</span>
  </div>
  <p className={styles.quickNote} role="status" aria-live="polite">{note||(mode==='assign'?'Click a wire end to assign an IC pin.':MODES.find(m=>m[0]===mode)[3])}</p>
  {focus&&<div className={styles.flagReason} aria-live="polite">
   <span>{focus.text}</span>
   {focus.ref&&<button onClick={()=>onPart(focus.ref)}>Open {focus.ref}</button>}
   {focus.net&&<button onClick={()=>onNet(focus.net)}>Open net</button>}
   <button disabled={busy} title="Accept flag (Enter)" onClick={accept}>Accept <kbd>Enter</kbd></button>
   <button disabled={busy||!deletable} onClick={deleteFlag} title="Delete (Del)">{focus.pin?'Delete pin':'Delete part'} <kbd>Del</kbd></button>
  </div>}
  {!sourceUrl?<p className={styles.hint}>Open the source image to fix parts and pins on the sheet.</p>:<div className={styles.quickBody}>
   <div ref={viewport} tabIndex={0} role="region" aria-label="Fix on sheet canvas" className={styles.quickViewport} onWheel={e=>{if(!e.ctrlKey)return;e.preventDefault();setZoom(z=>Math.min(16,Math.max(1,z*(e.deltaY<0?1.2:1/1.2))));}}>
    <div className={styles.quickStage} style={width?{width:Math.round(width*zoom)}:undefined} onClick={clickSheet} data-mode={mode}
     onPointerDown={drawStart} onPointerMove={drawMove} onPointerUp={drawEnd}
     onPointerCancel={()=>{drag.current=null;setDraw(null);}}>
     <img src={sourceUrl} alt="Source schematic for fixing" draggable={false}
      onLoad={e=>setImage({url:sourceUrl,size:[e.currentTarget.naturalWidth,e.currentTarget.naturalHeight]})}/>
     {canDraw&&<svg viewBox={`0 0 ${size[0]} ${size[1]}`} preserveAspectRatio="none" aria-label="Recognized pins and wires">
      {geometry.wires.map(w=>{
       const [x1,y1]=toXY(w.a),[x2,y2]=toXY(w.b),index=roots.get(w.physical);
       const active=selectedNet>=0&&index===selectedNet;
       const color=mode==='nets'&&index!=null?hue(index):active?'#0a84ff':mode==='wire'?'#7a8794':'#7a879466';
       return <g key={w.id} className={styles.quickWire} onClick={e=>clickWire(w,e)}>
        <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="transparent" strokeWidth={px(10)}/>
        <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={color} strokeWidth={px(active?4:mode==='nets'&&index!=null?2.4:1.6)}/>
        {mode==='nets'&&index!=null&&<title>{circuit.nets[index].name}</title>}
       </g>;
      })}
      {links.map(l=>{const [x1,y1]=toXY(l.a),[x2,y2]=toXY(l.b);return <line key={`m${l.i}`} x1={x1} y1={y1} x2={x2} y2={y2} stroke={mode==='nets'?(l.net<0?'#7a879466':hue(l.net)):'#16a34a'} strokeWidth={px(2.5)} strokeDasharray={`${px(6)} ${px(4)}`} pointerEvents="none"/>;})}
      {mode!=='nets'&&geometry.parts.map(part=>{const [x,y]=toXY(part.at),c=circuit.components.find(q=>q.ref===part.ref),low=weak.parts.has(part.ref);
       return <g key={part.ref} className={styles.quickPart} onClick={e=>clickPart(part,e)}><rect x={x-px(4)} y={y-px(15)} width={px(Math.max(40,(part.ref.length+String(c?.value||'').length)*7+14))} height={px(18)} rx={px(3)} fill={low?'#fff4d6':'#ffffffd9'} stroke={low?'#d18a19':'#1f6feb'} strokeWidth={px(1.2)}/><text x={x} y={y} fontSize={px(12)} fill="#0b2545">{part.ref} {c?.value}</text></g>;})}
      {geometry.pins.map(p=>{const [x,y]=toXY(p.at),index=pinNet(p),low=weak.isPin(p.ref,p.pin),chosen=pending&&pending.ref===p.ref&&pending.pin===p.pin,inNet=selectedNet>=0&&index===selectedNet,isFocus=focus&&focus.ref===p.ref&&focus.pin===p.pin;
       return <g key={`${p.ref}:${p.pin}`} className={styles.quickPin} onClick={e=>clickPin(p,e)} onDoubleClick={e=>{e.stopPropagation();if(!busy&&['connect','disconnect','wire','edit'].includes(mode))openPin(p);}}>
        <circle cx={x} cy={y} r={px(11)} fill="transparent"/>
        {(low||isFocus)&&<circle cx={x} cy={y} r={px(9)} fill="none" stroke={isFocus?'#e11d48':'#f59e0b'} strokeWidth={px(2.5)}/>}
        <circle cx={x} cy={y} r={px(chosen||inNet?6:4.5)} fill={index<0?'#fff':chosen?'#e11d48':inNet&&mode!=='nets'?'#0a84ff':hue(index)} stroke={index<0?'#dc2626':'#0b2545'} strokeWidth={px(index<0?2:1)}/>
        <title>{`${p.ref}.${p.pin} · ${index<0?'unconnected':circuit.nets[index].name}${low?' · low confidence':''}`}</title>
       </g>;})}
      {[...geometry.bodies.map(b=>b.bounds),...(draw?[boxBounds(draw)]:[]),...(popover?.kind==='ic'?[popover.bounds]:[])].map(([left,top,right,bottom],i)=>{
       const [x,y]=toXY([left,top]),[w,h]=toXY([right-left,bottom-top]);
       return <rect key={i} x={x} y={y} width={w} height={h} className={styles.drawnBody}/>;
      })}
      {focus?.at&&activeQueue.some(f=>f.id===issue)&&<circle cx={toXY(focus.at)[0]} cy={toXY(focus.at)[1]} r={px(14)} fill="none" stroke="#e11d48" strokeWidth={px(2)} pointerEvents="none"/>}
     </svg>}
     {popover?.kind==='ic'&&<Popover at={popover.at} onClose={()=>setPopover(null)}><form onSubmit={addIC}>
      <label>IC reference<input value={popover.ref} placeholder={nextRef(circuit,'U')} onChange={e=>setPopover({...popover,ref:e.target.value})}/></label>
      <label>Part / value<input value={popover.value} onChange={e=>setPopover({...popover,value:e.target.value})}/></label>
      <button type="submit">Add IC and assign pins</button>
     </form></Popover>}
     {popover?.kind==='assign'&&<Popover at={popover.at} onClose={()=>setPopover(null)}><form onSubmit={saveAssignment}>
      <label>{assignRef} pin number<input value={popover.pin} onChange={e=>setPopover({...popover,pin:e.target.value})}/></label>
      <label>Net at wire end<input list="quick-assign-nets" value={popover.name} onChange={e=>setPopover({...popover,name:e.target.value})}/></label>
      <datalist id="quick-assign-nets">{circuit.nets.map(n=><option key={n.name} value={n.name}/>)}</datalist>
      <button type="submit">Assign pin</button>
     </form></Popover>}
     {popover?.kind==='range'&&<Popover at={popover.at} onClose={()=>setPopover(null)}><form onSubmit={applyRange}>
      <strong>{popover.ref} · {popover.pins.length} pins</strong>
      <label>First pin number<input inputMode="numeric" value={popover.first} onChange={e=>setPopover({...popover,first:e.target.value})}/></label>
      <label>Last pin number<input inputMode="numeric" value={popover.last} onChange={e=>setPopover({...popover,last:e.target.value})}/></label>
      <button type="submit">Fill pin sequence</button>
     </form></Popover>}
     {popover?.kind==='value'&&<Popover at={popover.at} onClose={()=>setPopover(null)}><form onSubmit={e=>{
      e.preventDefault();const ref=popover.newRef.trim().toUpperCase(),index=circuit.components.findIndex(c=>c.ref===popover.ref);
      if(!/^[A-Z][A-Z0-9_]*\d+$/.test(ref)||circuit.components.some((c,i)=>i!==index&&c.ref===ref)){
       say('Enter a valid, unique reference.');return;
      }
      const value=popover.value.trim()||'UNKNOWN';
      if(value.length>200){say('Enter a part value of 1–200 characters.');return;}
      update(setValue(renameComponent(circuit,index,ref),ref,value));say(`Saved ${ref} (${value}).`);setPopover(null);}}>
      <label>Reference<input value={popover.newRef} onChange={e=>setPopover({...popover,newRef:e.target.value})}/></label>
      <label>{popover.ref} value<input value={popover.value} onChange={e=>setPopover({...popover,value:e.target.value})}/></label><button type="submit">Save</button></form>
      <form className={styles.quickPinRow} onSubmit={e=>{e.preventDefault();const pin=String(popover.assignPin||'').trim(),net=String(popover.assignNet||'').trim();if(!pin||!net){say('Enter a pin number and a net name.');return;}
       const next=movePin(circuit,popover.ref,pin,net);if(next===circuit)say(`${popover.ref}.${pin} is already on ${net}.`);else{update(next);say(`${popover.ref}.${pin} connected to ${net}.`);}setPopover({...popover,assignPin:'',assignNet:''});}}>
       <label>Pin<input aria-label={`${popover.ref} pin number`} inputMode="numeric" value={popover.assignPin||''} onChange={e=>setPopover({...popover,assignPin:e.target.value})}/></label>
       <label>to net<input aria-label={`${popover.ref} pin net`} list="quick-nets-part" value={popover.assignNet||''} onChange={e=>setPopover({...popover,assignNet:e.target.value})}/></label>
       <datalist id="quick-nets-part">{circuit.nets.map(n=><option key={n.name} value={n.name}/>)}</datalist>
       <button type="submit">Connect pin</button></form></Popover>}
     {popover?.kind==='net'&&<Popover at={popover.at} onClose={()=>setPopover(null)}><form onSubmit={e=>{e.preventDefault();applyNet(false);}} onKeyDown={e=>{if(e.key==='Enter'&&e.shiftKey){e.preventDefault();applyNet(true);}}}>
      <label>{popover.ref}.{popover.pin} net{popover.net>=0?` (${circuit.nets[popover.net]?.nodes.length} pins)`:' (unconnected)'}<input list="quick-nets" value={popover.name} onFocus={e=>e.target.select()} onChange={e=>setPopover({...popover,name:e.target.value})}/></label>
      <datalist id="quick-nets">{circuit.nets.map(n=><option key={n.name} value={n.name}/>)}</datalist>
      <div className={styles.quickActions}><button type="submit">Move pin <kbd>Enter</kbd></button>{popover.net>=0&&<button type="button" onClick={()=>applyNet(true)}>Rename net <kbd>⇧Enter</kbd></button>}</div></form></Popover>}
     {popover?.kind==='add'&&<Popover at={popover.at} onClose={()=>setPopover(null)}><form onSubmit={e=>{e.preventDefault();applyAdd();}}>
      <label>Reference<input value={popover.ref} placeholder={`${nextRef(circuit,'U')}, ${nextRef(circuit,'R')}…`} onChange={e=>{const ref=e.target.value.toUpperCase(),prefix=(ref.match(/^[A-Z]+/)||[''])[0];setPopover({...popover,ref,pins:!popover.pinsTouched&&PIN_COUNTS[prefix]?String(PIN_COUNTS[prefix]):popover.pins});}}/></label>
      <label>Part / value<input list="quick-catalog" value={popover.value} placeholder="74F240, 1K00…" onChange={e=>{const value=e.target.value,hit=suggestions.find(s=>s.name===value.toUpperCase());setPopover({...popover,value,pins:hit?.pins?String(hit.pins):popover.pins});}}/></label>
      <datalist id="quick-catalog">{suggestions.map(s=><option key={s.name} value={s.name}>{s.pins?`${s.pins} pins`:''}</option>)}</datalist>
      <label>Pins<input inputMode="numeric" value={popover.pins} placeholder="e.g. 20" onChange={e=>setPopover({...popover,pins:e.target.value.replace(/\D/g,''),pinsTouched:true})}/></label>
      <button type="submit">Add part</button></form></Popover>}
    </div>
   </div>
   {mode==='nets'?<aside className={`${styles.quickNetlist} ${styles.wiringPanel}`} aria-label="Nets and wiring flags">
    <form className={styles.labelMerge} onSubmit={applyLabelMerge}>
     <label>Net label on this sheet<input list="sheet-net-labels" value={mergeLabel} onChange={e=>setMergeLabel(e.target.value)}/></label>
     <datalist id="sheet-net-labels">{labelChoices.map(name=><option key={name} value={name}/>)}</datalist>
     <button disabled={busy||!mergeLabel.trim()} type="submit">Merge all pins with this label</button>
    </form>
    <strong>Nets</strong>
    <ul className={styles.wiringList}>
     {legend.map(({net,index,onSheet})=><li key={index}>
      <button disabled={busy} aria-pressed={index===selectedNet} onClick={()=>pickMergeNet(index)}>
       <i aria-hidden="true" style={{background:onSheet?hue(index):'transparent'}}/>{net.name} <small>{net.nodes.length} pins</small>
      </button>
     </li>)}
    </ul>
    <strong>Wiring flags</strong>
    {wiringFlags.length?<ol className={styles.wiringList}>
     {wiringFlags.map(flag=><li key={flag.id}><button disabled={busy} aria-current={focus?.id===flag.id?'true':undefined}
      onClick={()=>locateFlag(flag)}>{flag.text}</button></li>)}
    </ol>:<p className={styles.hint}>No wiring flags on this sheet.</p>}
   </aside>:<aside className={styles.quickNetlist} aria-label="Live netlist">
    <div><strong>Live netlist</strong><span>{circuit.components.length} parts · {circuit.nets.length} nets · {weak.pins.size+weak.parts.size} low-confidence</span></div>
    <pre>{netlistText(circuit)}</pre>
    <button onClick={download}>Download netlist</button>
   </aside>}
  </div>}
 </div>;
}
