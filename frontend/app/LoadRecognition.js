'use client';
import {useState} from 'react';
import WorkbenchDialog from './WorkbenchDialog';
import {readSavedRecognition, recognitionSourceName} from './saved-recognition.mjs';
import {circuitErrors} from './review-model.mjs';

export default function LoadRecognition({pid,request,onLoad,onClose}) {
 const [saved,setSaved]=useState(null),[source,setSource]=useState(null);
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 const load=async event=>{
  event.preventDefault();
  if(!saved||!source||busy)return;
  setBusy(true);setError('');
  try{
   const circuit=await readSavedRecognition(saved);
   const problems=circuitErrors(circuit);
   if(problems.length)throw Error(problems[0]);
   if(source.size>25*1024*1024)throw Error('Choose a source sheet smaller than 25 MB.');
   const name=recognitionSourceName(source.name);
   const base=`/projects/${pid}`;
   const reviewSource={name,path:`${base}/file?name=${encodeURIComponent('references/'+name)}`};
   circuit.image_metadata={...circuit.image_metadata,review_source:reviewSource};
   const backup=(async()=>{
    await request(`${base}/attachments?name=${encodeURIComponent(name)}`,{
     method:'POST',body:source,headers:{'Content-Type':source.type||'application/octet-stream'}
    });
    return (await request(`${base}/review/load`,{method:'POST',body:JSON.stringify(circuit)})).json();
   })();
   backup.catch(()=>{});
   onLoad({circuit,backup,localSource:{...reviewSource,file:source}});
  }catch(e){setError(e.message);}
  finally{setBusy(false);}
 };
 return <WorkbenchDialog title="Load saved recognition" busy={busy} onClose={onClose}>
  <p>Choose the recognition JSON and the matching source sheet used by recognition. The files open as a review draft in this project.</p>
  <form onSubmit={load}>
   <p><label>Recognition JSON <input type="file" accept=".json,application/json" disabled={busy} onChange={e=>setSaved(e.target.files[0])}/></label></p>
   <p><label>Matching source sheet <input type="file" accept=".png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff,.pdf" disabled={busy} onChange={e=>setSource(e.target.files[0])}/></label></p>
   {error&&<p role="alert" className="workflow-error">{error}</p>}
   <div className="modal-actions"><button type="submit" disabled={busy||!saved||!source}>{busy?'Loading saved recognition…':'Open review'}</button></div>
  </form>
 </WorkbenchDialog>;
}
