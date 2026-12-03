// One- and two-click corrections on the source sheet. Every function returns a new
// circuit; nothing mutates its input. Manual edits clear automatic evidence scores.
import {editNetEvidence} from './review-model.mjs';
import {pageGeometry} from './source-net.mjs';

const key=(ref,pin)=>JSON.stringify([ref,String(pin)]);
const validName=name=>!!name&&name.length<=100&&!/[\r\n"\\]/.test(name);

export function netOfPin(circuit,ref,pin){
 const k=key(ref,pin);
 return circuit.nets.findIndex(n=>n.nodes.some(p=>key(p.ref,p.pin)===k));
}

function freshName(circuit,stem){
 let i=1,name;do{name=`${stem}_${i++}`;}while(circuit.nets.some(n=>n.name===name));return name;
}

const manual=node=>({ref:node.ref,pin:String(node.pin),confidence:null,source:null});
export const generatedNet=net=>net.source!=='net_label'&&!net.metadata?.explicit_name&&
 /^(?:N\$|N_|N\d{5}(?:_|$)|NET_|SPLIT_|REVIEW_)/.test(net.name);

// Join pin b to pin a's net (two clicks). Different nets merge; the named one survives.
export function connectPins(circuit,a,b){
 if(key(a.ref,a.pin)===key(b.ref,b.pin))return circuit;
 const ia=netOfPin(circuit,a.ref,a.pin),ib=netOfPin(circuit,b.ref,b.pin);
 if(ia>=0&&ia===ib)return circuit;
 if(ia<0&&ib<0){
  return {...circuit,nets:[...circuit.nets,{name:freshName(circuit,'NET'),metadata:{evidence_stale:true,manual:true},confidence:null,source:null,nodes:[manual(a),manual(b)]}]};
 }
 if(ia>=0&&ib>=0){
  const [keep,drop]=generatedNet(circuit.nets[ia])&&!generatedNet(circuit.nets[ib])?[ib,ia]:[ia,ib];
  const stale=editNetEvidence(circuit,drop,circuit.nets[drop]);
  const merged=editNetEvidence(stale,keep,{...circuit.nets[keep],nodes:[...circuit.nets[keep].nodes,...circuit.nets[drop].nodes]});
  return {...merged,nets:merged.nets.filter((_,i)=>i!==drop)};
 }
 const [target,loose]=ia>=0?[ia,b]:[ib,a];
 return editNetEvidence(circuit,target,{...circuit.nets[target],nodes:[...circuit.nets[target].nodes,manual(loose)]});
}

// Remove one pin from its net (one click). A net left with no pins disappears.
export function disconnectPin(circuit,ref,pin){
 const index=netOfPin(circuit,ref,pin);if(index<0)return circuit;
 const k=key(ref,pin),next=editNetEvidence(circuit,index,{...circuit.nets[index],nodes:circuit.nets[index].nodes.filter(p=>key(p.ref,p.pin)!==k)});
 return {...next,nets:next.nets.filter(n=>n.nodes.length)};
}

// Rename a net. Renaming to a name another net already has merges the two
// (a misread label such as PRAD237 that really is PRAD2).
export function renameNet(circuit,index,name){
 const clean=String(name).trim();
 if(!validName(clean)||!circuit.nets[index]||circuit.nets[index].name===clean)return circuit;
 const other=circuit.nets.findIndex((n,i)=>i!==index&&n.name===clean);
 if(other<0)return editNetEvidence(circuit,index,{...circuit.nets[index],name:clean});
 const stale=editNetEvidence(circuit,index,circuit.nets[index]);
 const merged=editNetEvidence(stale,other,{...circuit.nets[other],nodes:[...circuit.nets[other].nodes,...circuit.nets[index].nodes]});
 return {...merged,nets:merged.nets.filter((_,i)=>i!==index)};
}

// Move one pin onto the net with this name, creating the net if it is new.
export function movePin(circuit,ref,pin,name){
 const clean=String(name).trim();
 if(!validName(clean))return circuit;
 const current=netOfPin(circuit,ref,pin);
 if(current>=0&&circuit.nets[current].name===clean)return circuit;
 const next=current>=0?disconnectPin(circuit,ref,pin):circuit;
 const target=next.nets.findIndex(n=>n.name===clean);
 if(target>=0)return editNetEvidence(next,target,{...next.nets[target],nodes:[...next.nets[target].nodes,manual({ref,pin})]});
 return {...next,nets:[...next.nets,{name:clean,metadata:{evidence_stale:true,manual:true},confidence:null,source:null,nodes:[manual({ref,pin})]}]};
}

export function setValue(circuit,ref,value){
 return {...circuit,components:circuit.components.map(c=>c.ref===ref?{...c,value,metadata:{...(c.metadata||{}),manual_value:true}}:c)};
}

export function nextRef(circuit,prefix){
 const used=new Set(circuit.components.map(c=>c.ref));let i=1;while(used.has(`${prefix}${i}`))i++;return `${prefix}${i}`;
}

// Add a part the recognizer missed at a clicked source position (fractions of the sheet).
export function addPart(circuit,{ref,value,library,x,y,pins=[]}){
 if(!/^[A-Z][A-Z0-9_]*\d+$/.test(ref)||circuit.components.some(c=>c.ref===ref))return circuit;
 const component={ref,value:value||'UNKNOWN',...(library?{library}:{}),...(Number.isFinite(x)?{x}:{}),...(Number.isFinite(y)?{y}:{})};
 const physical=pins.map(pin=>({ref,pin:String(pin),used:null,electrical_type:'unknown',metadata:{manual:true}}));
 return {...circuit,components:[...circuit.components,component],
  ...(circuit.physical_pins||physical.length?{physical_pins:[...(circuit.physical_pins||[]),...physical]}:{}),
  warnings:[...(circuit.warnings||[]),`Manual part: ${ref} (${component.value}) added during review.`]};
}

// Source-sheet geometry for every pin anchor and traced wire, in percent of the page.
export function sheetGeometry(circuit,page=1){
 const root=circuit.image_metadata||{}, frame=pageGeometry(circuit,page);
 const empty={pins:[],wires:[],parts:[],bodies:[]};
 const components=new Set(circuit.components.map(c=>c.ref));
 const bodies=(root.manual_bodies||[]).filter(b=>b.page===page && components.has(b.ref));
 const manualRefs=new Set((root.manual_bodies||[]).map(b=>b.ref));
 const parts=circuit.components.filter(c=>Number.isFinite(c.x)&&Number.isFinite(c.y)&&
  (!manualRefs.has(c.ref)||bodies.some(b=>b.ref===c.ref))).map(c=>({ref:c.ref,at:[c.x*100,c.y*100]}));
 if(!frame)return {...empty,parts,bodies};
 const {meta,point,box,refOnPage}=frame;
 const valid=p=>p.every(v=>Number.isFinite(v)&&v>=-1&&v<=101);
 const pins=[],seen=new Set();
 for(const anchor of meta.pin_anchors||[]){
  const ref=refOnPage(anchor.ref),pin=String(anchor.pin),k=key(ref,pin);
  if(seen.has(k)||!components.has(ref))continue;const at=point([anchor.x,anchor.y]);
  if(valid(at)){seen.add(k);pins.push({ref,pin,at,physical:anchor.physical_net??null,body:box(anchor.body),direction:anchor.direction});}
 }
 const wires=(meta.wires||[]).filter(w=>!w.bus&&Array.isArray(w.p0)&&Array.isArray(w.p1))
  .map(w=>({id:w.id,a:point(w.p0),b:point(w.p1),physical:w.traced_physical_net??null})).filter(w=>valid(w.a)&&valid(w.b));
 return {pins,wires,parts,bodies};
}

export function traceGroups(segments,tolerance=.35){
 const near=(p,q)=>Math.hypot(p[0]-q[0],p[1]-q[1])<=tolerance;
 const onSegment=(p,s)=>{const [x0,y0]=s.a,[x1,y1]=s.b,l=Math.hypot(x1-x0,y1-y0);if(!l)return near(p,s.a);
  const t=((p[0]-x0)*(x1-x0)+(p[1]-y0)*(y1-y0))/(l*l);if(t<-.02||t>1.02)return false;
  return Math.abs((p[0]-x0)*(y1-y0)-(p[1]-y0)*(x1-x0))/l<=tolerance;};
 const touches=(at,s)=>near(at,s.a)||near(at,s.b)||onSegment(at,s);
 const parent=segments.map((_,i)=>i);
 const find=i=>{while(parent[i]!==i){parent[i]=parent[parent[i]];i=parent[i];}return i;};
 segments.forEach((s,i)=>{
  for(let j=i+1;j<segments.length;j++){
   const t=segments[j];
   if(touches(s.a,t)||touches(s.b,t)||touches(t.a,s)||touches(t.b,s))parent[find(j)]=find(i);
  }
 });
 return {groupOf:find,groupAt:at=>{
  const hit=segments.findIndex(s=>touches(at,s));return hit<0?-1:find(hit);
 },touches};
}

// A second cut only partitions the island it touches. Pins on other islands
// and pins without traced geometry follow the surviving net.
export function deleteWire(circuit,geometry,wireId,tolerance=.35,netIndex){
 const wire=geometry.wires.find(w=>w.id===wireId);if(!wire||wire.physical==null)return circuit;
 const rootWires=geometry.wires.filter(w=>w.physical===wire.physical);
 const before=traceGroups(rootWires,tolerance),island=before.groupOf(rootWires.indexOf(wire));
 const segments=rootWires.filter((w,i)=>w!==wire&&before.groupOf(i)===island);
 const {groupAt,touches}=traceGroups(segments,tolerance);
 const pins=geometry.pins.filter(p=>p.physical===wire.physical&&before.groupAt(p.at)===island);
 const pinAnchors=new Map(pins.map(p=>[key(p.ref,p.pin),p]));
 const index=netIndex??circuit.nets.findIndex(net=>net.nodes.some(p=>pinAnchors.has(key(p.ref,p.pin))));
 if(index<0)return circuit;
 const net=circuit.nets[index],groups=new Map(),loose=[],cut=[];
 for(const node of net.nodes){
  const anchor=pinAnchors.get(key(node.ref,node.pin));
  const root=anchor?groupAt(anchor.at):-1;
  // A pin fed only by the deleted wire is cut off; one never on a wire (label join) stays.
  if(root<0){(anchor&&touches(anchor.at,wire)?cut:loose).push(node);continue;}
  if(!groups.has(root))groups.set(root,[]);
  groups.get(root).push(node);
 }
 const parts=[...groups.values(),...cut.map(node=>[node])].sort((x,y)=>y.length-x.length);
 if(parts.length<2)return circuit;
 const locatedCount=parts.length;
 // Keep a separately traced branch intact when a manual link joins it to
 // either side of this cut.
 const anchors=new Map(geometry.pins.map(p=>[key(p.ref,p.pin),p])),otherTraces=new Map();
 for(const node of loose){
  const id=key(node.ref,node.pin),anchor=anchors.get(id);
  const branch=anchor?.physical==null?id:JSON.stringify([anchor.physical,
   anchor.physical===wire.physical?before.groupAt(anchor.at):null]);
  if(!otherTraces.has(branch))otherTraces.set(branch,[]);
  otherTraces.get(branch).push(node);
 }
 parts.push(...otherTraces.values());
 const byPin=new Map(parts.flatMap((nodes,i)=>nodes.map(p=>[key(p.ref,p.pin),i])));
 const parents=parts.map((_,i)=>i);
 const find=i=>parents[i]===i?i:find(parents[i]);
 for(const {a,b} of circuit.image_metadata?.manual_links||[]){
  const first=byPin.get(key(a.ref,a.pin)),second=byPin.get(key(b.ref,b.pin));
  if(first==null||second==null)continue;
  const left=find(first),right=find(second);
  parents[Math.max(left,right)]=Math.min(left,right);
 }
 const joined=new Map();
 parts.forEach((nodes,i)=>{
  const group=find(i),root=group<locatedCount?group:0;
  if(!joined.has(root))joined.set(root,[]);
  joined.get(root).push(...nodes);
 });
 const [kept,...separated]=joined.values();
 if(!separated.length)return circuit;
 let next=editNetEvidence(circuit,index,{...net,nodes:kept});
 for(const group of separated)next={...next,nets:[...next.nets,{name:freshName(next,'SPLIT'),metadata:{evidence_stale:true,manual:true},confidence:null,source:null,nodes:group.map(manual)}]};
 return next;
}

// Plain-text netlist that always reflects the current review state.
export function netlistText(circuit){
 const lines=['* DeCad review netlist',`* ${circuit.components.length} parts, ${circuit.nets.length} nets`];
 for(const c of circuit.components)lines.push(`PART ${c.ref} ${c.value}${c.library?` ${c.library}`:''}`);
 for(const n of [...circuit.nets].sort((x,y)=>x.name.localeCompare(y.name)))lines.push(`NET ${n.name}: ${n.nodes.map(p=>`${p.ref}.${p.pin}`).join(' ')}`);
 return lines.join('\n')+'\n';
}

// Items whose automatic evidence is weak, for highlighting (step 8: confidence UI).
export function lowConfidence(circuit,threshold=.6){
 const weak=item=>item?.confidence!=null&&item.confidence<threshold||item?.source==='provisional_stub';
 const pins=new Set(),nets=new Set(),parts=new Set();
 circuit.nets.forEach((n,i)=>{if(weak(n))nets.add(i);for(const p of n.nodes)if(weak(p))pins.add(key(p.ref,p.pin));});
 for(const c of circuit.components){
  const v=String(c.value||'').toUpperCase();
  if(!v||['UNKNOWN','?','IC','CONNECTOR'].includes(v)||c.metadata?.value_confidence!=null&&c.metadata.value_confidence<threshold)parts.add(c.ref);
 }
 for(const h of circuit.review_hotspots||[])if(!h.reviewed&&!h.stale&&h.ref){if(h.pin)pins.add(key(h.ref,h.pin));else parts.add(h.ref);}
 return {pins,nets,parts,isPin:(ref,pin)=>pins.has(key(ref,pin))};
}

// The "Next check" list: the 15 least-confident items (weak pin connections, unknown or
// unreadable values, unconnected recognized pins, unreviewed source regions), lowest first.
// Ties keep sheet order. Showing every flag (hundreds on a large sheet) hides the real errors.
export const QUEUE_LIMIT=15;
export function reviewQueue(circuit,geometry,weak,netIndex,limit=QUEUE_LIMIT,flags=[]){
 const items=[],seen=new Set(),add=(id,item)=>{if(!seen.has(id)&&!circuit.image_metadata?.accepted_review_flags?.includes(id)){seen.add(id);items.push({id,...item});}};
 const pinScore=new Map();
 for(const n of circuit.nets)for(const p of n.nodes){const c=p.confidence??n.confidence;if(c!=null)pinScore.set(`${p.ref}\u0000${p.pin}`,p.source==='provisional_stub'?Math.min(c,.3):c);}
 for(const p of geometry.pins){
  const k=`${p.ref}\u0000${p.pin}`,connected=netIndex.has(k);
  if(weak.isPin(p.ref,p.pin))add(`p${p.ref}.${p.pin}`,{ref:p.ref,pin:p.pin,at:p.at,confidence:pinScore.get(k)??.5,text:`${p.ref}.${p.pin}: low-confidence connection. Check its net.`});
  else if(!connected&&!p.manual)add(`p${p.ref}.${p.pin}`,{ref:p.ref,pin:p.pin,at:p.at,confidence:.55,text:`${p.ref}.${p.pin}: recognized pin with no net. Connect it or leave it open.`});
 }
 for(const part of geometry.parts)if(weak.parts.has(part.ref)){
  const c=circuit.components.find(x=>x.ref===part.ref),unknown=['UNKNOWN','?',''].includes(String(c?.value||'').toUpperCase());
  add(`c${part.ref}`,{ref:part.ref,at:part.at,confidence:unknown?.2:(c?.metadata?.value_confidence??.5),text:`${part.ref}: ${unknown?'value not read':'check the part value'}.`});
 }
 for(const h of circuit.review_hotspots||[]){
  if((h.page||1)!==(geometry.page||1)||h.reviewed||h.stale||!(h.source_width>0&&h.source_height>0))continue;
  const at=[(h.bbox[0]+h.bbox[2])/2/h.source_width*100,(h.bbox[1]+h.bbox[3])/2/h.source_height*100];
  add(`h${h.id}`,{ref:h.ref,pin:h.pin,net:h.net,hotspotId:h.id,at,confidence:h.confidence??.6,text:`${h.reason}${h.ref?` (${h.ref}${h.pin?'.'+h.pin:''})`:''}`});
 }
 const ranked=items.map((item,i)=>({item,i})).sort((a,b)=>a.item.confidence-b.item.confidence||a.item.at[1]-b.item.at[1]||a.item.at[0]-b.item.at[0]||a.i-b.i).map(x=>x.item);
 const top=[...flags,...ranked.slice(0,limit)];top.total=flags.length+items.length;return top;
}
