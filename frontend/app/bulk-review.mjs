import {pageGeometry} from './source-net.mjs';
import {addPart, disconnectPin, movePin, netOfPin} from './quick-fix.mjs';
import {editPinIdentity, editSourceIdentities} from './review-identities.mjs';

const validRef = /^[A-Z][A-Z0-9_]*\d+$/;
const validAt = at => Array.isArray(at) && at.length === 2 && at.every(v => Number.isFinite(v) && v >= 0 && v <= 100);

export function setPartValues(circuit, refs, value) {
  const selected = new Set(refs), clean = value.trim();
  if (!clean || clean.length > 200) throw Error('Enter a part value of 1–200 characters.');
  const components = circuit.components.map(c => selected.has(c.ref) && c.value !== clean ?
    {...c,value:clean} : c);
  return components.some((c,i)=>c!==circuit.components[i]) ? {...circuit,components} : circuit;
}

export function bodySide(at, body, direction) {
  if (!body) return null;
  if (direction?.some(value=>value!==0)) {
    const [dx,dy]=direction;
    return Math.abs(dx)>=Math.abs(dy) ? dx<0?0:2 : dy<0?1:3;
  }
  const distances = body.map((edge,i)=>Math.abs(at[i%2]-edge));
  return distances.indexOf(Math.min(...distances));
}

export function pinsBetween(pins, start, end) {
  if (!start.body || !end.body || start.ref !== end.ref || start.side !== end.side ||
      start.body.join() !== end.body.join() || start.pin === end.pin) {
    throw Error('Select two different pins on the same side of one IC body.');
  }
  const axis = start.side % 2 === 0 ? 1 : 0;
  const direction = Math.sign(end.at[axis]-start.at[axis]);
  if (!direction) throw Error('The selected pin anchors overlap.');
  const sameSide = pins.filter(p=>p.ref===start.ref && p.side===start.side && p.body?.join()===start.body.join());
  const interval = sameSide.filter(p=>direction*(p.at[axis]-start.at[axis])>=0 && direction*(end.at[axis]-p.at[axis])>=0);
  const sorted = interval.sort((a,b)=>direction*(a.at[axis]-b.at[axis]));
  if (sorted.some((p,i)=>i>0 && p.at[axis]===sorted[i-1].at[axis])) {
    throw Error('Some pins share a location. Check their anchors before renumbering.');
  }
  return sorted.map(p=>p.pin);
}

export function renumberPins(circuit, ref, oldPins, first, last) {
  const a=Number(first), b=Number(last);
  if (!/^\d+$/.test(first) || !/^\d+$/.test(last) ||
      ![a,b].every(n=>Number.isSafeInteger(n)&&n>0) || Math.abs(a-b)+1!==oldPins.length) {
    throw Error(`Enter a consecutive range of ${oldPins.length} positive pin numbers.`);
  }
  const numbers = new Map(oldPins.map((pin,i)=>[String(pin),String(a+Math.sign(b-a)*i)]));
  const targets = new Set(numbers.values());
  const inventory = [...(circuit.physical_pins || []),...circuit.nets.flatMap(n=>n.nodes)];
  if (inventory.some(p=>p.ref===ref && targets.has(String(p.pin)) && !numbers.has(String(p.pin)))) {
    throw Error('A target pin number already belongs to a pin outside the selected range.');
  }
  for (const [pin,number] of numbers) if (pin===number) numbers.delete(pin);
  if (!numbers.size) return circuit;
  const changed = p=>p.ref===ref && numbers.has(String(p.pin));
  const nextPin = p=>changed(p)?editPinIdentity(p,ref,numbers.get(String(p.pin))):p;
  return editSourceIdentities({...circuit,
    physical_pins:(circuit.physical_pins||[]).map(nextPin),
    nets:circuit.nets.map(n=>n.nodes.some(changed)?{...n,confidence:null,source:null,
      metadata:{...n.metadata,evidence_stale:true},nodes:n.nodes.map(nextPin)}:n),
    review_hotspots:(circuit.review_hotspots||[]).map(h=>changed(h)?{...h,pin:numbers.get(String(h.pin)),stale:true,reviewed:false}:h),
  },ref,ref,numbers);
}

export function addICBody(circuit,{ref,value,page,bounds}) {
  const name=ref.trim().toUpperCase(), part=value.trim();
  if (!validRef.test(name) || circuit.components.some(c=>c.ref===name)) throw Error('Enter a new component reference.');
  if (!part || part.length>200) throw Error('Enter a part value of 1–200 characters.');
  const [left,top,right,bottom]=bounds;
  if (!validAt([left,top]) || !validAt([right,bottom]) || left>=right || top>=bottom) throw Error('Draw a box around the IC body.');
  const next=addPart(circuit,{ref:name,value:part,x:(left+right)/200,y:(top+bottom)/200});
  const meta=next.image_metadata||{};
  return {...next,image_metadata:{...meta,manual_bodies:[...(meta.manual_bodies||[]),{ref:name,page,bounds}]}};
}

export function assignWireEnd(circuit,{ref,page,at,pin,net}) {
  const number=pin.trim(), name=net.trim();
  if (!validAt(at) || !circuit.components.some(c=>c.ref===ref)) throw Error('Select a wire end for the IC.');
  if (!number || number.length>100 || /[\r\n]/.test(number)) throw Error('Enter a physical pin number.');
  if (!name || name.length>100 || /[\r\n"\\]/.test(name)) throw Error('Enter a valid net name.');
  if (netOfPin(circuit,ref,number)>=0 ||
      circuit.image_metadata?.manual_anchors?.some(a=>a.ref===ref && String(a.pin)===number)) throw Error(`${ref}.${number} is already placed. Use Edit to change its net.`);
  const next=movePin(circuit,ref,number,name);
  const meta=next.image_metadata||{};
  const frame=pageGeometry(circuit,page), bounds=meta.manual_bodies?.find(b=>b.ref===ref&&b.page===page)?.bounds;
  let observed;
  if (frame && bounds && !meta.pages) {
    const [x,y]=frame.toWorking(at);
    const corners=[[bounds[0],bounds[1]],[bounds[0],bounds[3]],[bounds[2],bounds[1]],[bounds[2],bounds[3]]].map(frame.toWorking);
    const xs=corners.map(p=>p[0]), ys=corners.map(p=>p[1]);
    observed={ref,pin:number,x,y,body:[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)]};
  }
  const physical=next.physical_pins||[];
  const existing=physical.find(p=>p.ref===ref && String(p.pin)===number);
  const metadata={...existing?.metadata,manual:true,...(observed?{observed_anchor:observed}:{})};
  const placed={ref,pin:number,electrical_type:'unknown',...existing,used:true,confidence:null,source:null,metadata};
  return {...next,
    physical_pins:existing?physical.map(p=>p===existing?placed:p):[...physical,placed],
    image_metadata:{...meta,manual_anchors:[...(meta.manual_anchors||[]),{ref,page,pin:number,at}]},
  };
}

export function acceptReviewFlag(circuit,item) {
  const meta=circuit.image_metadata||{};
  return {...circuit,image_metadata:{...meta,accepted_review_flags:[...(meta.accepted_review_flags||[]),item.id]},
    ...(item.hotspotId?{review_hotspots:circuit.review_hotspots.map(h=>h.id===item.hotspotId?{...h,reviewed:true}:h)}:{}),
  };
}

export function deleteObservedPin(circuit,ref,pin) {
  const number=String(pin), matches=p=>p.ref===ref && String(p.pin)===number;
  const next=disconnectPin(circuit,ref,number);
  return editSourceIdentities({...next,
    physical_pins:(next.physical_pins||[]).filter(p=>!matches(p)),
    review_hotspots:(next.review_hotspots||[]).filter(h=>!matches(h)),
  },ref,ref,new Map([[number,null]]));
}
