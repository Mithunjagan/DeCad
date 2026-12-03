'use client';
import {useEffect,useId,useMemo,useRef,useState} from 'react';
import WorkbenchDialog from './WorkbenchDialog';
import {renameComponent,removeComponent,circuitErrors,editNetEvidence,confirmHotspot,evidenceText,mergeNets,splitPin,electricalWarnings} from './review-model.mjs';
import {componentGeometry,netGeometry,tracedNetGeometry} from './source-net.mjs';
import SourceInspection,{sourceBoxStyle} from './SourceInspection';
import styles from './CircuitReview.module.css';
import QuickFixSheet from './QuickFixSheet';
import {VerificationRibbon,ComparisonImages,useCadProof} from './EngineeringProof';
import {deleteObservedPin,setPartValues} from './bulk-review.mjs';
import {circuitSignature} from './engineering-proof.mjs';

export default function CircuitReviewPanel({initial,source,request,onApply,onOrcad,onClose,busy:externalBusy,projectId,initialRevision}){
 const { _recognitionBackup:backup,_reviewRevision:_,...initialCircuit }=initial;
 const [circuit,setCircuit]=useState(()=>structuredClone({...initialCircuit,nets:initialCircuit.nets||[]}));
 const [error,setError]=useState(''),[reviewed,setReviewed]=useState(false),[preview,setPreview]=useState(null),[sourceError,setSourceError]=useState('');
 const [tab,setTab]=useState(()=>source?'sheet':'components'),[query,setQuery]=useState(''),[activeNet,setActiveNet]=useState(0);
 const [sheetMode,setSheetMode]=useState('connect');
 const [showSource,setShowSource]=useState(false),[zoom,setZoom]=useState(1),[target,setTarget]=useState(projectId?'faculty-xml':'kicad');
 const [bulkRefs,setBulkRefs]=useState([]),[bulkValue,setBulkValue]=useState('');
 const [sourceFocused,setSourceFocused]=useState(false),[compareGenerated,setCompareGenerated]=useState(false);
 const [showRegions,setShowRegions]=useState(true),[showICs,setShowICs]=useState(true);
 const [imageSize,setImageSize]=useState(null),[viewportSize,setViewportSize]=useState(null);
 const [sourceDetail,setSourceDetail]=useState(null),[selectedComponent,setSelectedComponent]=useState(null);
 const [raw,setRaw]=useState(''),[rawDirty,setRawDirty]=useState(false);
 const [history,setHistory]=useState([]),[future,setFuture]=useState([]);
 const [sourcePage,setSourcePage]=useState(1),[rasterPreview,setRasterPreview]=useState(null),[hotspotLimit,setHotspotLimit]=useState(50);
 const packageNames=JSON.stringify([...new Set(circuit.components.flatMap(({value,library})=>[value,library]).filter(Boolean))].sort());
 const [packageLimits,setPackageLimits]=useState({});
 useEffect(()=>{
  let mounted=true;
  const names=JSON.parse(packageNames);
  const chunks=Array.from({length:Math.ceil(names.length/500)},(_,i)=>names.slice(i*500,i*500+500));
  Promise.all(chunks.map(names=>request('/review/package-limits',{method:'POST',body:JSON.stringify({names})}).then(r=>r.json())))
   .then(results=>{if(mounted)setPackageLimits(Object.assign({},...results));}).catch(()=>{if(mounted)setPackageLimits({});});
  return()=>{mounted=false;};
 },[packageNames,request]);
 const [saving,setSaving]=useState(false),[savedMessage,setSavedMessage]=useState('');
 const [backupPending,setBackupPending]=useState(!!backup),[backupError,setBackupError]=useState('');
 const revision=useRef(initialRevision||null),saveTimer=useRef(null),saveQueue=useRef(Promise.resolve()),changedDraft=useRef(false);
 const busy=externalBusy||saving;
 const proof=useCadProof(request,projectId,busy,target==='kicad'||target==='kicad-observed'?'kicad':'orcad');
 const currentProof=proof?.signature===circuitSignature(circuit)?proof:null;
 const sourceSize=circuit.image_metadata?.intake?.source_size;
 const portraitUpload=source?.canRotate&&sourceSize?.[1]>sourceSize?.[0];
 const [hoverNet,setHoverNet]=useState(null);
 const hotspots=circuit.review_hotspots||[],sourceFrames=circuit.image_metadata?.source_frames||[];
 const sourcePages=[...new Set([...sourceFrames.map(f=>f.page),...hotspots.map(h=>h.page||1)])].sort((a,b)=>a-b);
 if(!sourcePages.length)sourcePages.push(1);
 const panel=useRef(null),sourceViewport=useRef(null),componentRow=useRef(null),detailTimer=useRef(null),id=useId();
 useEffect(()=>()=>clearTimeout(detailTimer.current),[]);
 useEffect(()=>{
  if(!backup)return;
  let active=true;
  backup.then(result=>{revision.current??=result.revision;}).catch(e=>{if(active)setBackupError(e.message);})
   .finally(()=>{if(active)setBackupPending(false);});
  return()=>{active=false;};
 },[backup]);
 useEffect(()=>{
  if(tab!=='components'||!selectedComponent)return;
  componentRow.current?.scrollIntoView({block:'nearest'});
  componentRow.current?.focus({preventScroll:true});
 },[tab,selectedComponent]);
 useEffect(()=>{
  setPreview(null);setSourceError('');
  if(!source)return;let active=true,url;
  const image=source.file?Promise.resolve(source.file):request(source.path).then(r=>r.blob());
  image.then(blob=>{
   const ext=source.name.split('.').at(-1).toLowerCase(),type={pdf:'application/pdf',tif:'image/tiff',tiff:'image/tiff',png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',webp:'image/webp',bmp:'image/bmp',svg:'image/svg+xml'}[ext];
   if(!active)return;url=URL.createObjectURL(type?new Blob([blob],{type}):blob);setPreview({url,type});
  }).catch(e=>{if(active)setSourceError(e.message);});
  return ()=>{active=false;if(url)URL.revokeObjectURL(url);};
 },[source,request]);
 useEffect(()=>{if(!sourcePages.includes(sourcePage))setSourcePage(sourcePages[0]);},[sourcePage,sourcePages.join(',')]);
 useEffect(()=>{
  setRasterPreview(null);if(!source||backupPending||!['application/pdf','image/tiff'].includes(preview?.type))return;
  let active=true,url;setSourceError('');
  request(`${source.path}${source.path.includes('?')?'&':'?'}preview=true&page=${sourcePage}`).then(r=>r.blob()).then(blob=>{
   if(!active)return;url=URL.createObjectURL(blob);setRasterPreview(url);
  }).catch(e=>{if(active)setSourceError(e.message);});
  return()=>{active=false;if(url)URL.revokeObjectURL(url);};
 },[source,request,preview?.type,sourcePage,backupPending]);
 const restore=next=>{changedDraft.current=true;setCircuit(next);setReviewed(false);setError('');setSavedMessage('');};
 const update=next=>{
  if(next===circuit)return;
  setHistory([...history.slice(-99),circuit]);setFuture([]);restore(next);
 };
 const undo=()=>{
  if(!history.length)return;
  setHistory(history.slice(0,-1));setFuture([...future,circuit]);restore(history.at(-1));
 };
 const redo=()=>{
  if(!future.length)return;
  setHistory([...history,circuit]);setFuture(future.slice(0,-1));restore(future.at(-1));
 };
 useEffect(()=>{
  const onKey=e=>{
   if(e.defaultPrevented||busy||rawDirty||e.target.closest?.('input,select,textarea,[contenteditable=true]'))return;
   const key=e.key.toLowerCase();
   if((e.ctrlKey||e.metaKey)&&!e.altKey){
    if((key==='y'||(key==='z'&&e.shiftKey))&&future.length){e.preventDefault();redo();}
    else if(key==='z'&&!e.shiftKey&&history.length){e.preventDefault();undo();}
   } else if(source&&tab!=='sheet'&&!e.altKey&&!e.repeat&&(key==='n'||key==='v')){
    e.preventDefault();selectTab('sheet');
    if(key==='v')setSheetMode('nets');
   }
  };
  window.addEventListener('keydown',onKey);return()=>window.removeEventListener('keydown',onKey);
 });
 const chosenRefs=bulkRefs.filter(ref=>circuit.components.some(c=>c.ref===ref));
 const applyBulk=e=>{
  e.preventDefault();
  try{update(setPartValues(circuit,chosenRefs,bulkValue));setBulkRefs([]);setBulkValue('');}
  catch(err){setError(err.message);}
 };
 const changeRef=(i,value)=>{
  const ref=value.trim().toUpperCase(), previous=circuit.components[i].ref;
  if(ref===previous)return;
  if(!/^[A-Z][A-Z0-9_]*\d+$/.test(ref)||circuit.components.some((c,j)=>i!==j&&c.ref===ref)){
   setError('Enter a valid, unique component reference.');return;
  }
  update(renameComponent(circuit,i,ref));
  setBulkRefs(refs=>refs.map(r=>r===previous?ref:r));
  if(selectedComponent?.ref===previous)setSelectedComponent({ref});
 };
 const errors=useMemo(()=>circuitErrors(circuit),[circuit]),warnings=[...(circuit.warnings||[]),...electricalWarnings(circuit)];
 const components=useMemo(()=>circuit.components.map((c,i)=>({c,i})).filter(({c})=>[c.ref,c.value,c.library].some(s=>String(s||'').toLowerCase().includes(query.toLowerCase()))),[circuit.components,query]);
 const nets=useMemo(()=>circuit.nets.map((n,i)=>({n,i})).filter(({n})=>[n.name,...n.nodes.map(p=>`${p.ref}:${p.pin}`)].some(s=>String(s).toLowerCase().includes(query.toLowerCase()))),[circuit.nets,query]);
 const selected=nets.find(({i})=>i===activeNet)||nets[0];
 const geometry=netGeometry(circuit,tab==='connections'?(circuit.nets[hoverNet]||selected?.n):null,sourcePage);
 const assigned=new Set(circuit.nets.flatMap(n=>n.nodes.map(p=>JSON.stringify([p.ref,p.pin]))));
 const unresolved=(circuit.physical_pins||[]).filter(p=>!assigned.has(JSON.stringify([p.ref,p.pin])));
 const editComponent=(i,key,value)=>{const ref=circuit.components[i].ref;update({...circuit,components:circuit.components.map((c,j)=>j===i?{...c,[key]:value}:c),
  nets:circuit.nets.map(n=>n.nodes.some(p=>p.ref===ref)?{...n,metadata:{...n.metadata,evidence_stale:true},confidence:null,source:null,nodes:n.nodes.map(p=>p.ref===ref?{...p,confidence:null,source:null}:p)}:n),
  review_hotspots:hotspots.map(h=>h.ref===ref?{...h,stale:true,reviewed:false}:h)});};
 const editNet=(i,value)=>update(editNetEvidence(circuit,i,value));
 const removeNet=i=>{const next=editNetEvidence(circuit,i,{...circuit.nets[i],nodes:[]});update({...next,nets:next.nets.filter((_,j)=>j!==i)});setActiveNet(Math.max(0,i-1));};
 const selectTab=next=>{setTab(next);setQuery('');setSourceFocused(false);setCompareGenerated(false);if(next==='json'&&!rawDirty)setRaw(JSON.stringify(circuit,null,2));if(panel.current)panel.current.scrollTop=0;};
 const addComponent=()=>{selectTab('components');update({...circuit,components:[...circuit.components,{ref:'',value:'',library:''}]});};
 const addNet=()=>{let index=circuit.nets.length+1;while(circuit.nets.some(n=>n.name===`NET_${index}`))index++;selectTab('connections');setActiveNet(circuit.nets.length);update({...circuit,nets:[...circuit.nets,{name:`NET_${index}`,nodes:[]}]});};
 const applyRaw=()=>{try{const value=JSON.parse(raw),problems=circuitErrors(value);if(problems.length)throw Error(problems.join(' '));update({...value,nets:value.nets.map(n=>({...n,metadata:{...n.metadata,evidence_stale:true},confidence:null,source:null,nodes:n.nodes.map(p=>({...p,confidence:null,source:null}))})),review_hotspots:(value.review_hotspots||[]).map(h=>({...h,stale:true,reviewed:false}))});setRawDirty(false);setTab('components');setQuery('');}catch(e){setError(e.message);}};
 const saveDraft=()=>{
  clearTimeout(saveTimer.current);
  const value={...circuit,image_metadata:{...circuit.image_metadata,...(source?{review_source:{name:source.name,path:source.path}}:{})}};
  const result=saveQueue.current.then(async()=>{
   if(backup)revision.current??=(await backup).revision;
   const response=await request(`/projects/${projectId}/review`,{method:'PUT',body:JSON.stringify({circuit:value,expected_revision:revision.current})});
   const saved=await response.json();revision.current=saved.revision;setSavedMessage('Review saved. Reopen it from Saved review.');return saved;
  });
  saveQueue.current=result.catch(()=>{});
  return result;
 };
 useEffect(()=>{
  if(!projectId||!changedDraft.current||errors.length||rawDirty)return;
  const timer=setTimeout(()=>{saveDraft().then(()=>setSavedMessage('All fixes saved.')).catch(e=>setError(e.message));},900);
  saveTimer.current=timer;
  return()=>clearTimeout(timer);
  // eslint-disable-next-line react-hooks/exhaustive-deps
 },[circuit]);
 const persist=async()=>{setSaving(true);setError('');try{await saveDraft();}catch(e){setError(e.message);}finally{setSaving(false);}};
 const submit=async()=>{if(busy||saving||!reviewed||errors.length||rawDirty)return;try{setError('');setSaving(true);
  if(target==='faculty-xml'){
   await saveDraft();const response=await request(`/projects/${projectId}/export/faculty-xml`);
   const url=URL.createObjectURL(await response.blob()),link=document.createElement('a');link.href=url;link.download=`${projectId}-netlist.xml`;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
   setSavedMessage('XML downloaded; semantic readback passed. TD9 application import NOT VERIFIED.');
  }else{
   const saved=projectId?await saveDraft():null;
   await (target.startsWith('orcad')?onOrcad:onApply)(saved?.circuit||circuit,{
    preserveConnections:target.endsWith('-observed'),
    wiringMode:target==='orcad-labels'?'labels':'wires'
   });
  }
 }catch(e){setError(e.message);}finally{setSaving(false);}};
 const ready=reviewed&&!errors.length&&!rawDirty&&!backupError;
 const tabs=[...(source?[['sheet','Fix on sheet',null]]:[]),['components','Components',circuit.components.length],['connections','Connections',circuit.nets.length],['pins','Unassigned pins',unresolved.length],['checks','Review notes',errors.length+warnings.length],['json','JSON',null]];
 const sourceUrl=['application/pdf','image/tiff'].includes(preview?.type)?rasterPreview:preview?.type?.startsWith('image/')?preview.url:null;
 const generatedUrl=currentProof?.url||(!proof?.signature?proof?.url:null);
 const inComparison=compareGenerated&&!!sourceUrl&&!!generatedUrl;
 const sourceVisible=showSource&&!!source&&!inComparison&&tab!=='sheet';
 const focusSource=sourceVisible&&sourceFocused;
 useEffect(()=>{
  const viewport=sourceViewport.current;
  if(!sourceVisible||!viewport)return;
  const measure=()=>{
   const padding=2*parseFloat(getComputedStyle(viewport).getPropertyValue('--source-padding'));
   setViewportSize({width:viewport.offsetWidth-padding-1,height:viewport.offsetHeight-padding-1});
  };
  measure();
  const observer=new ResizeObserver(measure);
  observer.observe(viewport,{box:'border-box'});
  return()=>observer.disconnect();
 },[sourceVisible]);
 const imageRatio=imageSize?.url===sourceUrl?imageSize?.ratio:null;
 const fitWidth=imageRatio&&viewportSize?Math.max(1,Math.floor(Math.min(viewportSize.width,viewportSize.height*imageRatio))):null;
 const fitSource=()=>{setZoom(1);sourceViewport.current?.scrollTo(0,0);};
 const toggleSource=()=>{if(tab==='sheet')selectTab('components');setShowSource(!sourceVisible);setSourceFocused(false);setCompareGenerated(false);};
 const pageHotspots=hotspots.filter(h=>(h.page||1)===sourcePage&&!h.stale);
 const sourceParts=useMemo(()=>sourceVisible?componentGeometry(circuit,sourcePage):[],[circuit,sourcePage,sourceVisible]);
 const detailOnPage=sourceDetail?.page===sourcePage;
 const activePart=showICs&&detailOnPage&&sourceDetail.kind==='part'?sourceParts.find(part=>part.id===sourceDetail.id):null;
 const activeRegion=showRegions&&detailOnPage&&sourceDetail.kind==='region'?pageHotspots.find(region=>region.id===sourceDetail.id):null;
 const partWires=activePart?tracedNetGeometry(circuit,[...new Set(activePart.pins.map(pin=>pin.net).filter(Boolean))],sourcePage).segments:[];
 const cancelDetailHide=()=>clearTimeout(detailTimer.current);
 const hideDetail=()=>{cancelDetailHide();detailTimer.current=setTimeout(()=>setSourceDetail(null),350);};
 const inspectionEvents=(kind,key)=>{
  const inspect=()=>{cancelDetailHide();setSourceDetail({kind,id:key,page:sourcePage});};
  return {onPointerEnter:inspect,onPointerLeave:hideDetail,onFocus:inspect,onBlur:hideDetail};
 };
 const selectComponent=ref=>{selectTab('components');setSelectedComponent({ref});};
 const selectConnection=index=>{selectTab('connections');setHoverNet(null);setActiveNet(index);};
 const tooltipId=id+'-source-inspection';
 const toggleHotspot=id=>update(confirmHotspot(circuit,id));
 return <WorkbenchDialog title="Review circuit" onClose={onClose} busy={busy} className={styles.dialog}>
  <div className={styles.scorecard}><VerificationRibbon circuit={circuit} design={currentProof?.design}/></div>
  {portraitUpload&&<p className={`${styles.hint} ${styles.orientationHint}`}>This upload is in portrait orientation. If the drawing is sideways, close the review and select <strong>Rotate 90° and re-run</strong> on the uploaded sheet before exporting.</p>}
  <div className={styles.toolbar}>
   <div className={styles.summary}>
    <span className={errors.length?styles.attention:styles.valid}>{errors.length?`${errors.length} issues to fix`:'Structure checked'}</span>
    {!!hotspots.length&&<span className={styles.attention}>{hotspots.filter(h=>!h.reviewed&&!h.stale).length} source regions to review</span>}
   </div>
   <div className={styles.toolbarActions}>
    {source&&<button disabled={busy} aria-pressed={sourceVisible} onClick={toggleSource}>{sourceVisible?'Hide source':'Compare source'}</button>}
    {source&&<button type="button" disabled={!sourceUrl||!generatedUrl} aria-pressed={inComparison} onClick={()=>setCompareGenerated(v=>!v)}>{inComparison?'Back to review':'Compare CAD preview'}</button>}
    <button disabled={busy||!history.length||rawDirty} onClick={undo}>Undo edit</button>
    {projectId&&<button disabled={busy||saving||rawDirty||!!errors.length||!!backupError} onClick={persist}>Save review</button>}
   </div>
  </div>
  <div className={styles.tabs} hidden={focusSource||inComparison} role="tablist" aria-label="Circuit review sections">
   {tabs.map(([key,label,count])=><button key={key} role="tab" id={`${id}-${key}`} aria-controls={`${id}-panel`} aria-selected={tab===key} tabIndex={tab===key?0:-1} onKeyDown={e=>{if(['ArrowLeft','ArrowRight','Home','End'].includes(e.key)){e.preventDefault();const index=tabs.findIndex(t=>t[0]===tab),next=e.key==='Home'?0:e.key==='End'?tabs.length-1:(index+(e.key==='ArrowRight'?1:-1)+tabs.length)%tabs.length;selectTab(tabs[next][0]);document.getElementById(`${id}-${tabs[next][0]}`)?.focus();}}} onClick={()=>selectTab(key)}>{label}{count!==null&&<span>{count}</span>}{key==='json'&&rawDirty&&<span>Unsaved</span>}</button>)}
  </div>
  <div className={`${styles.body} ${sourceVisible&&!focusSource?styles.comparing:''}`}>
   {inComparison&&<div className={styles.proofWorkspace}><ComparisonImages sourceUrl={sourceUrl} generatedUrl={generatedUrl} label={proof?.label} overlay={tab==='connections'&&<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-label="Highlighted net pin anchors" style={{position:'absolute',inset:0,width:'100%',height:'100%',pointerEvents:'none'}}>{geometry.pins.map(p=><circle key={`${p.ref}:${p.pin}`} cx={p.at[0]} cy={p.at[1]} r=".7" fill="#00ffbd" stroke="#123" strokeWidth=".18"><title>{p.ref}:{p.pin}</title></circle>)}</svg>}/></div>}
   {showSource&&source&&<aside className={styles.source} hidden={inComparison||tab==='sheet'} aria-label="Source comparison">
    <div className={styles.sourceHeading}>
     <strong title={source.name}>{source.name}</strong>
     <button type="button" aria-pressed={focusSource} onClick={()=>setSourceFocused(v=>!v)}>{focusSource?'Back to review':'Enlarge source'}</button>
     {preview&&<a href={preview.url} target="_blank" rel="noopener noreferrer">Open original <span aria-hidden="true">↗</span></a>}
    </div>
    {preview&&<div className={styles.zoom}>
     <div className={styles.zoomControls} role="group" aria-label="Source zoom">
      <button aria-label="Zoom source out" disabled={!sourceUrl||zoom<=.5} onClick={()=>setZoom(z=>Math.max(.5,z/1.25))}>−</button>
      <button title="Fit the entire sheet in the pane" disabled={!sourceUrl} onClick={fitSource}>Fit</button>
      <button aria-label="Zoom source in" disabled={!sourceUrl||zoom>=8} onClick={()=>setZoom(z=>Math.min(8,z*1.25))}>+</button>
      <span title="Magnification relative to Fit">{Math.round(zoom*100)}%</span>
     </div>
     {sourcePages.length>1&&<label>Page <select aria-label="Source page" value={sourcePage} onChange={e=>{fitSource();setSourcePage(+e.target.value);}}>{sourcePages.map(p=><option key={p} value={p}>{p}</option>)}</select></label>}
     {!!pageHotspots.length&&<button className={styles.regions} aria-pressed={showRegions} title="Amber regions need review. Select a region to mark it checked." onClick={()=>{setSourceDetail(null);setShowRegions(v=>!v);}}>Review regions</button>}
     {!!sourceParts.length&&<button type="button" className={styles.showICs} aria-pressed={showICs} onClick={()=>{setSourceDetail(null);setShowICs(v=>!v);}}>Show ICs</button>}
    </div>}
    <div ref={sourceViewport} className={styles.sourceViewport} tabIndex={0} role="region" aria-label="Schematic canvas">{sourceError?<p role="alert">Source preview unavailable: {sourceError}</p>:!preview||(['application/pdf','image/tiff'].includes(preview.type)&&!sourceUrl)?<p>Loading source.</p>:sourceUrl?<div className={styles.sourceStage}>
     <div className={styles.imageFrame} style={fitWidth?{width:Math.round(fitWidth*zoom)}:undefined}>
      <img key={sourceUrl} alt={`Original schematic for comparison, page ${sourcePage}`} src={sourceUrl} onLoad={e=>{const {naturalWidth,naturalHeight}=e.currentTarget;if(naturalHeight)setImageSize({url:sourceUrl,ratio:naturalWidth/naturalHeight});}}/>
      {tab==='connections'&&<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-label={`Observed source geometry for ${selected?.n.name||'selected net'}`} style={{position:'absolute',inset:0,width:'100%',height:'100%',pointerEvents:'none'}}>
       {geometry.segments.map(w=><line key={w.id} x1={w.a[0]} y1={w.a[1]} x2={w.b[0]} y2={w.b[1]} stroke="#00a3ff" strokeWidth=".35"/>)}
       {geometry.pins.map(p=><circle key={`${p.ref}:${p.pin}`} cx={p.at[0]} cy={p.at[1]} r=".65" fill="#00ffbd" stroke="#123" strokeWidth=".15"><title>{p.ref}:{p.pin}</title></circle>)}
      </svg>}
      {!!partWires.length&&<svg className={styles.partWires} viewBox="0 0 100 100" preserveAspectRatio="none" aria-label={`Traced connections for ${activePart.component.ref}`}>
       {partWires.map((wire,index)=><line key={index} x1={wire.a[0]} y1={wire.a[1]} x2={wire.b[0]} y2={wire.b[1]} vectorEffect="non-scaling-stroke"/>)}
      </svg>}
      {showICs&&!!sourceParts.length&&<div className={styles.bodyOverlay} aria-label="Recognized component bodies">
       {sourceParts.map(part=><button key={part.id} type="button" aria-label={`Select component ${part.component.ref}`}
        aria-describedby={activePart===part?tooltipId:undefined} data-active={activePart===part} className={styles.icBody}
        style={sourceBoxStyle(part.bounds)} {...inspectionEvents('part',part.id)} onClick={()=>selectComponent(part.component.ref)}>
        <span>{part.component.ref}</span>
       </button>)}
      </div>}
      {showRegions&&<div className={styles.hotspotOverlay} aria-label="Source review regions">{pageHotspots.map(h=><button key={h.id} type="button" aria-label={`Review ${h.ref||'source'}${h.pin?` pin ${h.pin}`:''}: ${h.reason}`} aria-pressed={h.reviewed} title={`${h.reason} · ${evidenceText(h)}`} disabled={busy||rawDirty} className={`${styles.hotspot} ${h.reviewed?styles.hotspotReviewed:''}`} onClick={()=>toggleHotspot(h.id)} {...inspectionEvents('region',h.id)} aria-describedby={activeRegion===h?tooltipId:undefined} style={{left:`${100*h.bbox[0]/h.source_width}%`,top:`${100*h.bbox[1]/h.source_height}%`,width:`${100*(h.bbox[2]-h.bbox[0])/h.source_width}%`,height:`${100*(h.bbox[3]-h.bbox[1])/h.source_height}%`}}/>)}</div>}
      {activePart&&<div className={styles.partPinOverlay} aria-label={`${activePart.component.ref} pin anchors`}>
       {activePart.pins.filter(pin=>pin.at).map(pin=>{
        const ref=activePart.component.ref, label=`${ref} pin ${pin.pin} → ${pin.net?(pin.net.name||'Unnamed net'):'Unassigned'}`;
        const position={left:pin.at[0]+'%',top:pin.at[1]+'%'};
        return pin.net?<button key={pin.pin} type="button" className={styles.partPin} style={position}
          aria-label={label} title={label} {...inspectionEvents('part',activePart.id)} onClick={()=>selectConnection(pin.index)}/>:
          <span key={pin.pin} className={styles.unassignedPartPin} style={position} title={label}/>;
       })}
      </div>}
     </div>
    </div>:<p>Use Open original to view this source file.</p>}</div>
    {sourceVisible&&<SourceInspection sourceUrl={sourceUrl} imageRatio={imageRatio} part={activePart} region={activeRegion}
     tooltipId={tooltipId} onPointerEnter={cancelDetailHide} onPointerLeave={hideDetail} onSelectPin={selectConnection}/>}
   </aside>}
   <div ref={panel} className={`${styles.panel} ${tab==='connections'?styles.connectionPanel:''}`} hidden={focusSource||inComparison} id={`${id}-panel`} role="tabpanel" aria-labelledby={`${id}-${tab}`}>
    {tab==='sheet'&&<QuickFixSheet circuit={circuit} update={update} undo={undo} redo={redo} canUndo={!!history.length} canRedo={!!future.length} initialMode={sheetMode} sourceUrl={sourceUrl} busy={busy||rawDirty} request={request} page={sourcePage} pages={sourcePages} onPage={setSourcePage} packageLimits={packageLimits} onPart={selectComponent} onNet={name=>{const index=circuit.nets.findIndex(n=>n.name===name);if(index>=0)selectConnection(index);}}/>}
    {(tab==='components'||tab==='connections')&&<div className={styles.tools}><label className={styles.search}><span>{tab==='components'?'Find a component':'Find a net or pin'}</span><input aria-label={tab==='components'?'Filter components':'Filter nets'} value={query} placeholder={tab==='components'?'Reference, value or library…':'Net name, U61 or U61:6…'} onChange={e=>setQuery(e.target.value)}/></label><button disabled={busy||rawDirty} onClick={tab==='components'?addComponent:addNet}>{tab==='components'?'+ Add component':'+ Add net'}</button></div>}
    {tab==='components'&&<>
     <form className={styles.bulkValues} onSubmit={applyBulk}>
      <label>Value for {chosenRefs.length} selected parts<input aria-label="Bulk part value" value={bulkValue}
       disabled={busy||rawDirty} onChange={e=>setBulkValue(e.target.value)}/></label>
      <button disabled={busy||rawDirty||!chosenRefs.length||!bulkValue.trim()}>Set selected values</button>
      {chosenRefs.length>0&&<button type="button" onClick={()=>setBulkRefs([])}>Clear selection</button>}
     </form>
     <p className={styles.hint}>{components.length} of {circuit.components.length} shown. Changing a reference also updates its connections.</p>
     <div className={styles.componentRows}>
      <div className={styles.componentLabels} aria-hidden="true"><span>Reference</span><span>Part / value</span><span>KiCad library symbol</span><span/><span>Pick</span></div>
      {components.map(({c,i})=><div className={styles.componentRow} key={i} data-selected={selectedComponent?.ref===c.ref}
       ref={selectedComponent?.ref===c.ref?componentRow:undefined} tabIndex={-1}>
       <label className={styles.field}><span>Reference</span><input key={c.ref} disabled={busy||rawDirty} aria-label={`Component ${i+1} reference`} defaultValue={c.ref}
        onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();e.currentTarget.blur();}}}
        onBlur={e=>{const value=e.target.value;e.target.value=c.ref;changeRef(i,value);}}/></label>
       <label className={styles.field}><span>Part / value</span><input disabled={busy||rawDirty} aria-label={`${c.ref||'Component '+(i+1)} value`} value={c.value} onChange={e=>editComponent(i,'value',e.target.value)}/></label>
       <label className={styles.field}><span>KiCad library symbol</span><input disabled={busy||rawDirty} aria-label={`${c.ref||'Component '+(i+1)} KiCad symbol`} placeholder="Library:Symbol or resolve by value" value={c.library||''} onChange={e=>editComponent(i,'library',e.target.value||null)}/></label>
       <button className={styles.remove} disabled={busy||rawDirty} aria-label={`Remove ${c.ref||'component '+(i+1)}`} onClick={()=>update(removeComponent(circuit,i))}>Remove</button>
       <input type="checkbox" className={styles.partPick} aria-label={`Select ${c.ref||'component '+(i+1)} for bulk value`}
        disabled={busy||rawDirty||!c.ref} checked={chosenRefs.includes(c.ref)}
        onChange={e=>setBulkRefs(e.target.checked?[...bulkRefs,c.ref]:bulkRefs.filter(ref=>ref!==c.ref))}/>
      </div>)}
     </div>
     {!components.length&&<div className={styles.empty}>No matching components.{query&&<button onClick={()=>setQuery('')}>Clear filter</button>}</div>}
    </>}
    {tab==='connections'&&<div className={styles.connections}>
     <div className={styles.netList} aria-label="Circuit nets">{nets.map(({n,i})=><button key={i} aria-pressed={selected?.i===i} onMouseEnter={()=>setHoverNet(i)} onMouseLeave={()=>setHoverNet(null)} onFocus={()=>setHoverNet(i)} onBlur={()=>setHoverNet(null)} onClick={()=>{setActiveNet(i);if(source)setShowSource(true);}}><strong>{n.name||'(unnamed net)'}</strong><span>{n.nodes.length} {n.nodes.length===1?'pin':'pins'}</span></button>)}{!nets.length&&<p>No matching nets.</p>}</div>
     {selected&&<section className={styles.netEditor} aria-label="Selected net">
      <div className={styles.netHeading}><label className={styles.field}><span>Net name</span><input aria-label="Net name" disabled={busy||rawDirty} value={selected.n.name} onChange={e=>editNet(selected.i,{...selected.n,name:e.target.value})}/></label><button className={styles.remove} disabled={busy||rawDirty} onClick={()=>removeNet(selected.i)}>Remove net</button></div>
      <p className={styles.evidence} title="Evidence score is a review heuristic, not measured accuracy.">{evidenceText(selected.n)}</p>
      <p className={styles.hint}>Use physical pin numbers from the symbol. Each pin can belong to one net.</p>
      {selected.n.nodes.map((p,j)=><div className={`${styles.pinRow} ${p.source==='provisional_stub'?styles.provisional:''}`} title={p.source==='provisional_stub'?'Provisional terminal: confirm physical number and net from the source':undefined} key={j}>
       <label className={styles.field}><span>Component</span><select aria-label={`Connection ${j+1} component`} disabled={busy||rawDirty} value={p.ref} onChange={e=>editNet(selected.i,{...selected.n,nodes:selected.n.nodes.map((q,k)=>k===j?{...q,ref:e.target.value}:q)})}><option value="">Select component</option>{circuit.components.map((c,k)=><option key={k} value={c.ref}>{c.ref||'(unnamed)'}</option>)}</select></label>
       <label className={styles.field}><span>Physical pin</span><input aria-label={`Connection ${j+1} physical pin`} disabled={busy||rawDirty} value={p.pin} onChange={e=>editNet(selected.i,{...selected.n,nodes:selected.n.nodes.map((q,k)=>k===j?{...q,pin:e.target.value}:q)})}/></label>
       <button className={styles.remove} aria-label={`Remove connection ${j+1}`} disabled={busy||rawDirty} onClick={()=>editNet(selected.i,{...selected.n,nodes:selected.n.nodes.filter((_,k)=>k!==j)})}>Remove</button>
       {selected.n.nodes.length>1&&<button disabled={busy||rawDirty} aria-label={`Split connection ${j+1} into new net`} onClick={()=>update(splitPin(circuit,selected.i,j))}>Split to new net</button>}
      </div>)}
      <div className={styles.pinEvidence}>{selected.n.nodes.map((p,j)=><span className={p.source==='provisional_stub'?styles.provisional:undefined} key={j}>{p.ref}:{p.pin} · {evidenceText(p)}</span>)}</div>
      <button disabled={busy||rawDirty||!circuit.components.length} onClick={()=>editNet(selected.i,{...selected.n,nodes:[...selected.n.nodes,{ref:'',pin:''}]})}>+ Add pin</button>
      <label className={styles.field}><span>Merge selected net into</span><select aria-label="Merge selected net into" value="" disabled={busy||rawDirty} onChange={e=>{if(e.target.value!=='')update(mergeNets(circuit,selected.i,+e.target.value));}}><option value="">Choose target (manual connection)…</option>{circuit.nets.map((n,i)=>i!==selected.i&&<option key={i} value={i}>{n.name}</option>)}</select></label>
      {showSource&&<p className={styles.hint}>{geometry.pins.length} physical terminals and {geometry.segments.length} observed wire segments shown on this page. Source geometry predates manual edits.</p>}
     </section>}
    </div>}
    {tab==='pins'&&<section><h3>Observed pins without an assigned net</h3><p className={styles.hint}>Unused and unresolved pins remain in the graph. A used pin can have no net; no connection is inferred.</p>
     {unresolved.map((p,i)=><div key={`${p.ref}:${p.pin}`} className={styles.regionRow}><span>{p.ref}:{p.pin} · {p.pin_function||'Unknown function'} · {p.used===false?'Unused':p.used===true?'Used, unassigned':'Use unknown'}</span><button disabled={busy||rawDirty} onClick={()=>{let k=1;while(circuit.nets.some(n=>n.name===`REVIEW_${k}`))k++;update({...circuit,nets:[...circuit.nets,{name:`REVIEW_${k}`,nodes:[{ref:p.ref,pin:p.pin}]}]});selectTab('connections');setActiveNet(circuit.nets.length);}}>Assign new net</button><button disabled={busy||rawDirty} onClick={()=>update(deleteObservedPin(circuit,p.ref,p.pin))}>Delete pin</button></div>)}
     {!unresolved.length&&<p>No unassigned physical pins in the observed inventory. Unobserved package pins are not inferred.</p>}
    </section>}
    {tab==='checks'&&<div className={styles.notes}>
     <h3>{errors.length?`${errors.length} issues need correction`:'No structural issues found'}</h3>
     <p className={styles.hint}>These checks catch missing fields and conflicting pin assignments. Compare the circuit with the source to verify recognition.</p>
     {!!errors.length&&<ul className={styles.issues}>{errors.map((text,i)=><li key={i}>{text}</li>)}</ul>}
     {!!hotspots.length&&<section aria-label="Review region list"><h3>Source review regions ({hotspots.length})</h3>
      <p className={styles.hint}>Scores describe the available evidence, not measured accuracy. Confirmation marks a region checked and leaves its score unchanged.</p>
      <div className={styles.regionList}>{hotspots.slice(0,hotspotLimit).map(h=><div key={h.id} className={styles.regionRow}>
       <div><strong>{h.ref||'Source'}{h.pin?` · pin ${h.pin}`:''} · page {h.page||1}</strong><p>{h.reason}</p><small>{h.stale?'Source evidence predates your edit':evidenceText(h)}</small></div>
       {source&&<button disabled={busy||h.stale} onClick={()=>{setSourcePage(h.page||1);setShowSource(true);}}>Show</button>}
       <button disabled={busy||rawDirty||h.stale} aria-pressed={h.reviewed} onClick={()=>toggleHotspot(h.id)}>{h.stale?'Edited':h.reviewed?'Checked':'Confirm'}</button>
      </div>)}</div>{hotspotLimit<hotspots.length&&<button onClick={()=>setHotspotLimit(n=>n+50)}>Show 50 more regions</button>}
     </section>}
     <h3>Recognition notes ({warnings.length})</h3>{warnings.length?<ul>{warnings.map((text,i)=><li key={i}>{text}</li>)}</ul>:<p>No recognition notes were provided.</p>}
    </div>}
    {tab==='json'&&<div className={styles.jsonEditor}><p>Edit the complete circuit, including source positions and pin metadata. Apply valid JSON changes before importing.</p><textarea aria-label="Circuit JSON" spellCheck={false} disabled={busy} value={raw} onChange={e=>{setRaw(e.target.value);setRawDirty(true);setReviewed(false);}}/><div><button disabled={busy||!rawDirty} onClick={applyRaw}>Use JSON changes</button><button disabled={busy||!rawDirty} onClick={()=>{setRaw(JSON.stringify(circuit,null,2));setRawDirty(false);setError('');}}>Discard JSON changes</button></div></div>}
   </div>
  </div>
  <footer className={styles.footer}>
   {error&&<p className={styles.error} role="alert">{error}</p>}
   {backupPending&&<p role="status">Saving the recognition and source sheet to this project…</p>}
   {backupError&&<p role="alert" className={styles.error}>{backupError} Close this review and load the matching files again.</p>}
   {savedMessage&&<p role="status">{savedMessage}</p>}
   {target==='faculty-xml'&&<p className={styles.hint}>Unknown electrical types remain unknown. XML readback checks graph fidelity; Qmax/TD9 application import is not verified.</p>}
    {target==='orcad-labels'?<p className={styles.hint}>Matching net labels connect short pin stubs. DeCad arranges the components in rows and verifies the reviewed pin connections in Capture.</p>:target.startsWith('orcad')?<p className={styles.hint}>OrCAD draws visible wires between reviewed pins and uses measured source positions and symbol geometry where available. Routing failures stop the export. Check the preview against your source.</p>:target.endsWith('-observed')&&<p className={styles.hint}>Observed-pin exports use generated symbols to preserve the reviewed pin IDs and connections.</p>}
   <label className={styles.confirm}><input type="checkbox" disabled={busy||rawDirty||!!errors.length} checked={reviewed} onChange={e=>setReviewed(e.target.checked)}/><span>I checked the component values, symbols and pin connections against the source.</span></label>
   <div className={styles.actions}><div className={styles.gate} aria-live="polite">{busy?'Writing and validating your design…':rawDirty?'Apply or discard your JSON changes.':errors.length?<button onClick={()=>selectTab('checks')}>Resolve {errors.length} issues to continue</button>:reviewed?'Ready to apply your review.':'Confirm your review to continue.'}</div>
    <button disabled={busy} onClick={onClose}>Cancel</button>
    {onOrcad&&<select aria-label="Review export target" disabled={busy||saving} value={target} onChange={e=>setTarget(e.target.value)}><option value="kicad">KiCad project</option><option value="orcad">OrCAD Capture · wired schematic</option><option value="orcad-labels">OrCAD Capture · net labels</option><option value="kicad-observed">KiCad archive · observed pins</option><option value="orcad-observed">OrCAD · exact pins + wires</option>{projectId&&<option value="faculty-xml">Faculty / TD9-style XML</option>}</select>}
    <button className={styles.primary} disabled={busy||saving||!ready} onClick={submit}>{busy||saving?'Working…':target==='faculty-xml'?'Download validated XML':target.startsWith('orcad')?'Generate & verify OrCAD .DSN':target==='kicad-observed'?'Download verified KiCad archive':onOrcad?'Import into KiCad project':'Apply reviewed circuit'}</button>
   </div>
  </footer>
 </WorkbenchDialog>;
}
