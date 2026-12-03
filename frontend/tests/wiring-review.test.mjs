import test from 'node:test';
import assert from 'node:assert/strict';
import {mergeNets} from '../app/review-model.mjs';
import {reviewFlags} from '../app/review-flags.mjs';
import {netOfPin, sheetGeometry} from '../app/quick-fix.mjs';
import {connectSheetPins, detachSheetPin, hiddenWireIds, mergeLabelPins, netByPhysicalRoot, renameSheetNet,
  splitSheetWire, wireNetIndexes, wiringFlagOrder} from '../app/wiring-review.mjs';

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

test('a cut changes the logical net and overlay on its page only', () => {
  const pins = [{...pin('U0'), at:[30,20], physical:7}, {...pin('U1'), at:[10,20], physical:7},
    {...pin('U2'), at:[70,20], physical:7}];
  const wires = [[10,30],[30,50],[50,70]].map(([a,b],id)=>({id, a:[a,20], b:[b,20], physical:7}));
  const geometry = {pins,wires};
  const circuit = {nets:[net('SIGNAL','U1','U2')]};
  const split = splitSheetWire(circuit,geometry,2,1,0);
  assert.deepEqual(split.nets.map(n=>[n.name,...n.nodes.map(p=>p.ref)]),[['SIGNAL','U1'],['SPLIT_1','U2']]);
  assert.deepEqual([...hiddenWireIds(split,2)],[1]);
  assert.equal(hiddenWireIds(split,1).size,0);
  assert.equal(split.image_metadata.manual_wiring,true);
  const roots = netByPhysicalRoot(split,pins);
  const visible = wires.filter(w=>!hiddenWireIds(split,2).has(w.id));
  const overlay = wireNetIndexes({pins,wires:visible},roots,p=>netOfPin(split,p.ref,p.pin));
  assert.deepEqual([...overlay],[[0,0],[2,1]]);

  const bypass = {...circuit,image_metadata:{manual_links:[{page:2,a:pin('U1'),b:pin('U2')}]}};
  assert.equal(splitSheetWire(bypass,geometry,2,1,0),bypass);
});

test('sheet pin edits preserve literal IDs, clear stale links and support rename', () => {
  const a = pin('U1','01'), b = pin('U2','B2'), c = pin('U3');
  const original = {nets:[{name:'N_1',nodes:[a]},{name:'CLOCK',nodes:[b,c]}]};
  const connected = connectSheetPins(original,1,a,b);
  assert.deepEqual(connected.nets[0].nodes.map(p=>p.pin),['B2','1','01']);
  assert.equal(connectSheetPins(connected,1,a,b),connected);
  const split = detachSheetPin(connected,a,true);
  assert.deepEqual(split.image_metadata.manual_links,[]);
  assert.equal(netOfPin(split,'U1','01'),1);
  const disconnected = detachSheetPin(split,c);
  assert.equal(netOfPin(disconnected,'U3','1'),-1);
  const renamed = renameSheetNet(disconnected,0,' CLOCK_OUT ');
  assert.equal(renamed.nets[0].name,'CLOCK_OUT');
  assert.equal(renameSheetNet(renamed,0,'CLOCK_OUT'),renamed);
  assert.equal(original.nets.length,2);
});

test('a later cut leaves a previously cut and relabeled island on its current net', () => {
  const pins = [10,30,90].map((x,i)=>({...pin(`U${i+1}`),at:[x,20],physical:7}));
  const wires = [[10,30],[30,50],[50,70],[70,90]].map(([a,b],id)=>({id,a:[a,20],b:[b,20],physical:7}));
  const geometry = {pins,wires};
  const original = {nets:[net('SIGNAL','U1','U2','U3')]};
  const cut = splitSheetWire(original,geometry,1,2,0);
  assert.equal(cut.nets.length,2);
  const joined = renameSheetNet(cut,1,'SIGNAL');
  assert.equal(joined.nets.length,1);
  assert.equal(splitSheetWire(joined,geometry,1,1,0),joined);
  assert.equal(splitSheetWire(joined,geometry,1,2,0,true),joined);
});

test('cutting a merged net carries a separately traced branch with its manual link', () => {
  const pins = [[10,20,7],[30,20,7],[80,20,7],[20,70,8],[80,70,8]]
    .map(([x,y,physical],i)=>({...pin(`U${i+1}`),at:[x,y],physical}));
  const wires = [[10,30,20,7],[30,80,20,7],[20,80,70,8]]
    .map(([a,b,y,physical],id)=>({id,a:[a,y],b:[b,y],physical}));
  const original = {nets:[net('SIGNAL','U1','U2','U3'),net('REMOTE','U4','U5')]};
  const joined = connectSheetPins(original,1,pins[2],pins[3]);
  const cut = splitSheetWire(joined,{pins,wires},1,1,0);
  assert.deepEqual(cut.nets.map(n=>[n.name,...n.nodes.map(p=>p.ref)]),
    [['SIGNAL','U1','U2'],['SPLIT_1','U3','U4','U5']]);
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
