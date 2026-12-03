import test from 'node:test';
import assert from 'node:assert/strict';
import {connectPins,disconnectPin,deleteWire,renameNet,setValue,addPart,nextRef,sheetGeometry,netlistText,lowConfidence,reviewQueue,netOfPin} from '../app/quick-fix.mjs';
import {circuitErrors} from '../app/review-model.mjs';

const base={components:[{ref:'U1',value:'74F00'},{ref:'R1',value:'1K'},{ref:'R2',value:'1K'}],
 nets:[{name:'A',confidence:.9,source:'wire_trace',nodes:[{ref:'U1',pin:'1',confidence:.9,source:'wire_trace'},{ref:'R1',pin:'1'}]},{name:'N_7',nodes:[{ref:'R2',pin:'1'}]}]};

test('connect merges two nets and keeps the printed name',()=>{
 const out=connectPins(base,{ref:'R2',pin:'1'},{ref:'U1',pin:'1'});
 assert.equal(out.nets.length,1);assert.equal(out.nets[0].name,'A');assert.equal(out.nets[0].nodes.length,3);
 assert.equal(out.nets[0].confidence,null);assert.deepEqual(circuitErrors(out),[]);assert.equal(base.nets.length,2);
});
test('connect keeps a source label when an anonymous traced net was selected first',()=>{
 const traced={...base,nets:[base.nets[0],{...base.nets[1],name:'N00007_3'}]};
 assert.equal(connectPins(traced,{ref:'R2',pin:'1'},{ref:'U1',pin:'1'}).nets[0].name,'A');
 const printed={...traced,nets:[base.nets[0],{...traced.nets[1],name:'N00007',source:'net_label'}]};
 assert.equal(connectPins(printed,{ref:'R2',pin:'1'},{ref:'U1',pin:'1'}).nets[0].name,'N00007');
});
test('connect adds a loose pin or creates a new net for two loose pins',()=>{
 const one=connectPins(base,{ref:'U1',pin:'1'},{ref:'R2',pin:'2'});assert.equal(netOfPin(one,'R2','2'),0);
 const two=connectPins(base,{ref:'U1',pin:'2'},{ref:'R1',pin:'2'});assert.equal(two.nets.length,3);assert.equal(two.nets[2].nodes.length,2);
 assert.deepEqual(circuitErrors(two),[]);assert.equal(connectPins(base,{ref:'U1',pin:'1'},{ref:'R1',pin:'1'}),base);
});
test('disconnect removes one pin and drops an emptied net',()=>{
 const out=disconnectPin(base,'R2','1');assert.equal(out.nets.length,1);
 const kept=disconnectPin(base,'R1','1');assert.deepEqual(kept.nets[0].nodes.map(n=>n.ref),['U1']);
});
test('rename trims names; set value and add part keep the graph valid',()=>{
 assert.equal(renameNet(base,1,' CLK ').nets[1].name,'CLK');
 assert.equal(setValue(base,'R1','4K7').components[1].value,'4K7');
 assert.equal(nextRef(base,'R'),'R3');
 const added=addPart(base,{ref:'U2',value:'74F240',x:.5,y:.5,pins:['1','2']});
 assert.equal(added.components.length,4);assert.equal(added.physical_pins.length,2);assert.deepEqual(circuitErrors(added),[]);
 assert.equal(addPart(base,{ref:'U1',value:'X'}),base);
});
const sheet={...base,image_metadata:{source_size:[1000,1000],source_affine:[[1,0,0],[0,1,0]],
 pin_anchors:[{ref:'U1',pin:'1',x:100,y:100,physical_net:5},{ref:'R1',pin:'1',x:300,y:100,physical_net:5}],
 wires:[{id:1,p0:[100,100],p1:[200,100],traced_physical_net:5},{id:2,p0:[200,100],p1:[300,100],traced_physical_net:5}]}};
test('sheet geometry converts source pixels to percent',()=>{
 const g=sheetGeometry(sheet);assert.equal(g.pins.length,2);assert.deepEqual(g.pins[1].at,[30,10]);assert.equal(g.wires.length,2);
});
test('deleting the only wire between two pins splits the net',()=>{
 const g=sheetGeometry(sheet),out=deleteWire(sheet,g,2);
 assert.equal(out.nets.length,3);assert.equal(netOfPin(out,'U1','1')===netOfPin(out,'R1','1'),false);assert.deepEqual(circuitErrors(out),[]);
});
test('netlist text and low-confidence queue reflect the current state',()=>{
 assert.match(netlistText(base),/NET A: U1\.1 R1\.1/);
 const weak=lowConfidence({...sheet,nets:[{...sheet.nets[0],nodes:[{ref:'U1',pin:'1',confidence:.3,source:'erc_healed'},{ref:'R1',pin:'1'}]},sheet.nets[1]]});
 assert.ok(weak.isPin('U1','1'));
 const index=new Map([['U1\u00001',0]]),queue=reviewQueue(sheet,sheetGeometry(sheet),weak,index);
 assert.ok(queue.some(q=>q.ref==='U1'));assert.ok(queue.some(q=>q.ref==='R1'&&/no net/.test(q.text)));
});
import {movePin} from '../app/quick-fix.mjs';
test('move pin joins an existing net or creates a named one; rename to an existing name merges',()=>{
 const moved=movePin(base,'R1','1','N_7');assert.equal(moved.nets.find(n=>n.name==='N_7').nodes.length,2);assert.equal(moved.nets.find(n=>n.name==='A').nodes.length,1);
 const created=movePin(base,'U1','3','CLK');assert.deepEqual(created.nets.at(-1),{name:'CLK',metadata:{evidence_stale:true,manual:true},confidence:null,source:null,nodes:[{ref:'U1',pin:'3',confidence:null,source:null}]});
 assert.equal(movePin(base,'U1','1','A'),base);
 const merged=renameNet(base,1,'A');assert.equal(merged.nets.length,1);assert.equal(merged.nets[0].nodes.length,3);assert.deepEqual(circuitErrors(merged),[]);
 assert.equal(renameNet(base,0,'bad"name'),base);
});
test('next-check queue keeps only the 15 least-confident items, lowest first',()=>{
 const many={components:[{ref:'U1',value:'UNKNOWN',x:.5,y:.5}],nets:[],review_hotspots:Array.from({length:40},(_,i)=>({id:`h${i}`,reason:`r${i}`,bbox:[i*10,10,i*10+5,15],source_width:1000,source_height:100,confidence:.9-i*.01}))};
 const geometry=sheetGeometry({...many,image_metadata:{source_size:[1000,100]}});
 const queue=reviewQueue(many,{...geometry,parts:[{ref:'U1',at:[50,50]}]},lowConfidence(many),new Map());
 assert.equal(queue.length,15);assert.equal(queue.total,41);
 assert.equal(queue[0].ref,'U1');assert.equal(queue[0].confidence,.2);
 assert.ok(queue.every((q,i)=>i===0||queue[i-1].confidence<=q.confidence));
});
