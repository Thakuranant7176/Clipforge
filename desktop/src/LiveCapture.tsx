import {OvernightReport} from './Research';
import {modelName,ModelRolesList, type ModelRoles} from './LocalModels';
import {DestinationPicker, type Destinations} from './Social';
import Overnight,{queuedSource,useOvernight} from './Overnight';
import SessionCleanup from './SessionCleanup';
import {api,SourceCategories} from './Preferences';
import {contentNames} from "./QualityControl";
import {Icon} from "./StudioIcons";
import Skyline from "./Skyline";
import type { ClipArchive } from "./clipforge";
import { open } from "@tauri-apps/plugin-dialog";
import { invoke } from "@tauri-apps/api/core";
import { useEffect, useRef, useState, type PointerEvent } from "react";

export interface LiveChunk { archive?: ClipArchive; id: string; path: string; start: number; end: number; composed?: boolean }
type Region = { x: number; y: number; width: number; height: number };
type Regions = { facecam: Region; gameplay: Region };
const defaults: Regions = { facecam: { x: .67, y: .04, width: .29, height: .28 }, gameplay: { x: 0, y: .32, width: 1, height: .68 } };
interface Session {
  output_mode?:'short'|'highlights';preferred_minutes?:number;highlight_captions?:boolean;
  continuous_seconds?:number;failure_stage?:string;analysis_complete?:boolean;
  event_coverage?:{requested:number;compared:number;failed:string[]}; category?:string;content_type?:string; group_id?:string|null; brand?:{name:string}; archived?:number; processing_mode?:string;batch_id?:string;models?:ModelRoles;fallbacks?:string[];status?:string;content?:string;progress?:number;analyzed_windows?:number;total_seconds?:number;selection_reason?:string;rendering?:number; source_kind?:'auto'|'live'|'video'|'local'; archive?: ClipArchive; id: string; url: string; title: string; state: string; detail: string; chunks: LiveChunk[]; review_pending?: number; captioned?: number; caption_pending?: number; caption_errors?: string[]; ready_files?: {name:string;path:string;seconds:number;title?:string;reason?:string}[]; free_gb?:number|null; recorded_seconds?:number; phase?:string; reclaimed_mb?:number; temporary_folder?:string; smart?:boolean; connection?:{status:string;attempt?:number;maximum?:number;countdown?:number;elapsed?:number;last_success?:number;notify?:boolean} }

function sourceTitle(session: Session) {
  if (session.title && session.title !== 'Connecting') return session.title;
  if (session.source_kind === 'local') return session.url.split('/').pop() || 'Local video';
  try {
    const link = new URL(session.url);
    const platform = link.hostname.endsWith('twitch.tv') ? 'Twitch' : 'YouTube';
    const identifier = link.searchParams.get('v') || link.pathname.split('/').filter(Boolean).pop();
    return [platform, session.source_kind === 'live' ? 'live' : session.source_kind==='auto'?'link':'video', identifier && '· ' + identifier].filter(Boolean).join(' ');
  } catch { return 'Video source'; }
}

function sourcePhase(session: Session) {
  if(session.status==='rendering')return 'Exporting · '+Math.round((session.progress||0)*100)+'%';
  if(session.status==='queued')return 'Waiting for a worker';
  if(session.status==='rejected')return 'No qualifying highlights';
  if(session.status==='failed'&&session.state!=='error')return 'Check exports';
  if(session.phase==='Interrupted')return 'Interrupted';
  if (session.state === 'error') {
    if (session.connection?.status === 'Recovery failed') return 'Disconnected';
    if (session.source_kind === 'live' && !session.archive) return 'Could not connect';
    return 'Processing failed';
  }
  if (session.state === 'complete') return 'Finished';
  if (session.state === 'stopped') return 'Stopped';
  if (session.connection?.status === 'Waiting for video') return 'Waiting for video';
  return session.phase || session.state;
}

export default function LiveCapture({ onSocial, port, storageRoot, onChunk, onCreate, onQueue, onAttention, activity=false, onPreferences, onLibrary }: {
  onSocial:()=>void; onCreate:()=>void; onQueue:()=>void; onAttention:(count:number)=>void; activity?: boolean; onPreferences:()=>void; onLibrary:(filter?:'ready'|'review')=>void;
  port: number; storageRoot: string;
  onChunk: (chunk: LiveChunk, title: string, url: string) => Promise<void>;
}) {
  const queue=useOvernight(port);
  const [mode,setMode]=useState('By source');
  const [output,setOutput]=useState<'short'|'highlights'>('short');
  const [preferred,setPreferred]=useState('');
  const [highlightCaptions,setHighlightCaptions]=useState(false);
  const long=output==='highlights';
  const [category,setCategory]=useState('');
  const [content,setContent]=useState('auto');
  const [platformPause,setPlatformPause]=useState(0);
  const [manualReview,setManualReview]=useState<boolean|null>(null);
  const [savedManualReview,setSavedManualReview]=useState<boolean|null>(null);
  const [serviceError, setServiceError] = useState("Starting");
  const [preview, setPreview] = useState("");
  const [previewId, setPreviewId] = useState("");
  const [previewTitle, setPreviewTitle] = useState("");
  const [feedFailed, setFeedFailed] = useState(false);
  const [activeRegion, setActiveRegion] = useState<keyof Regions>("facecam");
  const [drawing, setDrawing] = useState(false);
  const canvas = useRef<HTMLDivElement>(null);
  const drag = useRef<{ name: keyof Regions; mode: string; x: number; y: number; original: Region } | null>(null);
  const [framingMode,setFramingMode]=useState<'auto'|'manual'|'gameplay'>('auto');
  const [framingMessage,setFramingMessage]=useState('Automatic framing checks each clip.');
  const [crop, setCrop] = useState(false);
  const [regions, setRegions] = useState<Regions>(defaults);
  const [presetName, setPresetName] = useState("");
  const [presets, setPresets] = useState<Record<string, Regions>>(() => {
    try { return JSON.parse(localStorage.getItem("clipforge-live-regions") || "{}"); } catch { return {}; }
  });
  const [chatPath,setChatPath]=useState(''),[chatOffset,setChatOffset]=useState(0);
  const [creatorName, setCreatorName] = useState("");
  const [url, setUrl] = useState("");
  const [destinations,setDestinations]=useState<Destinations>(null);
  const pendingGroup=useRef<string|null>(null);
  useEffect(()=>{
    const select=(e:Event)=>{
      pendingGroup.current=(e as CustomEvent<string>).detail;
      if(url.trim()){
        setDestinations({group_id:pendingGroup.current,ids:[],upload:false,cleanup:false});
        pendingGroup.current=null;
      }
    };
    window.addEventListener('group-source',select);
    return ()=>window.removeEventListener('group-source',select);
  },[url]);
  useEffect(()=>{
    const group_id=pendingGroup.current;
    setDestinations(group_id?{group_id,ids:[],upload:false,cleanup:false}:null);
    if(url.trim())pendingGroup.current=null;
  },[url]);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [cleanup,setCleanup]=useState<Session>();
  const [cleanupNotice,setCleanupNotice]=useState('');
  const startedHere=useRef(new Set<string>());
  useEffect(()=>{
    const queued=queue.data?.items.filter(queuedSource)??[];
    const needsAttention=new Set(queued.filter(item=>['failed','needs_access'].includes(item.state)).map(item=>item.id));
    for(const s of sessions)if(s.status==='failed'&&!queued.some(item=>item.id===s.id))needsAttention.add(s.id);
    onAttention(needsAttention.size);
  },[sessions,queue.data,onAttention]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [optionsOpen,setOptionsOpen]=useState(false);
  const [starting,setStarting]=useState(false);
  const [sourceKind, setSourceKind] = useState<'auto'|'live'|'video'|'local'>('auto');
  
  const [retrying, setRetrying] = useState<string | null>(null);
  const [checking,check] = useState('');
  const [diagnoses,report] = useState<Record<string,string>>({});
  async function checkLink(id:string){
    check(id);
    try{
      const {detail}=await api<{detail:string}>(base+'/'+id+'/check-link',{});
      report(old=>({...old,[id]:detail}));
    }catch(e){report(old=>({...old,[id]:String(e)}));}
    finally{check('');}
  }
  const retryCaptions = async (id:string) => {
    report(old=>({...old,[id]:''}));
    setRetrying(id); setError('');
    try {
      const response = await fetch(base + '/' + id + '/retry-captions', {method:'POST'});
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || 'Could not retry this source.');
      startedHere.current.add(id);
      setSessions(current => current.map(s => s.id === id ? result : s));
    } catch (reason) { setError(String(reason)); }
    finally { setRetrying(null); }
  };
  const dismissSession = async (id: string) => {
    setError("");
    try {
      const response = await fetch(base + "/" + id, { method: "DELETE" });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not dismiss session.");
      setSessions(current => current.filter(s => s.id !== id));
    } catch (reason) { setError(String(reason)); }
  };
  const received = useRef(new Set<string>());
  const handler = useRef(onChunk);
  handler.current = onChunk;
  const base = `http://127.0.0.1:${port}/smart`;
  useEffect(()=>{
    let cancel=false;
    const check=()=>fetch('http://127.0.0.1:'+port+'/browser/status').then(r=>r.json()).then(d=>{
      if(!cancel)setPlatformPause(d.providers.find((p:{id:string})=>p.id==='youtube')?.retry_after||0);
    }).catch(()=>{});
    void check();const timer=setInterval(check,15000);
    return()=>{cancel=true;clearInterval(timer);};
  },[port]);
  async function platform(session:Session){
    const provider=session.url.includes('twitch.tv')?'twitch':'youtube';
    try{
      if(!session.group_id){await invoke("open_platform",{provider});return;}
      const response=await fetch(`http://127.0.0.1:${port}/social/groups/${session.group_id}/dashboard/${provider}`,{method:'POST'});
      if(!response.ok)throw Error((await response.json()).detail||'Check the group profile in Social.');
    }catch(e){setError(String(e));}
  }
  async function chooseVideo(previous?:Session){try{const path=await open({multiple:false,filters:[{name:'Video',extensions:['mp4','mov','mkv','webm','m4v','avi','ts']}]});if(typeof path==='string'){
    if(previous){
      setOutput(previous.output_mode||'short');setPreferred(String(previous.preferred_minutes||''));
      setHighlightCaptions(!!previous.highlight_captions);
      setCategory(previous.category||'');setContent(previous.content_type||'auto');
      pendingGroup.current=previous.group_id??null;
      setDestinations(previous.group_id?{group_id:previous.group_id,ids:[],upload:false,cleanup:false}:null);
      setChatPath('');setChatOffset(0);setCreatorName('');setCrop(false);setFramingMode('auto');
    }
    setError('');setUrl(path);setSourceKind('local');clearPreview();onCreate();}}catch(e){setError(String(e));}}
  const previewBase = `http://127.0.0.1:${port}/live`;
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    let failures = 0;
    const poll = async () => {
      try {
        const response = await fetch(base + "/sessions?storage_root=" + encodeURIComponent(storageRoot));
        if (!response.ok) throw new Error("Live capture service is starting. Please wait.");
        const data: Session[] = await response.json();
        if (cancelled) return;
        failures = 0;
        setSessions(data.slice().reverse());
        void fetch(`http://127.0.0.1:${port}/quality/settings`).then(r=>r.json()).then(d=>{if(!cancelled)setSavedManualReview(d.config.manual_review);}).catch(()=>{});
        setServiceError("");
        for (const session of data) for (const chunk of session.chunks) {
          if (cancelled) return;
          if (received.current.has(chunk.id)) continue;
          await handler.current(chunk, session.title, session.url);
          received.current.add(chunk.id);
        }
      } catch (reason) {
        if (!cancelled && ++failures >= 2) setServiceError("Connection unavailable");
      } finally {
        if (!cancelled) timer = setTimeout(poll, failures ? 1900 : 4000);
      }
    };
    void poll();
    return () => { cancelled = true; clearTimeout(timer); };
  }, [base, storageRoot]);
  useEffect(() => {
    return () => { if (previewId) void fetch(previewBase + "/preview/" + previewId, { method: "DELETE" }).catch(() => {}); };
  }, [base, previewId]);
  const clearPreview = () => { setPreview(""); setPreviewId(""); setFeedFailed(false); };
  const point = (event: PointerEvent<HTMLDivElement>) => {
    const bounds = canvas.current!.getBoundingClientRect();
    return { x: Math.max(0, Math.min(1, (event.clientX-bounds.left)/bounds.width)), y: Math.max(0, Math.min(1, (event.clientY-bounds.top)/bounds.height)) };
  };
  const beginRegion = (event: PointerEvent<HTMLDivElement>) => {
    if (event.button !== 0) return;
    const target = drawing ? null : (event.target as HTMLElement).closest<HTMLElement>("[data-region]");
    const name = (target?.dataset.region as keyof Regions) || activeRegion;
    const mode = target?.dataset.mode || "draw";
    const pos = point(event);
    drag.current = { name, mode, ...pos, original: { ...regions[name] } };
    setActiveRegion(name); setDrawing(false);
    event.currentTarget.setPointerCapture(event.pointerId);
    event.preventDefault();
  };
  const moveRegion = (event: PointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    if (!d) return;
    const p = point(event), dx = p.x-d.x, dy = p.y-d.y;
    let r: Region;
    if (d.mode === "move") r = { ...d.original, x: Math.max(0, Math.min(1-d.original.width, d.original.x+dx)), y: Math.max(0, Math.min(1-d.original.height, d.original.y+dy)) };
    else if (d.mode === "resize") r = { ...d.original, width: Math.max(.02, Math.min(1-d.original.x, d.original.width+dx)), height: Math.max(.02, Math.min(1-d.original.y, d.original.height+dy)) };
    else {
      const x = Math.min(.98, Math.min(d.x, p.x)), y = Math.min(.98, Math.min(d.y, p.y));
      r = { x, y, width: Math.min(1-x, Math.max(.02, Math.abs(dx))), height: Math.min(1-y, Math.max(.02, Math.abs(dy))) };
    }
    setFramingMode('manual');setCrop(true);
    setRegions(current => ({ ...current, [d.name]: r }));
  };
  const panelPreview=framingMode==='manual'||(framingMode==='auto'&&['auto','gaming','reaction'].includes(content));
  const loadPreview = async () => {
    setBusy(true); setError(""); clearPreview();
    try {
      const response = await fetch(previewBase + "/preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: url.trim(), automatic:sourceKind==="auto", recorded: sourceKind === "video", local: sourceKind === "local" }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail);
      if(panelPreview&&framingMode==='auto'&&data.framing){setFramingMessage(data.framing.reason+' Preview suggestion; checked again across each clip.');setCrop(Boolean(data.framing.regions));if(data.framing.regions)setRegions(data.framing.regions);}
      setPreview(data.image); setPreviewId(data.id); setPreviewTitle(data.title); setFeedFailed(false);
    } catch (reason) { setError(String(reason)); }
    finally { setBusy(false); }
  };
  const savePreset = () => {
    if (!presetName.trim()) return;
    const next = { ...presets, [presetName.trim()]: regions };
    setPresets(next);
    try { localStorage.setItem("clipforge-live-regions", JSON.stringify(next)); }
    catch { setError("Could not save streamer areas."); }
  };
  const changeRegion = (name: keyof Regions, key: keyof Region, value: number) => {
    setFramingMode('manual');setCrop(true);
    setRegions(current => {
      const next = { ...current[name], [key]: value };
      next.width = Math.min(next.width, 1-next.x);
      next.height = Math.min(next.height, 1-next.y);
      return { ...current, [name]: next };
    });
  };
  const start = async (later=false) => {
    setStarting(true); setBusy(true); setError("");
    try {
      if(destinations?.upload&&!destinations.ids.length)throw new Error('Choose an account or turn off Upload after rendering.');
      const source={output_mode:output,preferred_minutes:long&&preferred?Number(preferred):null,
        highlight_captions:long&&highlightCaptions,category:category||null,group_id:destinations?.group_id??null,social_accounts:destinations?.ids??[],cleanup_uploaded:destinations?.cleanup??false,url:url.trim(),source_kind:sourceKind,processing_mode:mode,content_type:content,manual_review:manualReview,
        chat_path:chatPath||null,chat_offset:chatOffset,storage_root:storageRoot,creator_name:creatorName.trim(),
        framing_mode:long?'gameplay':framingMode,regions:!long&&framingMode==='manual'&&crop?regions:null};
      const added=await queue.send(later?'add':'add?start_now=true',source);
      if(!added)return;
      if(added.added_id)startedHere.current.add(added.added_id);
      setUrl('');setSourceKind('auto');setContent('auto');setCategory('');setCreatorName('');setChatPath('');setChatOffset(0);
      setFramingMode('auto');setCrop(false);setRegions(defaults);setPresetName('');setManualReview(null);
      setFramingMessage('Automatic framing checks each clip.');
      setOptionsOpen(false); clearPreview();

    } catch (reason) { setError(String(reason)); }
    finally { setBusy(false); setStarting(false); }
  };
  const stop = async (id: string) => {
    try {
      const response = await fetch(base + "/" + id + "/stop", { method: "POST" });
      if (!response.ok) throw new Error("Could not stop capture. Please retry.");
    } catch (reason) { setError(String(reason)); }
  };
  const activeStates=["starting","recording","processing","reconnecting","stopping"];
  const tracked=queue.data?.items.filter(queuedSource)??[];
  const managed=(session:Session)=>tracked.find(item=>item.id===session.id);
  const visibleSessions=sessions.filter(s=>{
    const item=managed(s);
    if(activity)return !item;
    if(item&&item.state!=='running')return false;
    return !!s.rendering||activeStates.includes(s.state)||!!s.caption_errors?.length||
      (startedHere.current.has(s.id)&&(s.status==='failed'||!s.captioned));
  });
  const activeCount=visibleSessions.filter(s=>!!s.rendering||activeStates.includes(s.state)).length;
  const sessionCard=(session:Session)=><article className="session-card" key={session.id}>
        <div className="session-title">
          <span className={`activity-dot ${session.status==='failed'?'failed':session.phase==='Recording live stream'?'pulsing':activeStates.includes(session.state)?'pending':''}`}/>
          <div><h4>{session.brand?.name&&session.brand.name+' · '}{sourceTitle(session)}</h4>
            <p role="status">{sourcePhase(session)}{session.models?.reason&&' · '+modelName(session.models.reason)+' selection'}{session.archived?' · '+session.archived+' uploaded':''} · {session.captioned??0} {(session.captioned??0)===1?'clip':'clips'} ready{session.review_pending?` · ${session.review_pending} to review`:''}</p>
          </div>
          <span className={`state-badge ${session.status==='failed'?'needs-attention':['queued','rejected','stopped'].includes(session.status||'')?'neutral':''}`}>{session.status}</span>
        </div>
        {session.total_seconds&&session.state==='processing'?<progress className="source-progress" aria-label="Analyzed footage" value={Math.min(session.total_seconds,session.recorded_seconds||0)} max={session.total_seconds}/>:null}
        {!!session.connection?.status&&session.source_kind==='live'&&<p className="hint">{session.connection.status}{session.connection.attempt?' · Attempt '+session.connection.attempt+' of '+session.connection.maximum:''}</p>}
        {session.status==='failed'&&!managed(session)&&session.source_kind!=='local'&&!session.archive&&<div className="account-help"><p>Import a permitted recording to keep the category and group. Uploads will be off.</p>
          {session.state==='error'&&session.smart&&<button className="text-button" disabled={!!checking||!!retrying} onClick={()=>void checkLink(session.id)}>{checking===session.id?'Checking link…':'Check link'}</button>}
          <button className="text-button" onClick={()=>void platform(session)}>Open creator dashboard</button>
          <button className="text-button" onClick={()=>{void chooseVideo(session)}}>Choose recording</button>
        </div>}
        {activeStates.includes(session.state)&&session.connection?.countdown!=null&&<p role="status">Retry in {session.connection.countdown}s</p>}
        {!!session.analyzed_windows&&<p className="hint">{Math.round((session.recorded_seconds||0)/60*10)/10} min analyzed{session.content?' · '+(contentNames[session.content]||session.content):''}{session.state==='processing'&&!session.captioned&&!session.rendering&&session.selection_reason?' · '+session.selection_reason:''}</p>}
        {session.output_mode==='highlights'&&<p className="hint">Highlights · Landscape 16:9{session.source_kind==='live'&&session.state==='processing'?' · '+Math.floor((session.continuous_seconds||0)/60)+' min of continuous context':''}</p>}
        {session.fallbacks?.some(note=>note.startsWith('Reduced visual coverage'))&&<p className="mode-note">Some frames could not be assessed. Other available evidence was kept. See Source details.</p>}
        {session.failure_stage&&session.state==='error'&&<p className="hint">Stopped at {session.failure_stage.toLowerCase()}. Retry resumes from saved progress.</p>}
        {session.state==='error'&&diagnoses[session.id]?<p role="status">{diagnoses[session.id]}</p>:
          session.detail&&<p role={session.status==='failed'?'alert':'status'}>{session.detail}</p>}
        {session.caption_errors?.map((message,i)=><p role="alert" key={i}>{message}</p>)}
        {session.free_gb!=null&&session.free_gb<10&&<p role="alert">Storage is low. Capture stops below 2 GB free.</p>}
        <div className="button-row">
          {!!session.archived&&<button className="secondary-button" onClick={onSocial}>View in Social</button>}
          {!!session.captioned&&<button className="primary-button" onClick={()=>onLibrary('ready')}>View clips</button>}
          {!!session.review_pending&&<button className="secondary-button" onClick={()=>onLibrary('review')}>{session.caption_errors?.length?'Review failed export':'Review clips'}</button>}
          {!!session.ready_files?.length&&<button className="secondary-button" onClick={()=>void invoke('open_in_finder',{path:session.ready_files![session.ready_files!.length-1].path}).catch(e=>setError(String(e)))}>Show latest in Finder</button>}
          {!session.archived&&!session.ready_files?.length&&session.archive&&session.state!=='processing'&&<button className="secondary-button" onClick={()=>void invoke('open_in_finder',{path:session.archive!.folder}).catch(e=>setError(String(e)))}>Open folder</button>}
          {activeStates.includes(session.state)?<button className="text-button" onClick={()=>void stop(session.id)}>Stop clipping</button>:!session.rendering&&!managed(session)&&<button className="text-button" onClick={()=>void dismissSession(session.id)}>Dismiss</button>}
          {!activeStates.includes(session.state)&&!session.rendering&&!managed(session)&&<button className="text-button cleanup-action" onClick={()=>setCleanup(session)}>Delete session</button>}
          {session.connection?.status!=='Recovery failed'&&(session.state==='error'||(session.state==='stopped'&&['local','video'].includes(session.source_kind||'')))&&!managed(session)&&<button className="secondary-button" disabled={retrying===session.id} onClick={()=>void retryCaptions(session.id)}>{retrying===session.id?'Resuming…':session.state==='stopped'?'Resume':'Retry'}</button>}
          {!managed(session)&&session.connection?.status==='Recovery failed'&&<button onClick={()=>void fetch(base+`/${session.id}/reconnect`,{method:'POST'}).then(async r=>{if(!r.ok)throw Error(JSON.stringify(await r.json()));}).catch(e=>setError(String(e)))}>Reconnect</button>}
        </div>
        <details className="disclosure session-details"><summary>Source details</summary>
          {session.fallbacks?.map(note=><p key={note}>{note}</p>)}
          {session.event_coverage&&<p>Last section · {session.event_coverage.compared} of {session.event_coverage.requested} frame comparisons completed.</p>}
          {session.models?.reason&&<><strong>{session.processing_mode || 'Local AI'}</strong><ModelRolesList models={session.models}/></>}
          <p className="source-summary">{session.archive?.folder}</p><p>{session.free_gb!=null?`${session.free_gb} GB free · `:''}{session.reclaimed_mb??0} MB temporary footage cleared</p>{session.state==='error'&&session.archive&&session.temporary_folder&&<button className="secondary-button" onClick={()=>void invoke('open_in_finder',{path:session.temporary_folder}).catch(e=>setError(String(e)))}>Open retained footage</button>}</details>
      </article>;
  const renderQueued=(key:string)=>{
    const session=sessions.find(s=>s.id===key);
    return session?sessionCard(session):null;
  };
  return <div className="capture-workspace">
    <section className="source-composer" hidden={activity}>
      <header className="composer-heading">
        <div><h2>Create clips</h2><p>Start with a YouTube or Twitch link, or a local video.</p></div>
        <Skyline/>
      </header>
      <div className="panel composer-sheet">
        {platformPause>0&&<p role="status">YouTube requests paused for {Math.ceil(platformPause/60)} min after a rate limit. Local files are available.</p>}
        <form className="live-input-row"  onSubmit={event=>{event.preventDefault();if(!busy&&!queue.working&&url.trim()&&!serviceError)void start();}}>
          <label className="source-input">
            <Icon name={sourceKind==='local'?'file':'link'}/>
            <span className="visually-hidden">{sourceKind==='live'?'Live stream link':sourceKind==='local'?'Video file':'Video link'}</span>
            <input id="clip-source" placeholder={sourceKind==='local'?'Choose a video on this Mac':sourceKind==='live'?'Paste a YouTube or Twitch live link':'Paste a video or livestream link'} value={url} readOnly={sourceKind==='local'} disabled={busy}
              onChange={e=>{setUrl(e.target.value);setError('');clearPreview();}}/>
            {sourceKind==='local'&&<button type="button" className="secondary-button" disabled={busy} onClick={()=>{setUrl("");setSourceKind("auto");setError("");clearPreview();}}>Remove</button>}
          </label>
          <button type="submit" className="primary-button start-clipping" disabled={busy||queue.working||!url.trim()||!!serviceError}>
            {starting?'Adding…':busy?'Loading preview…':queue.data?.active?'Add to queue':queue.data?.pending?'Add & start queue':long?'Find highlights':sourceKind==='live'?'Start live clipping':'Find clips'}<Icon name="arrow" size={17}/>
          </button>
        </form>
        <div className="source-choices">
          <SourceCategories base={base.replace('/smart','')} value={category} disabled={busy} onSelect={(key,kind)=>{setCategory(key);setContent(kind);clearPreview();}}/>
          <div className="category-bar output-mode" role="group" aria-label="Output">
            <button type="button" disabled={busy} aria-pressed={!long} onClick={()=>setOutput('short')}>Short clips</button>
            <button type="button" disabled={busy} aria-pressed={long} onClick={()=>{setOutput('highlights');clearPreview();}}>Highlights</button>
          </div>
        </div>
        {!long&&url.trim()&&<div className="highlight-preferences">Usually 30–40s · 10s for a punchline · Up to 70s for a standout moment</div>}
        {long&&<div className="highlight-preferences">
          <span>Landscape 16:9 · One continuous passage</span>
          <label>Length
            <select aria-label="Preferred highlight length" value={preferred} disabled={busy} onChange={e=>setPreferred(e.target.value)}>
              <option value="">Auto · 1–15 min</option>
              {[1,2,5,10,15].map(n=><option key={n} value={n}>About {n} min</option>)}
            </select>
          </label>
          <label><input type="checkbox" checked={highlightCaptions} disabled={busy}
            onChange={e=>setHighlightCaptions(e.target.checked)}/>Captions</label>
          {sourceKind==='live'&&<small>Live highlights need at least one continuous minute and a complete ending.</small>}
        </div>}
        <div className="composer-footer">
          <button className="text-button choose-video" disabled={busy} onClick={()=>void chooseVideo()}><Icon name="file" size={17}/>{sourceKind==='local'?'Change file':'Choose video file'}</button>
          <label className="mode-picker"><span className="visually-hidden">Processing mode</span>
            <select value={mode} onChange={e=>setMode(e.target.value)} disabled={busy}>
              <option>By source</option><option>Fast</option><option>Balanced</option><option>Maximum Quality</option>
            </select>
          </label>
          {url.trim()&&!queue.data?.active&&<button className="text-button night-add" disabled={busy||!!serviceError||queue.working} onClick={()=>void start(true)}>Queue for later</button>}
          {!category&&content!=='auto'&&<span>{contentNames[content]}</span>}
          {(manualReview??savedManualReview)&&<span>Review before export</span>}
          {!long&&framingMode!=='auto'&&<span>{framingMode==='gameplay'?'Full frame':'Custom framing'}</span>}
          <button className="text-button" aria-expanded={optionsOpen} aria-controls="source-options" onClick={()=>setOptionsOpen(!optionsOpen)}><Icon name="sliders" size={16}/>{optionsOpen?'Hide options':'Options'}<Icon name="down" size={15}/></button>
        </div>
        {url.trim()&&<DestinationPicker {...{port,busy,onSocial}} value={destinations} change={setDestinations}/>}
        {mode==='By source'&&url.trim()&&<p className="hint mode-hint">{sourceKind==='local'||sourceKind==='video'?'Maximum Quality for recordings. Analysis may take several hours.':sourceKind==='live'?'Live streams take priority and use Balanced mode.':'Live streams take priority. Recordings use Maximum Quality, one at a time.'}</p>}
        {mode!=='By source'&&mode!=='Balanced'&&<p className="hint mode-hint">{mode==='Fast'?'Lighter transcription and a faster 720p export.':'Extra visual and boundary checks with high quality export.'} Missing models download on first use.</p>}
        <div id="source-options" className="source-options" hidden={!optionsOpen}>
          <div className="option-grid">
            <label>Content style<select value={content} onChange={e=>{setCategory('');setContent(e.target.value);if(framingMode==='auto'){setCrop(false);setFramingMessage('Automatic framing checks each clip.');}}}>{Object.entries(contentNames).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
            {!long&&<label>Framing<select value={framingMode} onChange={e=>{const m=e.target.value as 'auto'|'manual'|'gameplay';setFramingMode(m);setCrop(m==='manual');setFramingMessage(m==='auto'?'Framing follows the selected content.':m==='gameplay'?'The full source is preserved without a camera panel.':'Preview the video to choose your areas.');}}><option value="auto">Detect automatically</option><option value="gameplay">Keep full frame</option><option value="manual">Choose split panels</option></select></label>}
          </div>
          <div className="button-row">{!long&&<button className="secondary-button" disabled={busy||!url.trim()} onClick={()=>void loadPreview()}>Preview & adjust areas</button>}<button className="secondary-button" onClick={onPreferences}>Export settings</button></div>
          <p className="hint">{long?'Highlights preserve the original composition. Length preferences never force a cut.':framingMode==='auto'&&['podcast','standup','talking_head'].includes(content)
            ?'Portrait clips follow sustained speaker turns. Adjust individual shots in Clip Editor.'
            :framingMessage}</p>
          <details className="disclosure source-extras"><summary>Source details</summary>
          <label className="field-label">Creator folder<input placeholder="Use channel name" value={creatorName} onChange={e=>setCreatorName(e.target.value)}/></label>
          {sourceKind!=='local'&&<label>Link type<select disabled={busy} value={sourceKind} onChange={e=>{setSourceKind(e.target.value as 'auto'|'live'|'video');clearPreview();}}><option value="auto">Detect automatically</option><option value="live">Live stream</option><option value="video">Recorded video</option></select></label>}
          <label>Export<select value={manualReview===null?'settings':manualReview?'review':'automatic'} onChange={e=>setManualReview(e.target.value==='settings'?null:e.target.value==='review')}><option value="settings">Use my defaults</option><option value="automatic">Export automatically</option><option value="review">Review first</option></select></label>
          <p className="hint">Use timestamped JSONL chat to help find reactions.</p><div className="button-row"><button className="secondary-button" onClick={()=>void open({multiple:false,filters:[{name:'Chat JSONL',extensions:['jsonl']}]}).then(p=>{if(typeof p==='string')setChatPath(p);}).catch(e=>setError(String(e)))}>Choose chat file</button>{chatPath&&<button onClick={()=>setChatPath('')}>Clear chat</button>}</div><p className="hint">{chatPath||'No chat imported'}</p><label>Chat offset (seconds)<input type="number" min={-86400} max={86400} value={chatOffset} onChange={e=>setChatOffset(Number(e.target.value))}/></label></details>
      {!long&&(crop||preview) && <div className="live-regions">
        {panelPreview&&<><p>Green is the facecam. Blue is the stream or gameplay area. The suggested clip layout places facecam above gameplay. Original footage stays intact.</p>
        <div className="live-presets"><select aria-label="Saved streamer areas" defaultValue="" onChange={event => { if (presets[event.target.value]) { setRegions(presets[event.target.value]); setFramingMode('manual'); setCrop(true); setPresetName(event.target.value); } }}>
          <option value="">Load streamer areas…</option>
          {Object.keys(presets).map(name => <option key={name}>{name}</option>)}
        </select>
        <input aria-label="Streamer preset name" placeholder="Streamer name" value={presetName} onChange={event => setPresetName(event.target.value)} />
        <button className="secondary-button" onClick={savePreset} disabled={!presetName.trim()}>Save areas</button></div></>}
        {!preview && <div className="live-preview-empty" role="status">{busy ? "Connecting to the live video…" : "Add your source and select Preview & adjust areas."}</div>}
        {preview && <>
          <div className="live-framing-toolbar">
            <strong>{previewTitle}</strong>
            {panelPreview&&<div className="priority-options">
              <button className={`priority ${activeRegion === "facecam" ? "active" : ""}`} onClick={() => { setActiveRegion("facecam"); setDrawing(true); }}>Draw facecam</button>
              <button className={`priority ${activeRegion === "gameplay" ? "active" : ""}`} onClick={() => { setActiveRegion("gameplay"); setDrawing(true); }}>Draw gameplay</button></div>}
          </div>
          {panelPreview&&<p>Drag on the video to draw the selected area. Drag a box to move it; drag its bottom-right handle to resize. Sliders below allow precise adjustment.</p>}
          <div ref={canvas} className="live-framing-canvas" onPointerDown={panelPreview?beginRegion:undefined} onPointerMove={moveRegion}
            onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }} onLostPointerCapture={() => { drag.current = null; }}>
            <img src={preview} alt="Live stream framing reference" draggable={false} />
            {previewId && !feedFailed && <img className="live-moving-preview" src={`${previewBase}/preview/${previewId}/feed`} alt="Moving video preview" draggable={false} onError={() => setFeedFailed(true)} />}
            {panelPreview && crop && (["facecam", "gameplay"] as const).map(name => {
              const r = regions[name];
              return <div key={name} data-region={name} data-mode="move" className={`live-region-box ${name} ${activeRegion === name ? "selected" : ""}`}
                style={{ left: r.x*100+"%", top: r.y*100+"%", width: r.width*100+"%", height: r.height*100+"%", zIndex: activeRegion === name ? 3 : 2 }}>
                <span>{name === "facecam" ? "Facecam" : "Gameplay"}</span>
                <span className="live-resize-handle" data-region={name} data-mode="resize" />
              </div>;
            })}
          </div>
          <p className="hint">{feedFailed ? "Moving preview disconnected. The reference frame remains visible; select Preview & adjust areas to reconnect." : "Live framing preview · muted · 5 frames/sec · reconnect after 10 minutes. Capture keeps full-rate video and audio."}</p>
        </>}
        {panelPreview&&<details className="disclosure"><summary>Fine-tune area coordinates</summary>{(["facecam", "gameplay"] as const).map(name => <fieldset key={name}>
          <legend>{name === "facecam" ? "Facecam area" : "Stream / gameplay area"}</legend>
          {(["x", "y", "width", "height"] as const).map(key => <label key={key} style={{ display: "inline-block", padding: 8 }}>
            {key} {Math.round(regions[name][key]*100)}%
            <input aria-label={name + " " + key} type="range" min={key === "width" || key === "height" ? .02 : 0}
              max={key === "x" || key === "y" ? .98 : key === "width" ? 1-regions[name].x : 1-regions[name].y} step={.01}
              value={regions[name][key]} onChange={event => changeRegion(name, key, Number(event.target.value))} />
          </label>)}
        </fieldset>)}</details>}
      </div>}
        </div>
      </div>
    </section>
    {activity&&<OvernightReport port={port}/>}
    {cleanupNotice&&<p className="notice-banner" role="status">{cleanupNotice} <button className="text-button" onClick={()=>setCleanupNotice('')}>Dismiss</button></p>}
    <Overnight queue={queue} activity={activity} busy={busy} onOpen={onQueue} session={renderQueued}
      onDelete={id=>setCleanup(sessions.find(s=>s.id===id))}/>
    {cleanup&&<SessionCleanup url={base+'/'+cleanup.id+'/cleanup'} title={sourceTitle(cleanup)}
      onClose={()=>setCleanup(undefined)} onDone={message=>{
        setSessions(current=>current.filter(s=>s.id!==cleanup.id));
        queue.forget(cleanup.id);
        setCleanupNotice(message);
        setCleanup(undefined);
      }}/>}
    {serviceError&&serviceError!=='Starting'&&<p className="notice-banner" role="status">Connecting to ClipForge… If this continues, open Settings → Advanced Settings → System & storage.</p>}
    {error&&<p className="notice-banner" role="alert">{error}</p>}
    {((activity&&!tracked.length)||visibleSessions.length>0)&&<section className="session-section">
      <div className="section-toolbar"><div><h3>{activity&&tracked.length?'Other sources':activity||activeCount?'Sources':'Recent activity'}</h3></div><span className="quiet-label">{activeCount} active</span></div>
      {visibleSessions.some(s=>activeStates.includes(s.state))&&<p className="hint">Keep ClipForge open while clipping. Each channel keeps its start-date folder.</p>}
      {!visibleSessions.length&&<div className="calm-empty"><Icon name="activity" size={24}/><strong>No sources in progress</strong>
        <button className="text-button" onClick={onCreate}>Add a source <Icon name="arrow" size={16}/></button></div>}
      {visibleSessions.map(sessionCard)}
    </section>}
  </div>;
}
