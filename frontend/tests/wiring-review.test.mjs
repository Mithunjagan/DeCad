import test from 'node:test';
import assert from 'node:assert/strict';
import {mergeNets} from '../app/review-model.mjs';
import {reviewFlags} from '../app/review-flags.mjs';
import {sheetGeometry} from '../app/quick-fix.mjs';
import {mergeLabelPins, netByPhysicalRoot, wiringFlagOrder} from '../app/wiring-review.mjs';

const pin = (ref, number = '1') => ({ref, pin:number});
const component = ref => ({ref, value:'TEST'});
const anchor = (ref, physical_net, x = 20, y = 20) => ({...pin(ref), x, y, physical_net});
const net = (name, ...refs) => ({name, nodes:refs.map(ref => pin(ref))});

test('Nets overlay follows current pin assignments and leaves split roots uncoloured', () => {
  const circuit = {nets:[net('D1','U1'),net('D2','U2')]};
  const pins = [{...pin('U1'),physical:10},{...pin('U2'),physical:10}];
  const labels = {external_labels:[{text:'D1'}],label_anchors:[{index:0,physical_net:20}]};
  const initial = netByPhysicalRoot(circuit,pins,labels);
  assert.equal(initial.get(10),null);
  assert.equal(initial.get(20),0);
  const merged = mergeNets(circuit,1,0);
  assert.equal(netByPhysicalRoot(merged,pins,labels).get(10),0);
  assert.deepEqual(merged.nets[0].nodes.map(p => p.ref),['U1','U2']);
  assert.equal(circuit.nets.length,2);
});

test('label merge takes literal aliases and unambiguous traces, preserving other labels and edits', () => {
  const refs = ['U1','U2','U3','U4','U5','U6','U7','U8','U9'];
  const circuit = {
    components:refs.map(component),
    nets:[net('CLOCK-','U1'),net('clock-','U2'),net('CLOCK','U3'),net('N_4','U4'),
      net('OTHER','U6'),{...net('N_7','U7'),metadata:{evidence_stale:true}},net('N_8','U8')],
    image_metadata:{
      source_size:[100,100],
      pin_anchors:[anchor('U4',1),anchor('U5',1),anchor('U6',2),anchor('U7',3),anchor('U8',4),anchor('U9',2)],
      external_labels:[{text:'CLOCK-'},{text:'CLK2-'}],
      label_anchors:[1,2,3,4].map(physical_net => ({index:0,physical_net})).concat({index:1,physical_net:4}),
    },
  };
  const updated = mergeLabelPins(circuit,' CLOCK- ');
  assert.deepEqual(updated.nets.find(n => n.name === 'CLOCK-').nodes.map(p => p.ref).sort(),['U1','U2','U4','U5']);
  assert.deepEqual(updated.nets.filter(n => n.name !== 'CLOCK-').map(n => n.name),['CLOCK','OTHER','N_7','N_8']);
  assert.equal(mergeLabelPins(circuit,'UNSEEN'),circuit);
  assert.equal(circuit.nets.length,7);
});

test('wiring queue ranks singletons, one-off labels and near ends from separate nets', () => {
  const circuit = {
    components:['U1','U2','U3'].map(component),
    nets:[net('ONE','U1'),net('TWO','U2','U3')],
    image_metadata:{
      source_size:[100,100],character_height:10,
      pin_anchors:[anchor('U1',1,10,20),anchor('U2',2,32,10),anchor('U3',3,60,32)],
      wires:[
        {id:1,p0:[10,20],p1:[28,20],traced_physical_net:1},
        {id:2,p0:[32,10],p1:[32,30],traced_physical_net:2},
        {id:3,p0:[30,32],p1:[60,32],traced_physical_net:3},
      ],
      wire_nodes:[
        {degree:1,x:28,y:20,physical_net:1},
        {degree:1,x:32,y:30,physical_net:2},
        {degree:2,x:32,y:29,physical_net:2},
      ],
      external_labels:[{text:'TWO',bbox:[32,1,45,5]}],
    },
  };
  const flags = wiringFlagOrder(reviewFlags(circuit,sheetGeometry(circuit),1));
  assert.deepEqual(flags.map(f => f.kind),['single-pin-net','single-label','near-wire']);
  assert.match(flags[2].text,/ONE.*TWO/);
  assert.deepEqual(flags[2].at.map(Math.round),[28,20]);
  const joined = mergeNets(circuit,1,0);
  assert.ok(!wiringFlagOrder(reviewFlags(joined,sheetGeometry(joined),1)).some(f => f.kind === 'near-wire'));
});


test('same printed label can be merged within one page without joining other pages', () => {
  const page = ref => ({
    source_size:[100,100],pin_anchors:[anchor(ref,1)],
    external_labels:[{text:'CLOCK'}],label_anchors:[{index:0,physical_net:1}],
  });
  const circuit = {
    components:['U1','U2','U3','U4'].map(component),
    nets:[net('PAGE1_CLOCK','U1'),net('PAGE1_N_1','U2'),net('PAGE2_CLOCK','U3'),net('PAGE2_N_1','U4')],
    image_metadata:{pages:[{page:1,metadata:page('U2')},{page:2,metadata:page('U4')}]},
  };
  const updated = mergeLabelPins(circuit,'CLOCK',2);
  assert.deepEqual(updated.nets.map(n => [n.name,...n.nodes.map(p => p.ref)]),
    [['PAGE1_CLOCK','U1'],['PAGE1_N_1','U2'],['PAGE2_CLOCK','U3','U4']]);
});
