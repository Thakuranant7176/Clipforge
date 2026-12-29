import {useEffect, useRef, useState} from 'react';
import {api} from './Preferences';

type Preview = {
  ungraded:number; unselected:number; protected:number; files:number; bytes:number;
  resumable:boolean; live:boolean; revision:string; recovery_folder?:string;
};

function space(n:number) {
  const unit=n>=1e9?3:n>=1e6?2:n>=1e3?1:0;
  return (n/1000**unit).toLocaleString(undefined,{maximumFractionDigits:1})+' '+['B','KB','MB','GB'][unit];
}

export default function SessionCleanup({url,title,onClose,onDone}:{
  url:string; title:string; onClose:()=>void; onDone:(message:string)=>void;
}){
  const dialog=useRef<HTMLDialogElement>(null);
  const [preview,setPreview]=useState<Preview>();
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [refresh,setRefresh]=useState(0);
  const submitting=useRef(false);
  useEffect(()=>{
    const el=dialog.current!;
    el.showModal();
    return ()=>el.close();
  },[]);
  useEffect(()=>{
    let current=true;
    setError('');
    void api<Preview>(url).then(p=>{if(current)setPreview(p);})
      .catch(e=>{if(current)setError(e.message||'Could not check this session.');});
    return ()=>{current=false;};
  },[url,refresh]);

  async function confirm(){
    if(!preview||submitting.current)return;
    submitting.current=true;
    setBusy(true);
    try{
      const result=await api<Preview>(url,{confirm:true,revision:preview.revision});
      onDone(result.recovery_folder?
        'Session removed. Finder could not move the files to Trash. Review this folder before removing it manually — '+result.recovery_folder:
        'Session removed. '+space(result.bytes)+' moved to Trash. Empty Trash in Finder to reclaim space.');
    }catch(e){
      setPreview(undefined);
      setError(e instanceof Error?e.message:'Check Activity before trying again.');
      submitting.current=false;
      setBusy(false);
    }
  }

  return <dialog className="session-cleanup" ref={dialog} aria-labelledby="cleanup-heading"
    onCancel={e=>{e.preventDefault();if(!submitting.current)onClose();}}>
    <h3 id="cleanup-heading">Delete session?</h3>
    <p className="cleanup-title">{title}</p>
    {error?<p role="alert">{error}</p>:!preview?<p role="status">Checking clips and upload history…</p>:<>
      <div className="cleanup-size"><strong>{space(preview.bytes)}</strong> to Trash · {preview.files.toLocaleString()} {preview.files===1?'file':'files'}</div>
      {(preview.ungraded>0||preview.unselected>0)&&<div className="cleanup-warnings" role="alert">
        {preview.ungraded>0&&<p>{preview.ungraded} {preview.ungraded===1?'clip has':'clips have'} no rating yet.</p>}
        {preview.unselected>0&&<p>{preview.unselected} {preview.unselected===1?'clip was':'clips were'} never selected for upload. {preview.unselected===1?'It will':'They will'} leave My clips.</p>}
      </div>}
      <p>Moves temporary files, {preview.live?'live capture segments, ':''}analysis and unselected clips with their review footage to Trash.
        {preview.resumable?' You will lose the saved progress.':''}</p>
      <p>{preview.protected>0&&<strong>{preview.protected} selected or uploaded {preview.protected===1?'clip stays':'clips stay'} on this Mac. </strong>}
        Original imports, ratings, upload history and online posts stay safe.</p>
      <p>Empty Trash in Finder to free the space.</p>
    </>}
    <div className="button-row">
      <button type="button" className="secondary-button" autoFocus disabled={busy} onClick={onClose}>Cancel</button>
      {error?<button type="button" className="secondary-button" onClick={()=>setRefresh(v=>v+1)}>Check again</button>:
        <button type="button" className="cleanup-confirm" disabled={!preview||busy} onClick={()=>void confirm()}>{busy?'Removing…':'Move to Trash'}</button>}
    </div>
  </dialog>;
}
