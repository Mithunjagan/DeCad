'use client';
import {useEffect, useState} from 'react';
import {liveRecognition, ocrRuntimeLabel, recognitionSteps} from './ocr-runtime.mjs';

const phases = {
  upload: ['Reading your attachment', 'Sending the source to your local workspace.'],
  design: ['Working on your circuit', 'Your request is running. Changes appear when ready.'],
  plan: ['Preparing your design review', 'The model is considering your circuit request.'],
  apply: ['Applying your reviewed design', 'Writing the schematic and checking the result.'],
  export: ['Preparing your OrCAD design', 'Generating the design and verifying it in Capture.'],
};

function ActivityCircuit() {
  return (
    <div className="activity-circuit" aria-hidden="true">
      <svg viewBox="0 0 280 88" fill="none">
        <g className="activity-traces">
          <path d="M10 26h52l18 18h38M16 66h52l12-12h38M162 34h34l18-18h54M162 54h36l16 16h54"/>
          <path d="M104 10v12l24 12M142 64v14h36"/>
        </g>
        <g className="activity-flow">
          <path d="M10 26h52l18 18h38M16 66h52l12-12h38M162 34h34l18-18h54M162 54h36l16 16h54"/>
        </g>
        <g className="activity-nodes">
          <circle cx="10" cy="26" r="3"/><circle cx="16" cy="66" r="3"/>
          <circle cx="268" cy="16" r="3"/><circle cx="268" cy="70" r="3"/>
        </g>
        <rect className="activity-chip" x="118" y="22" width="44" height="44" rx="10"/>
        <path className="activity-core" d="m140 31 3.5 9.5L153 44l-9.5 3.5L140 57l-3.5-9.5L127 44l9.5-3.5Z"/>
      </svg>
      <span className="activity-live">IN PROGRESS</span>
    </div>
  );
}

function RecognitionActivity({runtime, startedAt, elapsed}) {
  const {step, progress, runtime: current} = liveRecognition(runtime, startedAt);
  const runtimeLabel = current?.state === 'running' && current.gpu_verified
    ? 'NVIDIA CUDA OCR' : ocrRuntimeLabel(current, true);
  const counts = [
    ['Parts found', progress?.parts_found],
    ['Pins read', progress?.pins_read],
    ['Nets traced', progress?.nets_traced],
  ];
  return <section className="assistant-activity recognition-activity" aria-label="Recognition progress">
    <ActivityCircuit/>
    <div className="recognition-activity-header">
      <strong>Reading the schematic</strong>
      <span>Elapsed <time dateTime={`PT${elapsed}S`}>{formatElapsed(elapsed)}</time></span>
    </div>
    <span className="recognition-announcement" role="status">{recognitionSteps[step][1]}</span>
    <ol className="recognition-steps" aria-label="Recognition stages">
      {recognitionSteps.map(([key, label], index) => <li key={key}
        data-done={index < step} aria-current={index === step ? 'step' : undefined}>{label}</li>)}
    </ol>
    <dl className="recognition-counts">
      {counts.map(([label, count]) => <div key={label}>
        <dt>{label}</dt>
        <dd>{count ?? <span aria-label="Waiting for count">—</span>}</dd>
      </div>)}
    </dl>
    {current?.state !== 'completed' && <p className="recognition-runtime">{runtimeLabel}</p>}
  </section>;
}

function formatElapsed(elapsed) {
  return elapsed < 60 ? `${elapsed}s` : `${Math.floor(elapsed / 60)}m ${elapsed % 60}s`;
}

export default function AssistantActivity({phase = 'design', runtime, recognitionStarted}) {
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    const start = phase === 'recognize' && recognitionStarted ? recognitionStarted : Date.now();
    const tick = () => setElapsed(Math.max(0, Math.floor((Date.now() - start) / 1000)));
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [phase, recognitionStarted]);
  if (phase === 'recognize') return <RecognitionActivity runtime={runtime} startedAt={recognitionStarted} elapsed={elapsed}/>;
  const [title, detail] = phases[phase] || phases.design;
  return <div className="assistant-activity" data-phase={phase}>
    <ActivityCircuit/>
    <div className="activity-copy" role="status"><strong>{title}<span className="activity-ellipsis" aria-hidden="true">…</span></strong><p>{detail}</p></div>
    <div className="activity-footer" aria-hidden="true"><span className="activity-dot"/>Design assistant<span>{formatElapsed(elapsed)}</span></div>
  </div>;
}
