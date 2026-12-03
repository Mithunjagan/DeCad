import test from 'node:test';
import assert from 'node:assert/strict';
import {addICBody, assignWireEnd, bodySide, deleteObservedPin, pinsBetween, renumberPins, setPartValues} from '../app/bulk-review.mjs';
import {renameComponent, removeComponent, circuitErrors} from '../app/review-model.mjs';
import {sheetGeometry} from '../app/quick-fix.mjs';

const body=[20,20,60,60];
const baseline={
  components:[{ref:'U825',value:'UNKNOWN',x:.4,y:.4},{ref:'U2',value:'UNKNOWN'}],
  nets:[{name:'A',nodes:[{ref:'U825',pin:'2'}]},{name:'B',nodes:[{ref:'U825',pin:'1'}]}],
  physical_pins:[{ref:'U825',pin:'2',metadata:{observed_anchor:{ref:'U825',pin:'2',x:20,y:24}}},{ref:'U825',pin:'1'},{ref:'U825',pin:'3'}],
  image_metadata:{
    source_size:[100,100],
    pin_anchors:[
      {ref:'U825',pin:'2',x:20,y:24,body},{ref:'U825',pin:'1',x:20,y:34,body},
      {ref:'U825',pin:'9',x:60,y:30,body},
    ],
    pages:[{page:1,references:{U1:'U825'},metadata:{source_size:[100,100],pin_anchors:[
      {ref:'U1',pin:'2',x:20,y:24,body},{ref:'U1',pin:'1',x:20,y:34,body},
    ]}}],
    manual_links:[{page:1,a:{ref:'U825',pin:'2'},b:{ref:'U2',pin:'1'}}],
  },
};

test('bulk value applies to selected parts and rename keeps pins, links and page geometry',()=>{
  const next=renameComponent(setPartValues(baseline,['U825','U2'],'74F04'),0,'UB25');
  assert.deepEqual(next.components.map(c=>c.value),['74F04','74F04']);
  assert.ok(next.nets.every(n=>n.nodes[0].ref==='UB25'));
  assert.equal(next.physical_pins[0].metadata.observed_anchor.ref,'UB25');
  assert.equal(next.image_metadata.manual_links[0].a.ref,'UB25');
  assert.equal(next.image_metadata.pin_anchors[0].ref,'UB25');
  assert.equal(sheetGeometry(next,1).pins[0].ref,'UB25');
  assert.equal(baseline.components[0].ref,'U825');
  assert.deepEqual(circuitErrors(next),[]);
  const deleted=removeComponent(next,0);
  assert.equal(deleted.nets.length,0);
  assert.equal(sheetGeometry(deleted,1).pins.length,0);
  assert.deepEqual(deleted.image_metadata.manual_links,[]);
});

test('renumber follows sheet direction, handles swaps and preserves membership',()=>{
  const pins=sheetGeometry(baseline).pins.map(p=>({...p,side:bodySide(p.at,p.body)}));
  const range=pinsBetween(pins,pins[0],pins[1]);
  assert.deepEqual(range,['2','1']);
  const next=renumberPins(baseline,'U825',range,'1','2');
  assert.deepEqual(next.nets.map(n=>[n.name,n.nodes[0].pin]),[['A','1'],['B','2']]);
  assert.equal(next.physical_pins[0].metadata.observed_anchor.pin,'1');
  assert.equal(next.image_metadata.manual_links[0].a.pin,'1');
  assert.equal(sheetGeometry(next).pins[0].pin,'1');
  assert.throws(()=>renumberPins(baseline,'U825',range,'2','3'),/outside the selected/);
  assert.throws(()=>renumberPins(baseline,'U825',range,'3','7'),/consecutive/);
});

test('box an IC on a sheet and assign each clicked end to a named net',()=>{
  const boxed=addICBody(baseline,{ref:'u3',value:'74F74',page:1,bounds:[70,10,80,20]});
  const next=assignWireEnd(boxed,{ref:'U3',page:1,at:[70,15],pin:'1',net:'A'});
  assert.deepEqual(next.image_metadata.manual_bodies[0],{ref:'U3',page:1,bounds:[70,10,80,20]});
  assert.deepEqual(next.image_metadata.manual_anchors[0],{ref:'U3',page:1,pin:'1',at:[70,15]});
  assert.deepEqual(next.nets[0].nodes.map(p=>[p.ref,p.pin]),[['U825','2'],['U3','1']]);
  assert.deepEqual(circuitErrors(next),[]);
  assert.throws(()=>assignWireEnd(next,{ref:'U3',page:1,at:[70,16],pin:'1',net:'B'}),/already placed/);
});

test('deleting a phantom pin drops its observed inventory and source identity',()=>{
  const next=deleteObservedPin(baseline,'U825','2');
  assert.equal(next.nets.length,1);
  assert.ok(next.physical_pins.every(p=>p.ref!=='U825'||p.pin!=='2'));
  assert.deepEqual(sheetGeometry(next).pins.map(p=>p.pin),['1']);
  assert.equal(next.image_metadata.manual_links.length,0);
  assert.deepEqual(next.image_metadata.pages[0].references,{U1:'U825'});
});
