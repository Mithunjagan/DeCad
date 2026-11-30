import test from 'node:test';
import assert from 'node:assert/strict';
import {netGeometry,componentGeometry} from '../app/source-net.mjs';
import {mergeNets,splitPin,renameComponent,removeComponent,electricalWarnings} from '../app/review-model.mjs';

test('net overlay inverts source transform, scopes pages and excludes buses',()=>{
 const graph={image_metadata:{pages:[{page:2,references:{U1:'U_P2_1'},metadata:{source_size:[100,50],source_affine:[[2,0,0],[0,2,0]],
  pin_anchors:[{ref:'U1',pin:'1',x:40,y:30,physical_net:7}],wires:[{id:1,p0:[40,30],p1:[80,30],traced_physical_net:7},{id:2,p0:[40,30],p1:[90,30],traced_physical_net:7,bus:true}]}}]}};
 const net={nodes:[{ref:'U_P2_1',pin:'1'}]};
 assert.deepEqual(netGeometry(graph,net,2),{pins:[{ref:'U_P2_1',pin:'1',at:[20,30]}],segments:[{id:1,a:[20,30],b:[40,30]}]});
 assert.deepEqual(netGeometry(graph,net,1),{pins:[],segments:[]});
 assert.deepEqual(netGeometry(graph,{...net,metadata:{evidence_stale:true}},2),{pins:[],segments:[]});
});

test('split and merge update physical membership and invalidate old confidence',()=>{
 const graph={components:[{ref:'U1',value:'X'}],nets:[{name:'A',confidence:.9,nodes:[{ref:'U1',pin:'1'},{ref:'U1',pin:'2'}]},{name:'B',nodes:[{ref:'U1',pin:'3'}]}]};
 const split=splitPin(graph,0,1);assert.equal(split.nets.length,3);assert.equal(split.nets[2].nodes[0].pin,'2');assert.equal(split.nets[2].metadata.evidence_stale,true);
 const merged=mergeNets(split,2,1);assert.equal(merged.nets.length,2);assert.deepEqual(merged.nets[1].nodes.map(p=>p.pin),['3','2']);
 assert.equal(merged.nets[1].confidence,null);assert.equal(graph.nets[0].nodes.length,2);
});

test('reference edits preserve unassigned inventory and remove deleted physical pins',()=>{
 const graph={components:[{ref:'U1',value:'X'}],nets:[],physical_pins:[{ref:'U1',pin:'15',used:true,metadata:{td9_attributes:{NodeName:'U1_15'}}}]};
 const renamed=renameComponent(graph,0,'U2');assert.equal(renamed.physical_pins[0].ref,'U2');assert.equal(renamed.physical_pins[0].metadata.td9_attributes.NodeName,'U2_15');
 assert.equal(removeComponent(renamed,0).physical_pins.length,0);
});

test('explicit passive package conflicts and unlocated connector labels require review without removing observations',()=>{
 const graph={components:[{ref:'R1',value:'10K',library:'Device:R'},{ref:'U1',value:'UNKNOWN'},{ref:'P0',value:'CONNECTOR'}],nets:[{name:'A',nodes:[{ref:'R1',pin:'4'},{ref:'U1',pin:'4'}]}]};
 const before=structuredClone(graph),warnings=electricalWarnings(graph);
 assert.equal(warnings.length,2);assert.match(warnings[0],/R1\.4/);assert.match(warnings[1],/P0/);assert.deepEqual(graph,before);
});

test('component boxes use page coordinates and current graph pin assignments',()=>{
 const graph={components:[{ref:'U_P2_1',value:'74F244'}],physical_pins:[{ref:'U_P2_1',pin:2}],
  nets:[{name:'CLK',nodes:[{ref:'U_P2_1',pin:'1'}]}],image_metadata:{pages:[{
   page:2,references:{U1:'U_P2_1'},metadata:{source_size:[100,80],source_affine:[[2,0,6],[0,2,4]],
    pin_anchors:[{ref:'U1',pin:1,x:26,y:36,body:[26,36,66,84]},
                 {ref:'U1',pin:1,x:26,y:36,body:[26,36,66,84]}]}}]}};
 const [part]=componentGeometry(graph,2);
 assert.equal(part.component.ref,'U_P2_1');
 assert.deepEqual(part.bounds,[10,20,30,50]);
 assert.deepEqual(part.pins,[
  {pin:'1',net:graph.nets[0],index:0,at:[10,20]},
  {pin:'2'}
 ]);
 assert.deepEqual(componentGeometry(graph,1),[]);
});

test('component overlay skips boxes with no unique owner and parts without usable boxes',()=>{
 const graph={components:[{ref:'U1',x:.15,y:.15},{ref:'U2',x:.35,y:.35},{ref:'U3',x:.38,y:.38},
  {ref:'U4',x:.9,y:.9},{ref:'R1'}],nets:[],image_metadata:{source_size:[100,100],
  component_bodies:[[10,10,20,20],[30,30,40,40],[90,90,80,85]],
  passive_bodies:[{ref:'R1',body:[55,55,60,60]}]}};
 assert.deepEqual(componentGeometry(graph).map(({component,bounds})=>[component.ref,bounds.map(Math.round)]),
  [['R1',[55,55,60,60]],['U1',[10,10,20,20]]]);
 assert.deepEqual(componentGeometry({...graph,image_metadata:{source_size:[100,100]}}),[]);
 assert.deepEqual(componentGeometry({...graph,image_metadata:{source_size:[100,100],pin_anchors:[null],component_bodies:{}}}),[]);
});
