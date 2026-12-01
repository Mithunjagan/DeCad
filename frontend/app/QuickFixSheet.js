'use client';
import {useEffect,useMemo,useRef,useState} from 'react';
import {connectPins,disconnectPin,deleteWire,renameNet,movePin,setValue,addPart,nextRef,sheetGeometry,netlistText,lowConfidence,reviewQueue} from './quick-fix.mjs';
import {reviewFlags} from './review-flags.mjs';
import styles from './CircuitReview.module.css';

const MODES=[['connect','Connect','C','Click a pin, then the pin it should join. Connecting two nets merges them.'],
 ['disconnect','Disconnect','D','Click a pin to remove it from its net.'],
 ['wire','Delete wire','W','Click a wire segment; its net splits where the wire was.'],
 ['edit','Edit','E','Click a pin to type its net (Enter moves the pin, Shift+Enter renames the whole net), or a part tag to change its value. Double-click works in any mode.'],
 ['add','Add part','A','Click where the missed part sits on the sheet.']];
const PIN_COUNTS={R:2,C:2,L:2,D:2,F:2,Y:2,Q:3,S:2,SW:2};
const hue=i=>`hsl(${(i*137.5)%360} 70% 42%)`;

function Popover({at,children,onClose}){
 const ref=useRef(null);
 useEffect(()=>{ref.current?.querySelector('input,select')?.focus();},[]);
 return <div ref={ref} className={styles.quickPopover} style={{left:`${Math.min(at[0],78)}%`,top:`${Math.min(at[1],82)}%`}} onKeyDown={e=>{if(e.key==='Escape'){e.stopPropagation();onClose();}}} onClick={e=>e.stopPropagation()}>{children}</div>;
}

export default function QuickFixSheet({circuit,update,undo,canUndo,sourceUrl,busy,request,page=1,pages=[],onPage,packageLimits,onPart,onNet}){
 const [mode,setMode]=useState('connect'),[pending,setPending]=useState(null),[popover,setPopover]=useState(null);
 const [zoom,setZoom]=useState(1),[width,setWidth]=useState(null),[issue,setIssue]=useState(null),[note,setNote]=useState('');
 const [suggestions,setSuggestions]=useState([]),viewport=useRef(null);
 const meta=circuit.image_metadata||{};
 const geometry=useMemo(()=>{
  const g=sheetGeometry(circuit,page),hidden=new Set(meta.deleted_wires||[]);
  const manual=(meta.manual_anchors||[]).filter(a=>(a.page||1)===page&&circuit.components.some(c=>c.ref===a.ref));
  return {...g,wires:g.wires.filter(w=>!hidden.has(w.id)),pins:[...g.pins,...manual.map(a=>({ref:a.ref,pin:String(a.pin),at:a.at,physical:null,manual:true}))]};
 },[circuit,page]);
 const pageMeta=meta.pages?.find(p=>p.page===page)?.metadata||meta;
 const size=pageMeta.source_size||[pageMeta.width,pageMeta.height];
 const aspect=size?.[0]&&size?.[1]?size[0]/size[1]:null;
 const netIndex=useMemo(()=>{const m=new Map();circuit.nets.forEach((n,i)=>n.nodes.forEach(p=>m.set(`${p.ref}\u0000${p.pin}`,i)));return m;},[circuit.nets]);
 const weak=useMemo(()=>lowConfidence(circuit),[circuit]);
 const flags=useMemo(()=>reviewFlags(circuit,geometry,page,packageLimits),[circuit,geometry,page,packageLimits]);
 const queue=useMemo(()=>reviewQueue(circuit,geometry,weak,netIndex,undefined,flags),[circuit,geometry,weak,netIndex,flags]);
 const focus=queue.find(item=>item.id===issue)||queue[0];
 const pinNet=p=>netIndex.get(`${p.ref}\u0000${p.pin}`)??-1;
 const selectedNet=pending?pinNet(pending):popover?.kind==='net'?popover.net:-1;
 // Keep markers a constant on-screen size whatever the zoom.
 const scale=width&&size?.[0]?width*zoom/size[0]:.1;
 const px=v=>v/scale,toXY=([x,y])=>[x*size[0]/100,y*size[1]/100];
 useEffect(()=>{
  const el=viewport.current;if(!el||!aspect)return;
  const measure=()=>setWidth(Math.max(200,Math.min(el.clientWidth-16,(el.clientHeight-16)*aspect)));
  measure();const observer=new ResizeObserver(measure);observer.observe(el);return()=>observer.disconnect();
 },[aspect]);
 useEffect(()=>{
  const onKey=e=>{
   if(e.target.closest?.('input,select,textarea'))return;
   const hit=MODES.find(([,,k])=>k.toLowerCase()===e.key.toLowerCase());
   if(hit&&!e.ctrlKey&&!e.metaKey){setMode(hit[0]);setPending(null);setPopover(null);e.preventDefault();}
   else if(e.key==='Escape'){setPending(null);setPopover(null);}
   else if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'&&canUndo){undo();e.preventDefault();}
   else if(!busy&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&e.key.toLowerCase()==='n'){jump();e.preventDefault();}
  };
  window.addEventListener('keydown',onKey);return()=>window.removeEventListener('keydown',onKey);
 });
 const say=setNote;
 const clickPin=(p,event)=>{
  event.stopPropagation();if(busy)return;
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
  event.stopPropagation();if(busy||mode!=='wire')return;
  const next=deleteWire(circuit,geometry,w.id);
  update({...next,image_metadata:{...next.image_metadata,deleted_wires:[...(meta.deleted_wires||[]),w.id]}});
  say(next===circuit?'Wire hidden; the net stays connected through other wires.':'Wire deleted; the net was split.');
 };
 const clickPart=(part,event)=>{
  event.stopPropagation();if(busy)return;
  const c=circuit.components.find(x=>x.ref===part.ref);if(!c)return;
  setPopover({kind:'value',ref:c.ref,at:part.at,value:c.value});
 };
 const clickSheet=event=>{
  if(busy)return;setPending(null);
  if(mode!=='add'){setPopover(null);return;}
  const box=event.currentTarget.getBoundingClientRect();
  const at=[(event.clientX-box.left)/box.width*100,(event.clientY-box.top)/box.height*100];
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
  if(!queue.length)return;
  const index=(queue.findIndex(item=>item.id===issue)+1)%queue.length,item=queue[index];
  setIssue(item.id);setPending(null);setPopover(null);
  if(!item.at)return;
  setZoom(z=>Math.max(z,4));
  requestAnimationFrame(()=>{
   const el=viewport.current,stage=el?.firstElementChild;if(!stage)return;
   el.scrollTo({left:item.at[0]/100*stage.offsetWidth-el.clientWidth/2,top:item.at[1]/100*stage.offsetHeight-el.clientHeight/2,behavior:'smooth'});
  });
 };
 const download=()=>{const blob=new Blob([netlistText(circuit)],{type:'text/plain'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='review-netlist.txt';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
 const links=(meta.manual_links||[]).filter(l=>(l.page||1)===page).map((l,i)=>{const a=geometry.pins.find(p=>p.ref===l.a.ref&&p.pin===String(l.a.pin)),b=geometry.pins.find(p=>p.ref===l.b.ref&&p.pin===String(l.b.pin));return a&&b?{i,a:a.at,b:b.at}:null;}).filter(Boolean);
 return <div className={styles.quickFix}>
  <div className={styles.quickTools} role="toolbar" aria-label="Sheet fix tools">
   {MODES.map(([key,label,shortcut,help])=><button key={key} aria-pressed={mode===key} title={`${help} (${shortcut})`} disabled={busy} onClick={()=>{setMode(key);setPending(null);setPopover(null);}}>{label} <kbd>{shortcut}</kbd></button>)}
   <span className={styles.quickSep}/>
   <button disabled={busy||!canUndo} onClick={undo} title="Undo (Ctrl+Z)">Undo</button>
   <button disabled={busy||!queue.length} onClick={jump} title="Next flag (N)">Next flag <kbd>N</kbd> <span className={styles.quickCount}>{queue.length}</span></button>
   {pages.length>1&&<label>Page <select aria-label="Fix sheet page" value={page} onChange={e=>{onPage(+e.target.value);setIssue(null);setPending(null);setPopover(null);}}>{pages.map(p=><option key={p}>{p}</option>)}</select></label>}
   <span className={styles.quickSep}/>
   <button aria-label="Zoom out" onClick={()=>setZoom(z=>Math.max(1,z/1.5))}>−</button><button onClick={()=>{setZoom(1);viewport.current?.scrollTo(0,0);}}>Fit</button><button aria-label="Zoom in" onClick={()=>setZoom(z=>Math.min(16,z*1.5))}>+</button><span className={styles.hint}>{Math.round(zoom*100)}%</span>
  </div>
  <p className={styles.quickNote} role="status" aria-live="polite">{note||MODES.find(m=>m[0]===mode)[3]}</p>
  {focus&&<div className={styles.flagReason} aria-live="polite">
   <span>{focus.text}</span>
   {focus.ref&&<button onClick={()=>onPart(focus.ref)}>Open {focus.ref}</button>}
   {focus.net&&<button onClick={()=>onNet(focus.net)}>Open net</button>}
  </div>}
  {!sourceUrl||!size?.[0]?<p className={styles.hint}>Open the source image to fix parts and pins on the sheet.</p>:<div className={styles.quickBody}>
   <div ref={viewport} className={styles.quickViewport} onWheel={e=>{if(!e.ctrlKey)return;e.preventDefault();setZoom(z=>Math.min(16,Math.max(1,z*(e.deltaY<0?1.2:1/1.2))));}}>
    <div className={styles.quickStage} style={width?{width:Math.round(width*zoom)}:undefined} onClick={clickSheet} data-mode={mode}>
     <img src={sourceUrl} alt="Source schematic for fixing" draggable={false}/>
     <svg viewBox={`0 0 ${size[0]} ${size[1]}`} preserveAspectRatio="none" aria-label="Recognized pins and wires">
      {geometry.wires.map(w=>{const [x1,y1]=toXY(w.a),[x2,y2]=toXY(w.b),active=selectedNet>=0&&geometry.pins.some(p=>p.physical===w.physical&&pinNet(p)===selectedNet);
       return <g key={w.id} className={styles.quickWire} onClick={e=>clickWire(w,e)}><line x1={x1} y1={y1} x2={x2} y2={y2} stroke="transparent" strokeWidth={px(10)}/><line x1={x1} y1={y1} x2={x2} y2={y2} stroke={active?'#0a84ff':mode==='wire'?'#7a8794':'#7a879466'} strokeWidth={px(active?3:1.6)}/></g>;})}
      {links.map(l=>{const [x1,y1]=toXY(l.a),[x2,y2]=toXY(l.b);return <line key={`m${l.i}`} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#16a34a" strokeWidth={px(2.5)} strokeDasharray={`${px(6)} ${px(4)}`} pointerEvents="none"/>;})}
      {geometry.parts.map(part=>{const [x,y]=toXY(part.at),c=circuit.components.find(q=>q.ref===part.ref),low=weak.parts.has(part.ref);
       return <g key={part.ref} className={styles.quickPart} onClick={e=>clickPart(part,e)}><rect x={x-px(4)} y={y-px(15)} width={px(Math.max(40,(part.ref.length+String(c?.value||'').length)*7+14))} height={px(18)} rx={px(3)} fill={low?'#fff4d6':'#ffffffd9'} stroke={low?'#d18a19':'#1f6feb'} strokeWidth={px(1.2)}/><text x={x} y={y} fontSize={px(12)} fill="#0b2545">{part.ref} {c?.value}</text></g>;})}
      {geometry.pins.map(p=>{const [x,y]=toXY(p.at),index=pinNet(p),low=weak.isPin(p.ref,p.pin),chosen=pending&&pending.ref===p.ref&&pending.pin===p.pin,inNet=selectedNet>=0&&index===selectedNet,isFocus=focus&&focus.ref===p.ref&&focus.pin===p.pin;
       return <g key={`${p.ref}:${p.pin}`} className={styles.quickPin} onClick={e=>clickPin(p,e)} onDoubleClick={e=>{e.stopPropagation();if(!busy)openPin(p);}}>
        <circle cx={x} cy={y} r={px(11)} fill="transparent"/>
        {(low||isFocus)&&<circle cx={x} cy={y} r={px(9)} fill="none" stroke={isFocus?'#e11d48':'#f59e0b'} strokeWidth={px(2.5)}/>}
        <circle cx={x} cy={y} r={px(chosen||inNet?6:4.5)} fill={index<0?'#fff':chosen?'#e11d48':inNet?'#0a84ff':hue(index)} stroke={index<0?'#dc2626':'#0b2545'} strokeWidth={px(index<0?2:1)}/>
        <title>{`${p.ref}.${p.pin} · ${index<0?'unconnected':circuit.nets[index].name}${low?' · low confidence':''}`}</title>
       </g>;})}
     </svg>
     {popover?.kind==='value'&&<Popover at={popover.at} onClose={()=>setPopover(null)}><form onSubmit={e=>{e.preventDefault();update(setValue(circuit,popover.ref,popover.value.trim()||'UNKNOWN'));say(`${popover.ref} value set to ${popover.value.trim()}.`);setPopover(null);}}>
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
   <aside className={styles.quickNetlist} aria-label="Live netlist">
    <div><strong>Live netlist</strong><span>{circuit.components.length} parts · {circuit.nets.length} nets · {weak.pins.size+weak.parts.size} low-confidence</span></div>
    <pre>{netlistText(circuit)}</pre>
    <button onClick={download}>Download netlist</button>
   </aside>
  </div>}
 </div>;
}
