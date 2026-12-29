import {useEffect,useRef,useState} from 'react';
import ClipPlayer,{getPoster} from './ClipPlayer';
import {api} from './Preferences';
import {Icon} from './StudioIcons';
import UploadProgress, {inQueue} from './UploadProgress';
import './Upload.css';

type Account={ig_method?:string;ig_status?:string;id:string;name:string;channel:string|null;username:string|null;provider:string};
type Clip={
  id:string;revision:string;path:string;duration:number;title:string;creator:string;category:string;
  posts:Record<string,{title?:string;description?:string;caption?:string}>;
  movable:boolean;problem:string;tests:Record<string,string>;
};
type Group={id:string;name:string;clips:Clip[];accounts:Account[];manual:Account[];problem:string};
type Board={groups:Group[];unassigned:Clip[];unavailable:number};
type Delivery={id:string;account:string;state:string;name:string;detail:string;scheduled:number|null;attempts:number;due:number;group_id:string};
type Props={port:number;onSocial:()=>void;onCreate:()=>void;onLibrary:()=>void};
const names:Record<string,string>={youtube:'YouTube',instagram:'Instagram',twitch:'Twitch'};
const stateNames:Record<string,string>={
  sending:'Uploading',checking:'Processing',verified:'Private on YouTube',confirmed:'Confirmed',paused:'Paused',
  failed:'Needs attention',uncertain:'Check Studio',blocked:'Blocked',manual:'Manual upload',ig_processing:'Processing',
  ig_sending:'Uploading',ig_polling:'Checking',ig_ready:'Ready for review',ig_publishing:'Publishing',ig_expired:'Expired',
  ig_url:'Hosted file needed'
};
const queued=(s:string)=>s==='queued'||s==='ig_queued';
const dateLabel=(seconds:number)=>new Date(seconds*1000).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
const duration=(seconds:number)=>Math.floor(Math.round(seconds)/60)+':'+String(Math.round(seconds)%60).padStart(2,'0');
function label(row:Delivery){
  if(!queued(row.state))return stateNames[row.state]||row.state;
  return row.due>Date.now()/1000?(row.attempts?'Retry ':'Scheduled ')+dateLabel(row.due):'Queued';
}
function Thumbnail({clip}:{clip:Clip}){
  const ref=useRef<HTMLSpanElement>(null);
  const [url,setUrl]=useState('');
  useEffect(()=>{
    let live=true;
    const observer=new IntersectionObserver(entries=>{
      if(entries.some(e=>e.isIntersecting)){
        observer.disconnect();
        void getPoster(clip.path).then(s=>{if(live)setUrl(s);}).catch(()=>{});
      }
    });
    observer.observe(ref.current!);
    return()=>{live=false;observer.disconnect();};
  },[clip.path]);
  return <span ref={ref} className="up-thumb">{url?<img src={url} alt=""/>:<Icon name="clips"/>}</span>;
}

function PostPreview({clip,base,providers}:{clip:Clip;base:string;providers:string[]}){
  const [view,setView]=useState('');
  const options=providers.length?providers:['youtube'];
  const platform=options.includes(view)?view:options[0];
  const post=clip.posts[platform]||{};
  const text=post.description||post.caption||'';
  const hashtags=Array.from(new Set(((post.title||'')+' '+text).match(/#[\p{L}\p{M}\p{N}_]+/gu)||[]));
  // Split out a trailing hashtag paragraph for display only. Keep embedded text and music credits intact.
  const body=text.replace(/\n\n(?:#[\p{L}\p{M}\p{N}_]+\s*)+$/u,'');
  return <div className="up-preview">
    <ClipPlayer key={clip.path} path={clip.path} duration={clip.duration} title={clip.title}
      src={base+'/editor/'+clip.id+'/final?v='+encodeURIComponent(clip.path.split('/').pop()||'')}/>
    <div className="up-meta">
      {options.length>1&&<div className="up-switch">{options.map(p=><button key={p} aria-pressed={platform===p} onClick={()=>setView(p)}>{names[p]}</button>)}</div>}
      <small>{names[platform]} · {post.title?'Title':'Clip'}</small>
      <h3>{post.title||clip.title}</h3>
      <small>{post.caption?'Caption':'Description'}</small>
      <p>{body||'No description'}</p>
      <small>Hashtags</small>
      <p className="up-hashtags">{hashtags.join(' ')||'None'}</p>
    </div>
  </div>;
}

function GroupPanel({base,group,groups,deliveries,busy,run,onSocial,onCreate}:{
  base:string;group:Group;groups:Group[];deliveries:Delivery[];busy:boolean;onSocial:()=>void;onCreate:()=>void;
  run:(fn:()=>Promise<string>)=>Promise<void>
}){
  const [active,focus]=useState(''),[picks,select]=useState<string[]>([]);
  const [accounts,target]=useState(()=>group.accounts.length===1?[group.accounts[0].id]:[]);
  const [later,schedule]=useState(false),[date,setDate]=useState(''),[gap,space]=useState(0);
  const [warning,warn]=useState('');
  const prior=useRef(group);
  useEffect(()=>{
    const old=prior.current;
    prior.current=group;
    if(old===group)return;
    if(picks.some(id=>old.clips.find(c=>c.id===id)?.revision!==group.clips.find(c=>c.id===id)?.revision)||
       accounts.some(id=>!group.accounts.some(a=>a.id===id))){
      select([]);target(group.accounts.length===1?[group.accounts[0].id]:[]);
      warn('The library or connection changed. Review the clips and select again.');
    }
  },[group,picks,accounts]);
  const dest=group.accounts.filter(a=>accounts.includes(a.id));
  const current=group.clips.find(c=>c.id===active)??group.clips[0];
  const history=(c:Clip)=>deliveries.filter(d=>d.id===c.id&&d.group_id===group.id);
  const used=(c:Clip)=>dest.some(a=>c.tests[a.id]||history(c).some(d=>d.account===a.id));
  const available=group.clips.filter(c=>!c.problem&&!used(c));
  const selected=picks.flatMap(k=>available.filter(c=>c.id===k));
  const all=available.length>0&&available.every(c=>picks.includes(c.id));
  const start=later?new Date(date).getTime()/1000:Date.now()/1000;
  const invalid=later&&(!date||!Number.isFinite(start)||start<=Date.now()/1000);
  const canSubmit=!busy&&dest.length>0&&selected.length>0&&selected.length===picks.length&&!invalid&&!group.problem;
  function toggle(c:Clip){
    warn('');
    focus(c.id);
    select(old=>old.includes(c.id)?old.filter(id=>id!==c.id):[...old,c.id]);
  }
  async function send(){
    if(!canSubmit)return;
    await run(async()=>{
      const result=await api<{queued:number}>(base+'/social/library/enqueue',{
        group:group.id,accounts:dest.map(a=>a.id),clips:selected.map(({id,revision})=>({id,revision})),
        start_at:later?start:null,spacing_minutes:selected.length>1?gap:0
      });
      select([]);schedule(false);setDate('');space(0);
      return result.queued+' '+(result.queued===1?'transfer':'transfers')+(later?' scheduled for '+dateLabel(start):' queued')+'. Nothing has been published.';
    });
  }
  if(!current)return <div className="calm-empty"><Icon name="clips" size={26}/><strong>No finished clips in {group.name} yet.</strong>
    <p>Select this group when creating clips or assign an ungrouped clip above.</p><button className="secondary-button" onClick={onCreate}>Create clips</button></div>;
  return <div className="up-columns">
    <section className="panel up-list" aria-label={group.name+' clips'}>
      <div className="up-listhead"><strong>{picks.length?selected.length+' selected':'Clips'}</strong>
        <button className="text-button" disabled={busy||(!available.length&&!picks.length)} onClick={()=>{warn('');select(all||selected.length!==picks.length?[]:available.slice(0,100).map(c=>c.id));}}>{all||selected.length!==picks.length?'Clear selection':available.length>100?'Select first 100':'Select all available'}</button></div>
      <div className="up-rows">
        {group.clips.map(c=>{
          const order=picks.indexOf(c.id);
          const results=history(c);
          const test=Object.values(c.tests)[0];
          const time=order>=0&&!invalid&&(later||order*gap>0)?dateLabel(start+order*gap*60):'';
          return <div key={c.id} className="up-entry" data-focus={current.id===c.id}>
            <input type="checkbox" aria-label={'Select '+c.title} checked={order>=0}
              disabled={busy||order<0&&(!!c.problem||used(c)||!!group.problem||picks.length>=100)} onChange={()=>toggle(c)}/>
            <button className="up-clip" aria-pressed={current.id===c.id} onClick={()=>focus(c.id)}>
              <Thumbnail key={c.path} clip={c}/>
              <span><strong>{c.title}</strong>
                <small>{duration(c.duration)}{c.creator&&' · '+c.creator}</small>
                {order>=0&&<small className="up-order">{'#'+(order+1)}{time&&' · '+time}</small>}
                {test&&<small>{test==='verified'?'Previous private upload':'Check previous test in Studio'}</small>}
                {results.map(r=><small key={r.account} className="up-order">{results.length>1?r.name+' · ':''}{label(r)}</small>)}
              </span>
            </button>
          </div>;
        })}
      </div>
    </section>
    <section className="panel up-detail" aria-label="Review upload">
      <PostPreview key={current.id} clip={current} base={base} providers={[...new Set(dest.map(a=>a.provider))]}/>
      {current.movable&&groups.length>1&&!history(current).length&&<details className="up-route">
        <summary>Change upload group</summary>
        <p>This only changes where the clip appears in Upload.</p>
        {groups.filter(g=>g.id!==group.id).map(g=><button key={g.id} disabled={busy} className="text-button" onClick={()=>void run(async()=>{
          await api(base+'/social/library/assign',{id:current.id,revision:current.revision,group:g.id});
          select(old=>old.filter(k=>k!==current.id));focus('');
          return 'Moved to '+g.name+' in Upload. No files were moved.';
        })}>{g.name}</button>)}
      </details>}
      {current.problem&&<p role="alert">{current.problem}</p>}
      {history(current).map(r=><div className="up-receipt" key={r.account}>
        <strong>{r.name} · {label(r)}</strong>
        {r.detail&&<p>{r.detail}</p>}
        {r.scheduled!=null&&queued(r.state)&&!r.attempts&&<button className="text-button" disabled={busy} onClick={()=>void run(async()=>{
          await api(base+'/social/library/'+r.id+'/'+r.account+'/cancel',{});
          return 'Cancelled the transfer to '+r.name+'. The clip is still in My clips.';
        })}>Cancel upload</button>}
      </div>)}
      <div className="up-options">
        {warning&&<p role="alert">{warning}</p>}
        <div className="up-line"><strong>Upload to</strong><button className="text-button" onClick={onSocial} disabled={busy}>Manage in Social <Icon name="arrow" size={14}/></button></div>
        {group.problem&&<p role="alert">{group.problem}</p>}
        {!group.accounts.length&&<p>Connect a YouTube channel or link Instagram with Meta in Social to send clips.</p>}
        {group.accounts.map(a=><label key={a.id} className="up-account">
          <input type="checkbox" disabled={busy} checked={accounts.includes(a.id)} onChange={e=>{
            target(e.target.checked?[...accounts,a.id]:accounts.filter(id=>id!==a.id));select([]);
          }}/><span><strong>{a.username?'@'+a.username:a.name}</strong> · {a.channel?'YouTube · Private':a.ig_method==='instagram'?'Instagram · Hosted MP4 required':'Instagram · 24-hour review'}<small>{a.channel}</small></span>
        </label>)}
        {!!group.manual.length&&<small>Unavailable for direct upload · {group.manual.map(a=>names[a.provider]+' @'+(a.username||a.name)).join(', ')}</small>}
        {!!group.accounts.length&&<>
          <div className="up-line"><strong>Upload time</strong>
            <div className="up-switch" role="group" aria-label="Upload time">
              <button disabled={busy} aria-pressed={!later} onClick={()=>schedule(false)}>Now</button>
              <button disabled={busy} aria-pressed={later} onClick={()=>schedule(true)}>Schedule</button>
            </div>
          </div>
          {later&&<label className="up-line">Local time · {Intl.DateTimeFormat().resolvedOptions().timeZone} <input type="datetime-local" value={date} disabled={busy} onChange={e=>setDate(e.target.value)}/></label>}
          {invalid&&date&&<p role="alert">Choose a time in the future.</p>}
          {selected.length>1&&<label className="up-line">Time between clips
            <select value={gap} disabled={busy} onChange={e=>space(Number(e.target.value))}>
              <option value={0}>One after another</option>
              {[5,15,30,60,120,180,360,720,1440].map(n=><option key={n} value={n}>{n<60?n+' minutes':n/60+' hours'}</option>)}
            </select>
          </label>}
          <p>{later||selected.length>1&&gap>0?'Keep ClipForge open and your Mac awake. Missed uploads resume when the app opens. ':''}You review and publish. Local files stay on your Mac.</p>
          <button className="primary-button up-send" disabled={!canSubmit} onClick={()=>void send()}>
            <Icon name="upload"/>{busy?'Please wait…':!dest.length?'Choose a destination':!selected.length?'Select clips to upload':(later?'Schedule ':'Upload ')+selected.length+(selected.length===1?' clip':' clips')+(dest.length>1?' to '+dest.length+' accounts':'')}
          </button>
        </>}
      </div>
    </section>
  </div>;
}

export default function Upload({port,onSocial,onCreate,onLibrary}:Props){
  const base='http://127.0.0.1:'+port;
  const [showProgress,setShowProgress]=useState(false);
  const [data,setData]=useState<Board>(),[deliveries,setDeliveries]=useState<Delivery[]>([]);
  const [selected,setGroup]=useState(''),[busy,setBusy]=useState(false);
  const [notice,setNotice]=useState(''),[error,setError]=useState(''),[offline,setOffline]=useState(false);
  const generation=useRef(0);
  const group=data?.groups.find(g=>g.id===selected)??data?.groups[0];
  async function load(){
    const stamp=++generation.current;
    const [board,history]=await Promise.all([api<Board>(base+'/social/library'),api<Delivery[]>(base+'/social')]);
    if(stamp!==generation.current)return;
    setData(board);setDeliveries(history);setOffline(false);
  }
  useEffect(()=>{
    let live=true;
    void load().catch(e=>{if(live)setError(String(e));});
    const timer=setInterval(()=>{
      const stamp=generation.current;
      void api<Delivery[]>(base+'/social').then(rows=>{if(live&&stamp===generation.current){setDeliveries(rows);setOffline(false);}})
        .catch(()=>{if(live)setOffline(true);});
    },5000);
    return()=>{live=false;generation.current++;clearInterval(timer);};
  },[base]);
  async function run(fn:()=>Promise<string>){
    setBusy(true);setError('');setNotice('');
    try{
      setNotice(await fn());
      await load();
    }catch(e){setError(String(e));}finally{setBusy(false);}
  }
  const queuedCount=deliveries.filter(d=>inQueue(d.state)).length;
  const refresh=<button className="text-button" disabled={busy} onClick={()=>void run(async()=>'')}>Refresh</button>;
  if(!data)return <div role="status">{error||'Loading finished clips…'} {error&&refresh}</div>;
  if(!group)return <div className="calm-empty"><Icon name="social" size={28}/><strong>Create a content group first.</strong>
    <button className="primary-button" onClick={onSocial}>Open Social</button></div>;
  return <div className="upload-workspace">
    <div className="up-toolbar">
      <div role="tablist" className="source-tabs" aria-label="Content groups">
        {data.groups.map((g,i)=><button role="tab" key={g.id} id={'upload-'+g.id} aria-controls="upload-panel" disabled={busy}
          aria-selected={g.id===group.id} tabIndex={g.id===group.id?0:-1} className={g.id===group.id?'selected':''}
          onKeyDown={e=>{
            const n=data.groups.length;
            const j=({ArrowLeft:(i+n-1)%n,ArrowRight:(i+1)%n,Home:0,End:n-1} as Record<string,number>)[e.key];
            if(j!==undefined){e.preventDefault();const el=document.getElementById('upload-'+data.groups[j].id);el?.click();el?.focus();}
          }} onClick={()=>{setGroup(g.id);setNotice('');setError('');}}>{g.name} <span>{g.clips.length}</span></button>)}
      </div>
      <button type="button" className="text-button up-progress-button" aria-haspopup="dialog"
        onClick={()=>setShowProgress(true)}>
        <Icon name="activity" size={17}/> Progress
        {queuedCount>0&&<span>{queuedCount}</span>}
      </button>
      {refresh}
    </div>
    {showProgress&&<UploadProgress base={base} names={stateNames} onClose={()=>setShowProgress(false)}/>}
    {notice&&<p role="status">{notice}</p>}
    {error&&<p role="alert">{error}</p>}
    {offline&&<p role="alert">Cannot reach ClipForge. Reconnecting to the upload queue…</p>}
    <div role="tabpanel" id="upload-panel" aria-labelledby={'upload-'+group.id}>
      {!!data.unassigned.length&&<details className="up-unassigned" key={'unassigned-'+group.id}>
        <summary>Unassigned clips ({data.unassigned.length})</summary>
        {data.unassigned.map(c=><div className="up-line" key={c.id}>
          <span>{c.title} · {duration(c.duration)}</span>
          <button className="text-button" disabled={busy} onClick={()=>void run(async()=>{
            await api(base+'/social/library/assign',{id:c.id,revision:c.revision,group:group.id});
            return 'Assigned to '+group.name+'. Select the clip to upload it.';
          })}>Add to {group.name}</button>
        </div>)}
      </details>}
      <GroupPanel key={group.id} base={base} group={group} groups={data.groups} deliveries={deliveries}
        run={run} busy={busy||offline} onSocial={onSocial} onCreate={onCreate}/>
      {!!data.unavailable&&<p className="up-unavailable">{data.unavailable} exports unavailable. <button className="text-button" onClick={onLibrary}>Check My clips <Icon name="arrow" size={14}/></button></p>}
    </div>
  </div>;
}
