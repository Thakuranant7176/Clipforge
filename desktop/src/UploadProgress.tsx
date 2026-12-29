import {useEffect,useRef,useState} from 'react';

type Transfer={sent:number;total:number;bytes_per_second:number|null};
type Row={
  clip:string;account:string;group_id:string|null;group_name:string|null;name:string;provider:string;
  title:string;state:string;due:number;attempts:number;batch:number;transfer?:Transfer;
};
const waiting=(s:string)=>s==='queued'||s==='ig_queued';
const sending=(s:string)=>s==='sending'||s==='ig_sending';
const ready=(s:string)=>s==='verified'||s==='ig_ready'||s==='confirmed';
export const inQueue=(s:string)=>waiting(s)||sending(s)||['checking','ig_processing','ig_polling','ig_publishing'].includes(s);
const providers:Record<string,string>={youtube:'YouTube',instagram:'Instagram',twitch:'Twitch'};
const time=(t:number)=>new Date(t*1000).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
const bytes=(n:number)=>n>=1e9?(n/1e9).toFixed(2)+' GB':n>=1e6?(n/1e6).toFixed(1)+' MB':n>=1e3?(n/1e3).toFixed(1)+' KB':n+' B';
const batch=(r:Row)=>String(r.group_id)+'/'+r.batch;

function useProgress(base:string){
  const [rows,setRows]=useState<Row[]>();
  const [offline,setOffline]=useState(false);
  useEffect(()=>{
    let stopped=false,timer:number,controller:AbortController;
    async function update(){
      let delay=3000;
      controller=new AbortController();
      const timeout=window.setTimeout(()=>controller.abort(),6000);
      try{
        const response=await fetch(base+'/social/progress',{cache:'no-store',signal:controller.signal});
        if(!response.ok)throw Error();
        const result:Row[]=await response.json();
        if(stopped)return;
        if(result.some(r=>sending(r.state)||waiting(r.state)&&r.due<=Date.now()/1000+3))delay=1000;
        setRows(result);
        setOffline(false);
      }catch{if(!stopped)setOffline(true);}
      finally{
        window.clearTimeout(timeout);
        if(!stopped)timer=window.setTimeout(update,delay);
      }
    }
    void update();
    return ()=>{stopped=true;controller.abort();window.clearTimeout(timer);};
  },[base]);
  return {rows,offline};
}

function Queue({rows,names}:{rows:Row[];names:Record<string,string>}){
  const [group,filter]=useState('');
  const observed=useRef(new Set<string>());
  useEffect(()=>{
    for(const row of rows)if(inQueue(row.state))observed.current.add(batch(row));
  },[rows]);
  const groups=new Map(rows.map(r=>[r.group_id||'none',r.group_name||'Ungrouped']));
  const selected=groups.has(group)?group:'';
  const scope=rows.filter(r=>!selected||(r.group_id||'none')===selected);
  const pending=scope.filter(r=>inQueue(r.state));
  const batches=new Set(scope.filter(r=>inQueue(r.state)||observed.current.has(batch(r))).map(batch));
  // Keep completed destinations in the denominator while the rest of their
  // batch uploads. Separate historical deliveries from the current totals.
  if(!batches.size&&scope.length)batches.add(batch(scope.reduce((a,b)=>a.batch>b.batch?a:b)));
  const current=scope.filter(r=>batches.has(batch(r)));
  const finished=current.filter(r=>ready(r.state));
  const percent=current.length?Math.floor(100*finished.length/current.length):0;
  const active=pending.filter(r=>sending(r.state));
  const transfers=active.flatMap(r=>r.transfer?[r.transfer]:[]);
  const rates=transfers.flatMap(t=>t.bytes_per_second==null?[]:[t.bytes_per_second]);
  const speed=rates.reduce((a,b)=>a+b,0);
  const previous=scope.filter(r=>ready(r.state)&&!batches.has(batch(r))).sort((a,b)=>b.batch-a.batch);

  function status(row:Row){
    if(sending(row.state)){
      const t=row.transfer;
      if(!t||!t.total)return 'Preparing';
      if(t.sent>=t.total)return '100% sent · Waiting for receipt';
      return Math.floor(t.sent/t.total*100)+'% sent';
    }
    if(waiting(row.state)){
      if(row.due>Date.now()/1000)return (row.attempts?'Retry ':'Scheduled ')+time(row.due);
      return 'Queued';
    }
    return names[row.state]||row.state;
  }
  function list(title:string,items:Row[],ordered=false){
    if(!items.length)return null;
    return <section className="transfer-list" aria-label={title}>
      <h4>{title} <span>{items.length}</span></h4>
      <ol>{items.map((r,index)=><li key={r.clip+'/'+r.account}>
        {ordered&&<span className="transfer-index">{index+1}</span>}
        <div className="transfer-copy">
          <strong>{r.title}</strong>
          <small>{r.group_name||'Ungrouped'} · {providers[r.provider]||r.provider} · {r.name}</small>
          {!!r.transfer?.total&&<>
            <progress aria-label={'Bytes sent for '+r.title} max={r.transfer.total} value={r.transfer.sent}/>
            <small>{bytes(r.transfer.sent)} of {bytes(r.transfer.total)}</small>
          </>}
        </div>
        <span className="transfer-status">{status(r)}</span>
      </li>)}</ol>
    </section>;
  }

  if(!rows.length)return <p className="transfer-empty">No uploads yet. Choose clips and destinations in Upload to start a queue.</p>;
  const attention=scope.filter(r=>!inQueue(r.state)&&!ready(r.state));
  return <>
    <div className="transfer-filter">
      <strong>{pending.length?'Current uploads':batches.size>1?'Recent uploads':'Latest batch'}</strong>
      {groups.size>1&&<select aria-label="Filter upload progress by group" value={selected} onChange={e=>filter(e.target.value)}>
        <option value="">All groups</option>
        {[...groups].map(([id,name])=><option key={id} value={id}>{name}</option>)}
      </select>}
    </div>
    <div className="transfer-summary">
      <div>
        <small>Destinations ready</small>
        <strong>{finished.length} of {current.length} <span>· {percent}%</span></strong>
        <progress aria-label="Destinations ready" max={current.length} value={finished.length}/>
      </div>
      <div>
        <small>Upload speed</small>
        <strong>{rates.length?bytes(speed)+'/s':transfers.length?'Measuring…':'—'}</strong>
        <small>{rates.length?(speed*8/1e6).toFixed(2)+' Mbps':transfers.length?'ClipForge traffic':'No file sending'}</small>
      </div>
    </div>
    {list('Sending',active)}
    {list('Processing',pending.filter(r=>!sending(r.state)&&!waiting(r.state)))}
    {list('Up next',pending.filter(r=>waiting(r.state)),true)}
    {list('Ready',finished)}
    {list('Needs attention',attention)}
    {!!attention.length&&<small>Open Social to review these destinations.</small>}
    {!!previous.length&&<details className="transfer-history"><summary>Earlier transfers ({previous.length})</summary>
      {list('Completed',previous)}</details>}
  </>;
}

export default function UploadProgress({base,onClose,names}:{base:string;onClose:()=>void;names:Record<string,string>}){
  const ref=useRef<HTMLDialogElement>(null);
  const {rows,offline}=useProgress(base);
  useEffect(()=>{
    const dialog=ref.current!;
    dialog.showModal();
    return ()=>dialog.close();
  },[]);
  return <dialog ref={ref} aria-labelledby="progress-title" className="transfer-dialog"
      onCancel={event=>{event.preventDefault();onClose();}}>
    <header><h3 id="progress-title">Upload progress</h3>
      <button type="button" autoFocus className="text-button" onClick={onClose}>Close</button>
    </header>
    <div className="transfer-body">
      {offline?<p role="alert">Upload progress unavailable. Reconnecting…</p>:
       rows?<Queue rows={rows} names={names}/>:<p role="status">Checking uploads…</p>}
    </div>
  </dialog>;
}
