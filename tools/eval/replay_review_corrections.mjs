// Replay the existing per-item review operations and the new bulk operations against
// an independent reference graph. Inputs and corrected circuit files live outside Git.
import assert from 'node:assert/strict';
import {readFileSync, writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {performance} from 'node:perf_hooks';
import * as current from '../../frontend/app/quick-fix.mjs';
import * as model from '../../frontend/app/review-model.mjs';
import * as bulk from '../../frontend/app/bulk-review.mjs';

const [baselineApp, recognizedPath, truthPath, outputPath, planPath] = process.argv.slice(2);
if (!outputPath) {
  console.error('Usage: node replay_review_corrections.mjs BASELINE_APP RECOGNIZED_JSON TRUTH_JSON CORRECTED_JSON [PLAN_JSON]');
  process.exit(2);
}
const moduleAt = name => import(pathToFileURL(resolve(baselineApp, name)).href);
const baseline = await moduleAt('quick-fix.mjs');
const baselineModel = await moduleAt('review-model.mjs');
const read = path => JSON.parse(readFileSync(path,'utf8').replace(/^\uFEFF/,''));
const recognized = read(recognizedPath), truth = read(truthPath), plan = planPath ? read(planPath) : {};
const key = ({ref,pin}) => JSON.stringify([ref,pin]);
const pinMap = circuit => new Map(circuit.nets.flatMap(n=>n.nodes.map(p=>[key(p),n.name])));
const parts = circuit => new Map(circuit.components.map(c=>[c.ref,c.value]));
const audit = circuit => ({
  parts:[...parts(circuit)].sort(),
  nets:circuit.nets.map(n=>[n.name,n.nodes.map(key).sort()]).sort(),
});

assert.deepEqual(model.circuitErrors(truth),[]);
const desiredParts = parts(truth), desiredPins = pinMap(truth);
const boxes = new Map((plan.boxes||[]).map(box=>[box.ref,box]));

function replay(useBulk) {
  const edits = useBulk ? current : baseline, review = useBulk ? model : baselineModel;
  let circuit = recognized;
  const actions = {};
  const apply = (label, next) => {
    if (next === circuit) return;
    circuit = next;
    actions[label] = (actions[label]||0)+1;
  };
  for (const [oldRef,newRef] of Object.entries(plan.renames||{})) {
    const index=circuit.components.findIndex(c=>c.ref===oldRef);
    assert.ok(index>=0 && !circuit.components.some(c=>c.ref===newRef) && desiredParts.has(newRef));
    apply('rename reference',review.renameComponent(circuit,index,newRef));
  }
  for (const {ref} of circuit.components) {
    if (desiredParts.has(ref)) continue;
    apply('delete part',review.removeComponent(circuit,circuit.components.findIndex(c=>c.ref===ref)));
  }
  if (useBulk) {
    for (const {ref,oldPins,first,last} of plan.sequences||[]) {
      apply('fill pin sequence',bulk.renumberPins(circuit,ref,oldPins,first,last));
    }
  }
  const groups = new Map();
  for (const part of truth.components) {
    const existing=circuit.components.find(c=>c.ref===part.ref);
    if (!existing) {
      const box=boxes.get(part.ref);
      if (useBulk && box) apply('draw IC box',bulk.addICBody(circuit,{...part,...box}));
      else {
        const [left,top,right,bottom]=box?.bounds||[];
        apply('add part',edits.addPart(circuit,{...part,x:(left+right)/200,y:(top+bottom)/200}));
      }
    } else if (existing.value!==part.value) {
      if (useBulk) groups.set(part.value,[...(groups.get(part.value)||[]),part.ref]);
      else apply('set individual value',edits.setValue(circuit,part.ref,part.value));
    }
  }
  for (const [value,refs] of groups) {
    if (refs.length>1) apply('set selected values',bulk.setPartValues(circuit,refs,value));
    else apply('set individual value',edits.setValue(circuit,refs[0],value));
  }
  for (const [terminal] of pinMap(circuit)) {
    if (desiredPins.has(terminal)) continue;
    const [ref,pin]=JSON.parse(terminal);
    apply('disconnect pin',edits.disconnectPin(circuit,ref,pin));
  }
  // Reuse the existing whole-net rename when every retained terminal goes to one net.
  for (const {name,nodes} of circuit.nets) {
    const index=circuit.nets.findIndex(n=>n.name===name);
    const targets=new Set(nodes.map(p=>desiredPins.get(key(p))));
    if (index<0 || targets.size!==1 || targets.has(name)) continue;
    apply('rename or merge net',edits.renameNet(circuit,index,targets.values().next().value));
  }
  const placed=pinMap(circuit);
  for (const net of truth.nets) for (const {ref,pin} of net.nodes) {
    if (placed.get(key({ref,pin}))===net.name) continue;
    const box=boxes.get(ref), at=box?.ends?.[pin];
    if (useBulk && at) apply('assign clicked wire end',bulk.assignWireEnd(circuit,{ref,pin,net:net.name,page:box.page,at}));
    else apply('move or add pin',edits.movePin(circuit,ref,pin,net.name));
  }
  return {circuit,actions};
}

const times=[[],[]], results=[];
for(let verificationRound=0;verificationRound<27;verificationRound++){
  for(const version of verificationRound%2 ? [1,0] : [0,1]){
    const start=performance.now(),result=replay(Boolean(version)),ms=performance.now()-start;
    results[version]=result;
    if(verificationRound>=7)times[version].push(ms);
  }
}
const expected=audit(truth);
for(const result of results){
  assert.deepEqual(model.circuitErrors(result.circuit),[]);
  assert.deepEqual(audit(result.circuit),expected);
}
const metrics=results.map(({actions},i)=>({
  median_ms:Number(((times[i].sort((a,b)=>a-b)[9]+times[i][10])/2).toFixed(3)),
  actions:Object.values(actions).reduce((sum,count)=>sum+count,0),
  operations:actions,
}));
writeFileSync(outputPath,JSON.stringify(results[1].circuit,null,2));
console.log(JSON.stringify({
  parts:truth.components.length,nets:truth.nets.length,connected_pins:desiredPins.size,
  before:metrics[0],after:metrics[1],comparison:'Exact part values and named net membership against supplied transcription.',
},null,2));
