import test from 'node:test';
import assert from 'node:assert/strict';
import {reviewFlags} from '../app/review-flags.mjs';
import {sheetGeometry, reviewQueue, lowConfidence} from '../app/quick-fix.mjs';

test('priority flags find physical anomalies and count distinct printed labels on the sheet', () => {
  const c = {
    components: [{ref:'U1',value:'TEST',x:.4,y:.4},{ref:'R1',value:'1K',x:.42,y:.4}],
    nets: [{name:'ONLY',nodes:[{ref:'R1',pin:'7'}]}, {name:'TWICE',nodes:[{ref:'U1',pin:'1'},{ref:'U1',pin:'2'}]}],
    physical_pins: ['3','4','5','6','7'].map(pin=>({ref:'U1',pin})),
    image_metadata: {
      source_size:[100,100],
      pin_anchors:[{ref:'U1',pin:'1',x:20,y:24,body:[20,20,60,60]}],
      external_labels:[
        {text:'ONLY',bbox:[1,2,4,5]}, {text:'ONLY',bbox:[1,2,4,5]},
        {text:'TWICE',bbox:[10,2,14,5]}, {text:'twice',bbox:[20,2,24,5]},
      ],
    },
  };
  const g=sheetGeometry(c);
  const flags=reviewFlags(c,g,1,{TEST:4});
  assert.deepEqual(new Set(flags.map(f=>f.kind)),new Set(['passive-pin','package-pins','overlap','single-label','single-pin-net']));
  assert.equal(flags.filter(f=>f.kind==='single-label').length,1);
  assert.deepEqual(reviewQueue(c,g,lowConfidence(c),new Map(),1,flags).slice(0,flags.length),flags);
  c.image_metadata.accepted_review_flags=[flags[0].id];
  assert.ok(!reviewFlags(c,g,1,{TEST:4}).some(f=>f.id===flags[0].id));
});
