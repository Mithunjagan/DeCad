'use client';
import DeCadMark from './DeCadMark';
import PremiumEmptyCanvas from './PremiumEmptyCanvas';

export function Icon({name, size = 18, ...props}) {
  const paths = {
    search: <><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></>,
    arrow: <path d="M5 12h14m-6-6 6 6-6 6"/>,
    plus: <path d="M12 5v14M5 12h14"/>,
    circuit: <><rect x="7" y="7" width="10" height="10" rx="2"/><path d="M9 3v4m6-4v4M9 17v4m6-4v4M3 9h4m-4 6h4m10-6h4m-4 6h4"/></>,
    spark: <><path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5Z"/></>,
    folder: <path d="M3 7V5h6l2 2h10v13H3Z"/>,
    upload: <><path d="M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6"/></>,
    panels: <><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M8 4v16m8-16v16"/></>,
    check: <path d="m5 12 4 4L19 6"/>,
    close: <path d="m6 6 12 12M6 18 18 6"/>,
    wave: <path d="M2 12h3l3-8 4 16 4-16 3 8h3"/>,
    shield: <><path d="m12 3 8 3v6c0 4-8 9-8 9s-8-5-8-9V6Z"/><path d="m8 12 3 3 5-6"/></>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}>{paths[name] || paths.circuit}</svg>;
}

export function Brand() {
  return <span className="studio-brand"><span className="brand-symbol"><DeCadMark className="decad-brand-mark" size={35}/></span><span>DeCad<span className="brand-period">.</span></span></span>;
}

// A decorative circuit drawing. It is deliberately labelled as an illustration,
// and is never used in place of a project's native schematic preview.
export function CircuitArtwork({compact = false}) {
  return <svg className={`circuit-artwork ${compact ? 'compact' : ''}`} viewBox="0 0 620 360" fill="none" role="img" aria-label="Illustration of an RC circuit">
    <defs><pattern id={compact ? 'grid-small' : 'grid-large'} width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="0.8" fill="currentColor" opacity=".18"/></pattern></defs>
    <rect width="620" height="360" fill={`url(#${compact ? 'grid-small' : 'grid-large'})`}/>
    <g className="art-wires" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M100 178v-72h112m76 0h132v60m0 28v70H100v-50m320-108h92v72m0 38v48h-92"/>
      <path d="m212 106 7-12 12 24 12-24 12 24 12-24 12 24 9-12"/>
      <circle cx="100" cy="196" r="18"/><path d="M93 190h14m-7-7v14m-6 9h12M398 166h44m-44 13h44m-22 0v15M493 178l38 19-38 19Zm38 0v38M310 264v18m-15 0h30m-24 6h18m-12 6h6"/>
      <circle cx="420" cy="106" r="3" fill="currentColor"/><circle cx="420" cy="264" r="3" fill="currentColor"/>
    </g>
    <g fill="currentColor" fontFamily="ui-monospace, monospace" fontSize="11" opacity=".6"><text x="229" y="76">R1 · 10kΩ</text><text x="450" y="173">C1</text><text x="450" y="190">100nF</text><text x="49" y="200">5V</text><text x="103" y="89">VIN</text><text x="423" y="89">VOUT</text><text x="330" y="292">GND</text></g>
    <g className="art-signal" stroke="currentColor" strokeWidth="2"><path d="M100 106h72"/><circle cx="172" cy="106" r="3" fill="currentColor"/></g>
  </svg>;
}

// A decorative recognized-sheet drawing: one buffer IC with the boxes recognition draws. It is labelled as an
// illustration and is never used in place of a project's native schematic preview.
export function RecognitionArtwork() {
  const left = [2, 4, 6, 8, 11, 13, 15, 17], right = [18, 16, 14, 12, 9, 7, 5, 3];
  return <svg className="circuit-artwork" viewBox="0 0 620 360" fill="none" role="img" aria-label="Illustration of a recognized 74F244 buffer with its pins, wires and net labels">
    <defs><pattern id="grid-recognized" width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="0.8" fill="currentColor" opacity=".18"/></pattern></defs>
    <rect width="620" height="360" fill="url(#grid-recognized)"/>
    <g className="art-wires" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
      <rect x="250" y="62" width="120" height="236" rx="4"/>
      {left.map((_, i) => <path key={`l${i}`} d={`M170 ${92 + i * 26}h80`}/>)}
      {right.map((_, i) => <path key={`r${i}`} d={`M370 ${92 + i * 26}h80`}/>)}
      <path d="M90 92h80M90 144h80M450 92h70v52h-70M450 248h90"/>
      <circle cx="170" cy="92" r="3" fill="currentColor"/><circle cx="520" cy="92" r="3" fill="currentColor"/>
    </g>
    <g fill="currentColor" fontFamily="ui-monospace, monospace" fontSize="11" opacity=".62">
      {left.map((pin, i) => <text key={`lp${i}`} x="238" y={88 + i * 26} textAnchor="end">{pin}</text>)}
      {right.map((pin, i) => <text key={`rp${i}`} x="382" y={88 + i * 26}>{pin}</text>)}
      <text x="310" y="170" textAnchor="middle" fontSize="13">U12</text><text x="310" y="188" textAnchor="middle" fontSize="13">74F244</text>
      <text x="92" y="84">DATA0</text><text x="92" y="136">DATA1</text><text x="470" y="240">BUS_EN</text>
    </g>
    <g className="art-signal" stroke="currentColor" strokeWidth="1.4" strokeDasharray="5 4">
      <rect x="282" y="152" width="56" height="44" rx="3"/><rect x="226" y="76" width="18" height="18" rx="2"/><rect x="378" y="128" width="18" height="18" rx="2"/><rect x="86" y="72" width="50" height="17" rx="2"/>
    </g>
  </svg>;
}

export function WelcomeScreen({localAvailable, onLocal, onGithub, busy, status}) {
  return <main className="studio-welcome">
    <nav className="welcome-nav" aria-label="Welcome"><Brand/><span className="welcome-nav-label">SCHEMATIC IMAGE TO ORCAD</span><span className="local-badge"><span/>Runs offline on this machine</span></nav>
    <div className="welcome-layout">
      <section className="welcome-copy"><div className="eyebrow"><span className="eyebrow-line"/> FROM PAPER TO A VERIFIED NETLIST.</div>
        <h1>Schematic images.<br/>Native<br/><em>OrCAD designs.</em></h1>
        <p>Upload a scan, PDF or image of a schematic. DeCad reads the parts, pins and wires, lets you check every connection against the source, then writes a native OrCAD Capture design and verifies its netlist.</p>
        <div className="welcome-actions"><button className="studio-primary" disabled={!localAvailable || busy} onClick={onLocal}>{busy ? 'Opening workspace…' : 'Open local workspace'}<Icon name="arrow"/></button><button className="welcome-github" onClick={onGithub}>Continue with GitHub <span>↗</span></button></div>
        <div className="welcome-assurance"><Icon name="shield" size={15}/> Nothing leaves this laptop. Native OrCAD Capture and KiCad.</div>
        {status !== 'Ready' && <p className="welcome-connection" role="status">{status}</p>}
        {!localAvailable && <p className="welcome-connection">Waiting for the local service. Start the DeCad launcher to open your workspace.</p>}
      </section>
      <section className="welcome-visual" aria-label="Recognition workflow preview"><div className="visual-kicker"><span>IMAGE → REVIEW → ORCAD → NETLIST</span><span>01 / PIPELINE</span></div>
        <div className="circuit-specimen"><div className="specimen-heading"><span><span className="specimen-dot"/> Recognized sheet</span><span>U12 · 74F244</span></div><RecognitionArtwork/><div className="specimen-bottom"><span>ILLUSTRATIVE SCHEMATIC</span><span>PARTS · PINS · NETS</span></div></div>
        <div className="wave-specimen"><div><Icon name="check"/><span>Netlist verified.<small>Capture readback matched 785/785 nets and 1,397/1,397 pins.</small></span></div><svg viewBox="0 0 240 60" aria-hidden="true"><path d="M0 30H240" fill="none" stroke="currentColor" opacity=".22"/>{[20, 70, 120, 170, 220].map(x => <path key={x} d={`M${x - 9} 30l6 6 12-14`} fill="none" stroke="currentColor" strokeWidth="2"/>)}</svg></div>
        <div className="visual-note"><span className="note-line"/> Measured on the demo samples: 228/245 exact pins.</div>
      </section>
    </div>
    <footer className="welcome-bottom"><span>BUILT FOR THE ORCAD WORKFLOW.</span><div><span>01 <b>Upload the sheet</b></span><span>02 <b>Review on the source</b></span><span>03 <b>Open in OrCAD Capture</b></span><span>04 <b>Verified netlist</b></span></div><span>DeCad © {new Date().getFullYear()}</span></footer>
  </main>;
}

export function EmptyCanvas({hasProject, onCreate, onImport, onPrompt}) {
  return <PremiumEmptyCanvas hasProject={hasProject} onCreate={onCreate} onImport={onImport} onPrompt={onPrompt}/>;
}
