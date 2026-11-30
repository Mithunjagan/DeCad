import test from 'node:test';
import assert from 'node:assert/strict';
import {liveRecognition, ocrRuntimeLabel, recognitionSteps} from '../app/ocr-runtime.mjs';

test('GPU configuration never claims verified or active CUDA',()=>{
  assert.match(ocrRuntimeLabel({requested:'cuda',worker_configured:true,state:'idle'}),/not yet verified/);
  assert.equal(ocrRuntimeLabel({device:'cuda',gpu_verified:true,state:'completed'},true),'Preparing recognition');
  assert.equal(ocrRuntimeLabel({requested:'cpu',state:'idle'}),'CPU recognition selected');
});
test('live execution labels distinguish CUDA OCR, CPU tracing and runtime errors',()=>{
  assert.equal(ocrRuntimeLabel({device:'cuda',gpu_verified:true,state:'running',stage:'wiring'},true),'CUDA OCR · tracing connections');
  assert.equal(ocrRuntimeLabel({device:'cpu',state:'running'}),'CPU recognition running');
  assert.equal(ocrRuntimeLabel({device:'cuda',gpu_verified:true,state:'failed'}),'OCR runtime failed');
});

test('recognition progress ignores old jobs and preserves reported zeros',()=>{
  const startedAt = 10_000;
  const previous = {started: 9, state: 'completed', progress: {parts_found: 42}};
  assert.deepEqual(liveRecognition(previous, startedAt), {step: 0, progress: undefined, runtime: null});

  const current = {started: 10.1, state: 'running', stage: 'wiring',
    progress: {phase: 'finding_parts', parts_found: 2, pins_read: 0}};
  assert.deepEqual(liveRecognition(current, startedAt), {step: 1, progress: current.progress, runtime: current});
});

test('recognition shows the active stage and handles a status without progress',()=>{
  const base = {started: 11, state: 'running'};
  for (const [index, [phase]] of recognitionSteps.entries()) {
    assert.equal(liveRecognition({...base, progress: {phase}}, 10_000).step, index);
  }
  assert.equal(liveRecognition({...base, stage: 'ocr'}, 10_000).step, 0);
  assert.equal(liveRecognition({...base, stage: 'wiring'}, 10_000).step, 2);
  assert.equal(liveRecognition({...base, state: 'completed'}, 10_000).step, 3);
});
