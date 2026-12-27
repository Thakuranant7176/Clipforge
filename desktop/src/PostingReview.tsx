import type {CreatorRoute} from './CreatorBrowser';
import {useState} from 'react';
import {invoke} from '@tauri-apps/api/core';

type Draft={title:string;description:string;hashtags:string};
type Saved={draft:Draft;publish_at?:string;state:string};
type Info={browser:CreatorRoute;revision:string;draft:Draft;youtube_api:boolean;saved:Record<string,Saved>};
const names={youtube:'YouTube Shorts',instagram:'Instagram Reels',twitch:'Twitch',tiktok:'TikTok'};
type Platform=keyof typeof names;

export default function PostingReview({base,id,path}:{base:string;id:string;path:string}){
 const [provider,pick]=useState<Platform>('youtube');
 const [info,setInfo]=useState<Info>();
 const [draft,setDraft]=useState<Draft>();
 const [busy,setBusy]=useState(false);
 const [message,setMessage]=useState('');
 const url=base+'/distribution/'+id;
 const saved=info?.saved[provider];
 const api=provider==='youtube'&&info?.youtube_api;
 const stamp=null;
 const current=saved&&saved.draft.title===draft?.title&&saved.draft.description===draft?.description&&saved.draft.hashtags===draft?.hashtags&&
  (saved.publish_at?new Date(saved.publish_at).toISOString():null)===stamp;
 async function request(route:string,body?:unknown){
   const res=await fetch(url+route,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
   const data=await res.json();
   if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:data.detail?.[0]?.msg||'Review unavailable.');
   return data;
 }
 async function act(fn:()=>Promise<void>){
   setBusy(true);setMessage('');
   try{await fn();}catch(e){setMessage(String(e));}finally{setBusy(false);}
 }
 function select(next:Platform,data:Info){
   pick(next);setMessage('');
   const previous=data.saved[next];
   setDraft(previous?.draft||data.draft);
 }
 async function load(){
   const result=await request('');
   setInfo(result);select(provider,result);
 }
 return <details className="posting-review" onToggle={e=>{if(e.currentTarget.open&&!info&&!busy)void act(load);}}>
  <summary>Prepare a post</summary>
  {draft&&info&&<fieldset disabled={busy}>
    <label>Destination<select value={provider} onChange={e=>select(e.target.value as Platform,info)}>
      {Object.entries(names).map(([k,v])=><option key={k} value={k}>{v}</option>)}
    </select></label>
    {(['title','description','hashtags'] as const).map(k=><label key={k}>{k[0].toUpperCase()+k.slice(1)}
      <textarea rows={k==='description'?3:2} value={draft[k]} onChange={e=>setDraft({...draft,[k]:e.target.value})}/></label>)}
    {info.browser?.problem || !info.browser
      ? <p role="alert">{info.browser?.problem || 'Restart ClipForge to check your creator browser.'}</p>
      : <div className="post-browser">
          <strong>{info.browser.label}</strong>
          <p>{api?'Confirm the channel when you sign in.':'Finder selects your MP4. Check the account and choose the file in your browser.'}</p>
        </div>}

    <div className="button-row">
     {(!saved||saved.state==='reviewed')&&<button className="secondary-button" disabled={!!current} onClick={()=>void act(async()=>{
      await request('/review',{provider,revision:info.revision,draft,publish_at:stamp});await load();setMessage('Saved locally.');
     })}>{current?'Reviewed':'Save review'}</button>}
     {api&&info.browser?.selected&&current&&saved?.state==='reviewed'&&<button className="primary-button" onClick={()=>void act(async()=>{
      await request('/youtube',{revision:info.revision,action:'upload private'});await load();
     })}>Authorize private upload</button>}
     <button className="text-button" disabled={!info.browser?.selected} onClick={()=>void act(async()=>{
      await invoke('open_in_finder',{path});
      await invoke('open_platform',{provider:provider==='youtube'?'youtube-upload':provider,expected:info.browser.selected});
     })}>{provider==='youtube'?'Open YouTube upload':'Open '+names[provider]}</button>
    </div>
    {saved&&saved.state!=='reviewed'&&<p>{saved.state}</p>}
  </fieldset>}
  {busy&&<p role="status">Working…</p>}{message&&<p role="status">{message}</p>}
 </details>;
}
