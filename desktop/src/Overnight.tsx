import {open} from '@tauri-apps/plugin-dialog';
import {useEffect,useRef,useState,type PointerEvent,type ReactNode} from 'react';
import {Icon} from './StudioIcons';
import {modelName} from './LocalModels';

type Entry={
  id:string; link?:string; group_id?:string|null; name:string; state:string; mode:string; detail:string;
  clips:number; reviews:number; attempts:number; phase?:string; kind:'auto'|'local'|'video'|'live';
  position:number; retry_until?:number; retries_left?:number; next_try?:number; model?:string;
};
type Summary={
  active:boolean; until_empty?:boolean; needs_access:number; deadline:number; message:string; pending:number;
  clips:number; reviews:number; failed:number; items:Entry[]; added_id?:string;
};
const movable=(item:Entry)=>['queued','waiting'].includes(item.state);
const attention=(item:Entry)=>['needs_access','failed'].includes(item.state);
export const queuedSource=(item:Entry)=>movable(item)||attention(item)||['checking','running','stopped'].includes(item.state);
const clock=(t:number)=>new Date(t*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'});
const sourceType={live:'Live',auto:'Link',local:'Local video',video:'Recording'};

export function useOvernight(port:number){
  const [data,setData]=useState<Summary>();
  const [working,setWorking]=useState(false);
  const [error,setError]=useState('');
  const [disconnected,setDisconnected]=useState(false);
  const version=useRef(0);
  const base='http://127.0.0.1:'+port+'/overnight';
  useEffect(()=>{
    if(!port||working)return;
    let disposed=false,timer:number;
    async function refresh(){
      const current=version.current;
      try{
        const response=await fetch(base,{signal:AbortSignal.timeout(6000)});
        if(!response.ok)throw Error();
        const next=await response.json();
        if(!disposed&&current===version.current){setData(next);setDisconnected(false);}
      }catch{if(!disposed&&current===version.current)setDisconnected(true);}
      finally{if(!disposed)timer=window.setTimeout(refresh,3500);}
    }
    void refresh();
    return ()=>{disposed=true;clearTimeout(timer);};
  },[port,base,working]);
  async function send(path:string,body?:unknown,method='POST'):Promise<Summary|undefined>{
    version.current++;
    setWorking(true);setError('');
    try{
      const r=await fetch(base+'/'+path,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      const result:Summary&{detail?:string|{msg:string}[]}=await r.json();
      if(!r.ok)throw Error(typeof result.detail==='string'?result.detail:result.detail?.[0]?.msg||'Check the queue settings.');
      setData(result);setDisconnected(false);
      return result;
    }catch(e){setError(e instanceof Error?e.message:'Queue unavailable. Try again.');}
    finally{setWorking(false);}
  }
  function forget(id:string){
    version.current++;
    setData(current=>current&&{...current,items:current.items.filter(item=>item.id!==id)});
  }
  return {data,working,error,disconnected,send,forget};
}

function RetryTime({item,active}:{item:Entry;active:boolean}){
  const [now,tick]=useState(()=>Date.now()/1000);
  useEffect(()=>{
    if(!active)return;
    const timer=setInterval(()=>tick(Date.now()/1000),1000);
    return ()=>clearInterval(timer);
  },[active]);
  const seconds=Math.max(0,Math.ceil((item.next_try||0)-now));
  const delay=seconds<60?seconds+'s':Math.floor(seconds/60)+'m '+(seconds%60)+'s';
  const left=item.retries_left;
  return <span className="queue-wait">
    {!active?'Retry paused':seconds?'Retry in '+delay:'Ready to retry'}
    {!active?'':item.retry_until?' · Until '+clock(item.retry_until):
      left!=null?' · '+left+(left===1?' retry':' retries')+' left':''}
  </span>;
}

// WebKit's native file drop handler can consume HTML drag events in Tauri.
// Pointer capture also keeps a drag working over the controls in other rows.
type Drag={key:string;target:string;after:boolean};
function Lane({title,items,disabled,active,send,session}:{
  title:string;items:Entry[];disabled:boolean;active:boolean;send:ReturnType<typeof useOvernight>['send'];
  session:(key:string)=>ReactNode;
}){
  const lane=useRef<HTMLDivElement>(null);
  const [drag,setDrag]=useState<Drag>();
  const [announcement,announce]=useState('');
  const order=items.map(i=>i.id).join(',');
  useEffect(()=>{setDrag(undefined);},[order,disabled]);
  useEffect(()=>{
    if(!drag)return;
    function cancel(e:KeyboardEvent){if(e.key==='Escape')setDrag(undefined);}
    window.addEventListener('keydown',cancel);
    return ()=>window.removeEventListener('keydown',cancel);
  },[!!drag]);
  if(!items.length)return null;
  const canDrag=items.length>1&&!disabled;
  async function move(key:string,to:number){
    const from=items.findIndex(i=>i.id===key);
    if(!canDrag||from<0||to===from||to<0||to>=items.length)return;
    const before=items.filter(i=>i.id!==key)[to]?.id??null;
    if(await send(key+'/move',{before}))announce(items[from].name+' moved to position '+(to+1));
  }
  function target(e:PointerEvent,key:string){
    if(!lane.current||!canDrag)return;
    const rows=Array.from(lane.current.children);
    const i=rows.findIndex(row=>row.getBoundingClientRect().bottom>e.clientY);
    const to=i<0?rows.length-1:i;
    return {key,target:items[to].id,after:to>items.findIndex(i=>i.id===key)};
  }
  return <section aria-label={title} className="queue-lane">
    <h4>{title}<span>{items.length}</span></h4>
    <div ref={lane}>
      {items.map((item,n)=>{
        const focused=drag?.key===item.id;
        const marker=!focused&&drag?.target===item.id?(drag.after?'after':'before'):undefined;
        const details=session(item.id);
        return <div className="queue-row" key={item.id} data-dragging={focused||undefined} data-drop={marker}>
          {items.length>1&&<span className="queue-grip" aria-hidden="true" title="Drag to change order"
            onPointerDown={e=>{
              if(!canDrag||e.button!==0||!e.isPrimary)return;
              e.preventDefault();
              e.currentTarget.setPointerCapture(e.pointerId);
              setDrag({key:item.id,target:item.id,after:false});
            }}
            onPointerMove={e=>{
              if(!focused||!e.currentTarget.hasPointerCapture(e.pointerId))return;
              if(e.clientY<44||e.clientY>innerHeight-44)window.scrollBy(0,e.clientY<44?-16:16);
              setDrag(target(e,item.id));
            }}
            onPointerUp={e=>{
              if(!focused)return;
              const hit=target(e,item.id);
              setDrag(undefined);
              if(hit)void move(item.id,items.findIndex(i=>i.id===hit.target));
            }}
            onPointerCancel={()=>setDrag(undefined)} onLostPointerCapture={()=>setDrag(undefined)}>
            <Icon name="grip" size={18}/>
          </span>}
          <span className="queue-index">{n+1}</span>
          <div className="queue-copy">
            <strong>{item.name}</strong>
            <p>{sourceType[item.kind]} · {item.model?modelName(item.model):item.mode!=='By source'?item.mode:item.kind==='auto'?'Auto detect':item.kind==='live'?'Balanced':'Maximum Quality'}
              {item.state==='waiting'?<> · <RetryTime item={item} active={active}/></>:item.phase?' · '+item.phase:''}
              {!!item.clips&&' · '+item.clips+' ready'}</p>
            {item.detail&&item.detail!==item.phase&&<p>{item.detail}</p>}
            {details&&<details className="disclosure queue-saved"><summary>Saved progress</summary>{details}</details>}
          </div>
          <div className="queue-actions">
            {items.length>1&&<>
              <button type="button" className="queue-step" aria-label={'Move '+item.name+' up'} title="Move up" disabled={!canDrag||!n} onClick={()=>void move(item.id,n-1)}><Icon name="up" size={18}/></button>
              <button type="button" className="queue-step" aria-label={'Move '+item.name+' down'} title="Move down" disabled={!canDrag||n===items.length-1} onClick={()=>void move(item.id,n+1)}><Icon name="down" size={18}/></button>
            </>}
            <button className="text-button" aria-label={'Remove '+item.name+' from queue'} disabled={disabled} onClick={()=>void send(item.id,undefined,'DELETE')}>Remove</button>
          </div>
        </div>;
      })}
    </div>
    <span role="status" className="visually-hidden">{announcement}</span>
  </section>;
}

export default function Overnight({queue,activity,busy,onOpen,session,onDelete}:{
  onDelete:(id:string)=>void;
  queue:ReturnType<typeof useOvernight>;activity:boolean;busy:boolean;onOpen:()=>void;session:(key:string)=>ReactNode;
}){
  const {data,working,error,send,disconnected}=queue;
  const [hours,setHours]=useState(12);
  const [checking,setChecking]=useState('');
  const [fileError,setFileError]=useState('');
  const items=data?.items.filter(queuedSource)||[];
  if(!error&&!fileError&&!items.length&&!(activity&&disconnected))return null;
  const links=items.filter(i=>i.link&&i.state==='queued');
  const disabled=working||busy||!!checking||disconnected;
  const running=!!data?.active;
  const inProgress=items.filter(i=>['running','checking'].includes(i.state));
  const waiting=items.filter(movable);
  const skipped=items.filter(i=>attention(i)||i.state==='stopped');
  async function check(items:Entry[]){
    setFileError('');
    try{
      for(const [i,item] of items.entries()){
        setChecking('Checking link '+(i+1)+' of '+items.length+'…');
        if(!await send(item.id+'/check'))break;
      }
    }finally{setChecking('');}
  }
  async function useRecording(item:Entry){
    setFileError('');
    try{
      const path=await open({multiple:false,title:'Queue a permitted recording · Uploads off',
        filters:[{name:'Video',extensions:['mp4','mov','mkv','webm','m4v','avi','ts']}]});
      if(typeof path==='string')await send(item.id+'/recording',{path});
    }catch(e){setFileError(String(e));}
  }
  return <section className="night-panel panel" aria-label="Source queue">
    <div className="night-header">
      <div><h3>Source queue</h3>
        {data&&<p role="status">{inProgress.length} active · {waiting.length} waiting
          {!!skipped.length&&<span className="night-access"> · {skipped.length} skipped</span>}
          {running?(data.until_empty?' · Until empty':' · Until '+clock(data.deadline)):data.pending?' · Paused':''}</p>}
      </div>
      {!activity?<button className="text-button" onClick={onOpen}>Open queue <Icon name="arrow" size={16}/></button>:
        !!data?.pending&&<div className="night-controls">
          {!running&&<>
            {!!links.length&&<button className="text-button" disabled={disabled} onClick={()=>void check(links)}>Check links</button>}
            <label>Run for <select aria-label="Processing time" value={hours} onChange={e=>setHours(Number(e.target.value))}>
              {[.25,1,2,4,6,8,10,12,16,24].map(n=><option key={n} value={n}>{n===.25?'15 minutes':n+' hour'+(n===1?'':'s')}</option>)}</select></label>
          </>}
          <button className={running?'secondary-button':'primary-button'} disabled={disabled}
            onClick={()=>void send(running?'pause':'start',running?undefined:{hours})}>{running?'Pause queue':'Start queue'}</button>
        </div>}
    </div>
    {(fileError||error)&&<p role="alert">{fileError||error}</p>}
    {disconnected&&<p role="status">Reconnecting to the local queue…</p>}
    {activity&&data&&<>
      {data.message&&data.message!=='Ready to start'&&data.message!=='Queue finished'&&!inProgress.some(i=>i.phase===data.message)&&<p>{data.message}</p>}
      {checking&&<p role="status">{checking}</p>}
      {!!data.pending&&<p className="queue-hint">Live streams go first. Recordings run one at a time through export.
        {waiting.length>1&&' Drag the handles or use the arrows to change order within each list.'}</p>}
      {inProgress.map(item=><div key={item.id}>{session(item.id)||
        <div className="queue-row"><Icon name={item.kind==='live'?'live':'activity'}/>
          <div className="queue-copy"><strong>{item.name}</strong><p>{item.phase||'Preparing source'}{item.model&&' · '+modelName(item.model)}</p></div>
        </div>}</div>)}
      <Lane title="Live priority" items={waiting.filter(i=>i.kind==='live')} {...{disabled,active:running,send,session}}/>
      <Lane title="Up next" items={waiting.filter(i=>i.kind!=='live')} {...{disabled,active:running,send,session}}/>
      {!!skipped.length&&<section className="queue-lane"><h4>Skipped <span>{skipped.length}</span></h4>
        {skipped.map(item=>{
          const blocked=item.state==='needs_access';
          const details=session(item.id);
          return <div className="queue-row" key={item.id}>
            <div className="queue-copy">
              <strong>{item.name}</strong>
              <p><span className="night-access">{blocked?'Needs access':item.state==='stopped'?'Stopped':'Failed'}</span>
                {!!item.attempts&&' · '+item.attempts+' automatic '+(item.attempts===1?'retry':'retries')}
                {!!item.clips&&' · '+item.clips+' ready'}</p>
              {item.detail&&<p>{item.detail}</p>}
              {blocked&&<p>{!item.clips&&!item.reviews?'Use a permitted file to keep the group with uploads off. ':''}{running?'Available sources join the running queue.':''}</p>}
              {details&&<details className="disclosure queue-saved"><summary>Source &amp; saved clips</summary>{details}</details>}
            </div>
            <div className="queue-actions">
              {blocked?<>
                <button className="secondary-button" disabled={disabled} onClick={()=>void check([item])}>Check again</button>
                {!item.clips&&!item.reviews&&<button className="secondary-button" disabled={disabled} onClick={()=>void useRecording(item)}>Use file</button>}
              </>:<button className="secondary-button" disabled={disabled} onClick={()=>void send(item.id+'/retry')}>{item.state==='stopped'?'Resume':'Retry'}</button>}
              <button className="text-button" disabled={disabled} onClick={()=>void send(item.id,undefined,'DELETE')}>Remove</button>
              {details&&<button className="text-button cleanup-action" disabled={disabled} onClick={()=>onDelete(item.id)}>Delete session</button>}
            </div>
          </div>;
        })}
      </section>}
      {!!data.pending&&<p className="queue-foot">Keep ClipForge open and the Mac plugged in with the lid open. Pause saves recording progress. Stop a live capture separately.</p>}
    </>}
  </section>;
}
