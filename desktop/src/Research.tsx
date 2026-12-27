import {useEffect,useState} from 'react';
import {api} from './Preferences';
import './Research.css';

type Feed={provider:string;terms:string[];error:string;refreshed:number};
type Trends={region:string;feeds:Feed[]};
type Group={id:string;name:string;archived:number};
type Video={id:string;title:string;published:string;views?:string;live:boolean;duration:string};
type Watch={id:string;channel:string;name:string;monitor:number;items:Video[];checked:number;problem:string};
type List={configured:boolean;channels:Watch[]};
const date=(seconds:number)=>new Date(seconds*1000).toLocaleString(undefined,{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'});
const regions={IN:'India',US:'United States',GB:'United Kingdom',AU:'Australia',CA:'Canada',DE:'Germany',ES:'Spain',FR:'France',BR:'Brazil',JP:'Japan',ID:'Indonesia',MX:'Mexico',ZA:'South Africa'};

function Watchlist({base,id,root}:{base:string;id:string;root:string}){
  const [data,set]=useState<List>(),[error,fail]=useState(''),[busy,wait]=useState(false);
  const [input,enter]=useState(''),[monitor,mode]=useState(false),[permission,allow]=useState(false);
  const url=base+'/channels/'+id;
  useEffect(()=>{
    let live=true;
    function read(){void api<List>(url).then(d=>{if(live)set(d);}).catch(e=>{if(live)fail(String(e));});}
    read();
    const timer=setInterval(read,15000);
    return ()=>{live=false;clearInterval(timer);};
  },[url]);
  async function action(path:string,body:unknown={}){
    wait(true);fail('');
    try{
      await api(path,body);
      set(await api<List>(url));
      if(path===url){enter('');allow(false);mode(false);}
    }catch(e){fail(String(e));}
    finally{wait(false);}
  }
  return <>
    <p>Compare recent public YouTube uploads here. Titles, dates, durations and views come from YouTube. Missing counts stay blank.</p>
    {data?.configured?<form className="watch-form" onSubmit={e=>{e.preventDefault();void action(url,{channel:input.trim(),monitor,permitted:permission,root});}}>
      <div className="network-line">
        <input aria-label="YouTube channel" required placeholder="@handle or channel ID" maxLength={100} value={input} onChange={e=>enter(e.target.value)}/>
        <select aria-label="Watch mode" value={monitor?'monitor':'research'} onChange={e=>{mode(e.target.value==='monitor');allow(false);}}>
          <option value="research">Research only</option><option value="monitor">Auto-queue for clipping</option>
        </select>
        <button className="secondary-button" disabled={busy||!input.trim()||(monitor&&!permission)}>Add channel</button>
      </div>
      {monitor&&<label><input type="checkbox" checked={permission} onChange={e=>allow(e.target.checked)}/> I have permission to clip this channel. ClipForge will check uploads and replays every 15 minutes and live streams hourly. Clipping starts when idle. Uploads stay off.</label>}
    </form>:<p>Add a YouTube Data API v3 key to follow public channels. Your upload accounts stay separate.</p>}
    {error&&<p role="alert">{error}</p>}
    {data?.channels.map(w=><article key={w.id} className="research-channel">
      <div className="network-line"><div className="network-title">
        <strong>{w.name}</strong><small>{w.monitor?'Auto-queue':'Research only'} · {w.checked?'Checked '+date(w.checked):'Waiting for first check'}</small>
      </div><button className="text-button" disabled={busy} onClick={()=>void action(url+'/'+w.id+'/remove')}>Remove</button></div>
      {w.problem&&<p role="alert">{w.problem}</p>}
      {w.items.length>0&&<details><summary>{w.items.length} recent {w.items.length===1?'video':'videos'}</summary>
        {w.items.map(v=><div key={v.id} className="research-video">
          <span>{v.title}</span><small>{v.live?'Live':v.duration.replace(/^PT/,'').toLowerCase()} · {new Date(v.published).toLocaleDateString()} · {v.views==null?'—':Number(v.views).toLocaleString()} views</small>
        </div>)}
      </details>}
    </article>)}
    <details className="google-guide" open={data?!data.configured:false}>
      <summary>YouTube research key</summary>
      <p>Enable YouTube Data API v3 in Google Cloud and restrict your key to that API. ClipForge stores one research key for this Mac in Keychain. Checks use your API quota.</p>
      <div className="network-actions">
        <button className="secondary-button" disabled={busy} onClick={()=>void action(base+'/key')}>{data?.configured?'Replace key':'Add key'}</button>
        {data?.configured&&<button className="text-button" disabled={busy} onClick={()=>{if(window.confirm('Remove the research key and stop monitoring all groups?'))void action(base+'/key?remove=true');}}>Remove key</button>}
      </div>
    </details>
  </>;
}

export function Research({port,root,groups}:{port:number;root:string;groups:Group[]}){
  const [data,set]=useState<Trends>(),[error,fail]=useState(''),[busy,wait]=useState(false),[group,choose]=useState('');
  const base='http://127.0.0.1:'+port+'/research';
  const active=groups.filter(g=>!g.archived);
  const id=active.find(g=>g.id===group)?.id??active[0]?.id;
  useEffect(()=>{
    let live=true;
    function load(){void api<Trends>(base).then(v=>{if(live)set(v);}).catch(e=>{if(live)fail(String(e));});}
    load();const timer=setInterval(load,10000);
    return ()=>{live=false;clearInterval(timer);};
  },[base]);
  async function region(value:string){
    wait(true);fail('');
    try{set(await api<Trends>(base,{region:value}));}catch(e){fail(String(e));}finally{wait(false);}
  }
  return <div className="research">
    <section className="panel networks">
      <div className="network-line">
        <h3>Current topics</h3>
        <select aria-label="Trend region" value={data?.region??''} disabled={!data||busy} onChange={e=>void region(e.target.value)}>
          <option value="">Turn off trend feeds</option>
          {Object.entries(regions).map(([k,v])=><option key={k} value={k}>{v}</option>)}
        </select>
      </div>
      <p>ClipForge checks regional searches every 6 hours and public Mastodon tags every 12 hours. Matching happens on this Mac. These feeds don’t measure popularity on YouTube or Instagram.</p>
      {data?.region&&data.feeds.length<2&&<small>Checking public feeds…</small>}
      {data?.region&&data.feeds.map(f=><div className="research-feed" key={f.provider}>
        <strong>{f.provider}{f.provider==='Google Trends'?' · '+data.region:' · Global'}</strong>
        <small>{f.error||('Checked '+date(f.refreshed))}</small>
        <div>{f.terms.slice(0,8).map(term=><span key={term}>{f.provider==='Google Trends'?term:'#'+term}</span>)}</div>
      </div>)}
      {error&&<p role="alert">{error}</p>}
    </section>
    <section className="panel networks">
      <div className="network-line">
        <h3>Channel watchlist</h3>
        {id&&<select aria-label="Research group" value={id} onChange={e=>choose(e.target.value)}>
          {active.map(g=><option key={g.id} value={g.id}>{g.name}</option>)}
        </select>}
      </div>
      {id?<Watchlist key={id} id={id} root={root} base={base}/>:<p>Create a content group to start a watchlist.</p>}
    </section>
  </div>;
}

type Period={completed:number;shorts:number;highlights:number;seconds:number;verified:number;reclaimed:number;rejected:number;failed:number;reviews:number;access:number;missing:number};
export function OvernightReport({port}:{port:number}){
  const [data,set]=useState<Period>(),[error,fail]=useState('');
  useEffect(()=>{
    const refresh=()=>void api<Period>('http://127.0.0.1:'+port+'/reports/overnight').then(v=>{set(v);fail('');}).catch(e=>fail(String(e)));
    refresh();const timer=setInterval(refresh,30000);return ()=>clearInterval(timer);
  },[port]);
  return <details className="panel disclosure overnight-report">
    <summary>Overnight report · Last 24 hours{data?' · '+(data.shorts+data.highlights)+' local exports':''}</summary>
    {data&&<>
      <dl>{Object.entries({'Completed sources':data.completed,'Analyzed footage':Math.round(data.seconds/60)+' min','Short clips':data.shorts,Highlights:data.highlights,'Verified private uploads':data.verified,'Storage reclaimed':(data.reclaimed/1e9).toFixed(2)+' GB','No selection':data.rejected,'Failed sources':data.failed}).map(([key,value])=><div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>
      <p>Currently waiting · {data.access} need access · {data.reviews} for review · {data.missing} recent files missing</p>
      <small>Source totals include saved progress for jobs that finished in this period. Private uploads count verified deliveries of recent exports.</small>
    </>}
    {error&&<p role="alert">{error}</p>}
  </details>;
}
