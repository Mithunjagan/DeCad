'use client';
import {useState} from 'react';

export default function CaptureNetlistViewer({result,onDownload,containerRef}) {
 const [query,setQuery]=useState('');
 const search=query.trim().toUpperCase();
 const nets=result.nets.filter(net=>net.name.toUpperCase()!=='NC');
 const openPins=result.nets.find(net=>net.name.toUpperCase()==='NC')?.nodes.length||0;
 const matches=nets.filter(net=>!search||net.name.toUpperCase().includes(search)||net.nodes.some(node=>`${node.ref}.${node.pin}`.toUpperCase().includes(search)));
 const pinCount=rows=>rows.reduce((total,net)=>total+net.nodes.length,0);
 return <section ref={containerRef} className="orcad-netlist" aria-label="Generated Capture PCB netlist">
  <div className="orcad-netlist-head">
   <h3>Generated Capture PCB netlist</h3>
   <span>{nets.length} nets · {pinCount(nets)} connected pins{openPins?` · ${openPins} open ${openPins===1?'pin':'pins'}`:''} · {result.seconds} s</span>
  </div>
  {result.fidelity?.passed&&<p role="status">Matched all {result.fidelity.matched_nets} reviewed nets and {result.fidelity.matched_pins} pin assignments.</p>}
  {!!result.warnings?.length&&<details open className="orcad-howto"><summary>{result.warnings.length} Capture {result.warnings.length===1?'notice':'notices'}</summary><ul>
   {result.warnings.map((message,i)=><li key={i}>{message}</li>)}
  </ul></details>}
  <div className="orcad-netlist-tools">
   <input type="search" aria-label="Filter Capture nets" placeholder="Net name, U12, U12.5…" value={query} onChange={event=>setQuery(event.target.value)}/>
   <button onClick={()=>onDownload('native')}>Download pstxnet.dat</button>
   <button onClick={()=>onDownload('kicad-xml')}>Download KiCad XML</button>
  </div>
  {search&&<p role="status">{matches.length} matching nets · {pinCount(matches)} connected pins</p>}
  {matches.length?<div className="orcad-netlist-table"><table>
   <thead><tr><th scope="col">Net</th><th scope="col">Pins</th><th scope="col">Connections (part.pin)</th></tr></thead>
   <tbody>{matches.map(net=><tr key={net.name}><th scope="row">{net.name}</th><td>{net.nodes.length}</td><td className="orcad-pins">{net.nodes.map(node=>`${node.ref}.${node.pin}`).join('  ')}</td></tr>)}</tbody>
  </table></div>:<p>{search?'No matching Capture nets.':'No connected nets in this Capture snapshot.'}</p>}
  <details className="orcad-howto"><summary>Raw {result.filename}</summary>
   <pre className="orcad-native-netlist" tabIndex={0} aria-label={result.filename}>{result.text}</pre>
  </details>
 </section>;
}
