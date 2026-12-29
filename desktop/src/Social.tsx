import ClipPlayer from './ClipPlayer';
import {Research} from './Research';
import {useEffect, useState} from 'react';
import {invoke} from '@tauri-apps/api/core';
import {Icon} from './StudioIcons';
import './Social.css';

const platforms = {youtube:'YouTube', instagram:'Instagram', twitch:'Twitch'};
type Provider = keyof typeof platforms;
type Account = {ig_status?:string;ig_method?:Login;ig_auto?:boolean;ig_renew_failed?:boolean;ig_expires_at?:number|null;ig_uploaded_at?:number|null;ig_id?:string|null;ig_checked?:number|null;group_id:string|null; username:string|null;id:string; provider:Provider; name:string; channel:string|null; browser:string};
type Directory = {accounts:Account[]; managed:boolean};
type Routes = {selected:string; choices:{id:string;label:string;alias?:string;identity:string;owner?:string}[]; brave:boolean};
type Delivery = {ig_permalink?:string;ig_owner?:string|null;ig_container?:string|null;ig_expires?:number|null;group_id:string|null; username:string|null;
  scheduled?:number|null;
  id:string; account:string; provider:Provider; name:string; channel:string|null; active:number;
  path:string|null; posts:Record<string,string>; cleanup:number; storage:string; detail:string;
  state:string; remote:string|null; export_state:string;
  rating:number|null;posted:number|null;checked:number|null;sampled:number|null;metrics_error?:string;
  metrics:Record<string,number>;
};
const labels: Record<string,string> = {
  ig_url:'Needs hosted MP4', ig_queued:'Queued for Instagram', ig_sending:'Uploading to Meta', ig_processing:'Processing on Instagram',
  ig_polling:'Checking upload', ig_ready:'Ready to review', ig_publishing:'Publishing approved Reel', ig_expired:'Upload unavailable',
  blocked:'Blocked', queued:'Queued', sending:'Uploading privately', checking:'Processing on YouTube',
  verified:'Private on YouTube', confirmed:'Verified by you', manual:'Manual upload',
  failed:'Needs attention', uncertain:'Check Studio first', paused:'Paused',
};

async function request<T>(port:number, path:string, method='GET', body?:unknown):Promise<T> {
  const response=await fetch('http://127.0.0.1:'+port+'/social'+path,{
    method, headers:body?{'Content-Type':'application/json'}:{}, body:JSON.stringify(body)
  });
  const data=await response.json();
  if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:data.detail?.[0]?.msg||'Please try again.');
  return data;
}

function PlatformIcon({provider}:{provider:Provider}){
  return <span className={'network-icon '+provider} aria-hidden="true">
    <svg width="21" height="21" viewBox="0 0 24 24" fill="none">
      {provider==='youtube'?<path fill="currentColor" fillRule="evenodd" d="M12 4C2 4 1 4.5 1 12s1 8 11 8 11-.5 11-8S22 4 12 4ZM10 8l6 4-6 4Z"/>
       :provider==='instagram'?<g stroke="currentColor" strokeWidth="2"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17" cy="7" r=".5"/></g>
       :<path d="M4 3h17v11l-5 5h-4l-4 3v-3H4zm7 4v6m5-6v6" strokeWidth="2" stroke="currentColor"/>}
    </svg>
  </span>;
}


type Group={voice?:string;id:string;name:string;description:string;archived:number;folder:string;style:string;tags:string;problem:string;
  profile:{folder:string;label:string;alias:string;identity:string}|null};
type Refresh=()=>Promise<void>;
export type Destinations = {group_id:string|null;ids:string[];upload:boolean;cleanup:boolean}|null;

export function DestinationPicker({port,busy,value,change,onSocial}:{
  port:number; busy:boolean; value:Destinations; change:(d:Destinations)=>void; onSocial:()=>void;
}){
  const [groups,setGroups]=useState<Group[]>([]);
  const [accounts,setAccounts]=useState<Account[]>([]);
  const [error,setError]=useState('');
  useEffect(()=>{
    let live=true;
    const refresh=()=>Promise.all([request<Group[]>(port,'/groups'),request<Directory>(port,'/accounts')])
      .then(([g,d])=>{if(live){setGroups(g.filter(x=>!x.archived));setAccounts(d.accounts);setError('');}})
      .catch(e=>{if(live)setError(String(e));});
    void refresh();
    window.addEventListener('social-change',refresh);
    return ()=>{live=false;window.removeEventListener('social-change',refresh);};
  },[port]);
  const group=groups.find(g=>g.id===value?.group_id);
  const items=accounts.filter(a=>a.group_id===(value?.group_id??null));
  const reset={group_id:value?.group_id??null,ids:[],upload:false,cleanup:false};
  return <div className="destination-picker">
    <div className="network-line">
      <label>Content group<select disabled={busy} value={value?.group_id??''} onChange={e=>change({...reset,group_id:e.target.value||null})}>
        <option value="">No group</option>
        {groups.map(g=><option key={g.id} value={g.id}>{g.name}</option>)}
        {value?.group_id&&!group&&<option value={value.group_id}>Group unavailable</option>}
      </select></label>
      {!!items.length&&<label><input type="checkbox" disabled={busy} checked={!!value?.upload}
          onChange={e=>change({...reset,upload:e.target.checked,cleanup:e.target.checked})}/>Upload after rendering</label>}
      <button className="text-button" disabled={busy} onClick={onSocial}>{groups.length?'Manage groups':'Create group'} <Icon name="arrow" size={15}/></button>
    </div>
    {error&&<p role="alert">{error}</p>}
    {group&&<p>{group.profile?.label||'No browser connected'} · Groups / {group.folder}{!items.length?' · Local export only':''}</p>}
    {group?.problem&&<p role="alert">{group.problem}</p>}
    {value?.upload&&<>
      <div className="destinations">{items.map(a=><label key={a.id} className={value.ids.includes(a.id)?'picked':''}>
        <input type="checkbox" disabled={busy||!!a.ig_id&&(!a.ig_auto||a.ig_status!=='connected')} checked={value.ids.includes(a.id)}
            onChange={e=>change({...value,ids:e.target.checked?[...value.ids,a.id]:value.ids.filter(id=>id!==a.id)})}/>
        <PlatformIcon provider={a.provider}/>
        <span>{a.name}<small>{platforms[a.provider]} · {a.channel?'Private upload':a.ig_id?a.ig_status!=='connected'?'Reconnect in Social':a.ig_method==='instagram'?'Use Upload':a.ig_auto?'Upload for review':'Auto upload off':'Manual upload'}</small>
          <small>{a.channel||(a.username?'@'+a.username:a.browser)}</small></span>
      </label>)}</div>
      {(!items.length||value.ids.some(id=>!items.some(a=>a.id===id)))&&<p role="alert">Selection unavailable. <button className="text-button" onClick={()=>change(reset)}>Clear destinations</button></p>}
      <p>YouTube uploads stay private. Instagram uploads for review expire in 24 hours. Manual destinations use your browser. You decide when to publish.</p>
      <label><input type="checkbox" checked={value.cleanup} disabled={busy} onChange={e=>change({...value,cleanup:e.target.checked})}/>
        Remove exports only after I rate them and every destination is posted</label>
    </>}
  </div>;
}

type FormProps={group:Group;port:number;cancel:()=>void;refresh:Refresh};

function GroupForm({group,port,cancel,saved}:{group?:Group;port:number;cancel:()=>void;saved:(id:string)=>Promise<void>}){
  const [error,setError]=useState(''),[busy,setBusy]=useState(false);
  return <form className="brand-form" onSubmit={async e=>{
    e.preventDefault();setBusy(true);
    try{
      const data=Object.fromEntries(new FormData(e.currentTarget));
      const result=await request<{id:string}>(port,'/groups'+(group?'/'+group.id:''),'POST',data);
      await saved(result.id);
    }catch(e){setError(String(e));}finally{setBusy(false);}
  }}>
    <h3>{group?'Edit group':'Create group'}</h3>
    <label>Group name<input autoFocus name="name" required maxLength={64} defaultValue={group?.name} placeholder="Gaming, Podcast, Crazy Content…"/></label>
    <label>Description<input name="description" maxLength={500} defaultValue={group?.description} placeholder="What belongs in this group?"/></label>
    <details className="google-guide"><summary>Advanced settings</summary>
      <div className="network-fields">
        <label>Editorial voice<select name="voice" defaultValue={group?.voice||'auto'}>
          <option value="auto">Match the clip</option><option value="gaming">Gaming</option>
          <option value="podcast">Podcast</option><option value="standup">Stand-up</option>
          <option value="education">Educational</option><option value="general">General</option>
        </select></label>
        <label>Title style<select name="style" defaultValue={group?.style||'natural'}>
          <option value="natural">Natural · original hook</option><option value="punchy">Punchy · short and emphatic</option><option value="editorial">Editorial · group name first</option>
        </select></label>
        <label>Priority hashtags<input name="tags" defaultValue={group?.tags} maxLength={100} placeholder="Up to three, like #Speedrun"/></label>
      </div>
      <p>ClipForge adds relevant tags for each highlight. Editorial keeps hashtags out of the title.</p>
    </details>
    {error&&<p role="alert">{error}</p>}
    <div className="network-actions"><button className="primary-button" disabled={busy}>{group?'Save changes':'Create group'}</button><button type="button" className="text-button" onClick={cancel}>Cancel</button></div>
  </form>;
}

function BrowserWizard({group,port,cancel,refresh}:FormProps){
  const [routes,setRoutes]=useState<Routes>(),[identity,setIdentity]=useState(group.profile?.identity||'');
  const [alias,setAlias]=useState(group.profile?.alias||''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const [tested,setTested]=useState('');
  const [message,setMessage]=useState('');
  useEffect(()=>{
    let live=true;
    async function load(){
      try{
        const d=await request<Routes>(port,'/profiles');
        if(live){
          setRoutes(d);
          const match=d.choices.find(c=>!c.owner&&c.id.startsWith('Safari:')&&
            c.id.slice(7).toLowerCase()===group.name.trim().toLowerCase());
          if(match)setIdentity(previous=>previous&&!group.problem?previous:
            d.choices.some(c=>c.identity===previous)?previous:match.identity);
        }
      }catch(e){if(live)setError(String(e));}
    }
    void load();const timer=setInterval(load,2500);
    return ()=>{live=false;clearInterval(timer);};
  },[port,group.name,group.problem]);
  const current=routes?.choices.find(c=>c.identity===identity&&(!c.owner||c.owner===group.id));
  const brave=!!current?.label.startsWith('Brave ·');
  async function act(kind:'test'|'create'|'save'){
    setBusy(true);setError('');setMessage('');
    try{
      const payload={identity,folder:current?.id,alias,...(kind==='save'&&group.problem?{repair:true}:{})};
      if(kind==='save'){
        await request(port,'/groups/'+group.id+'/profile','POST',payload);
        await refresh();cancel();
      }else{
        await request(port,'/profiles/'+kind,'POST',kind==='test'?payload:undefined);
        setTested(kind==='test'?identity:'');
        setMessage(kind==='test'?(current?.id.startsWith('Safari:')?'Paste the copied link in the named Safari window and check your account.':'Check that YouTube opened in the expected profile.'):'Finish creating the profile in Brave. It will appear here automatically.');
      }
    }catch(e){setError(String(e));}finally{setBusy(false);}
  }
  return <div className="brand-form">
    <h3>{group.problem?'Repair browser profile':'Connect browser profile'}</h3>
    {group.problem&&<p>Test the replacement and check the window before confirming. YouTube channel IDs stay connected. Remove manual accounts first and verify them again after repair.</p>}
    <p>Choose a dedicated work profile or a separate browser for {group.name}. ClipForge never reads your login data.</p>
    <label>Browser profile<select value={current?.identity||''} disabled={busy} onChange={e=>{
      setTested('');setIdentity(e.target.value);setAlias(routes?.choices.find(c=>c.identity===e.target.value)?.alias||'');setError('');setMessage('');
    }}>
      <option value="">Select a profile</option>
      {routes?.choices.map(c=><option key={c.identity} disabled={!!c.owner&&c.owner!==group.id} value={c.identity}>{c.label}{c.owner&&c.owner!==group.id?' · In use':''}</option>)}
    </select></label>
    {brave&&<label>Profile name in ClipForge<input maxLength={48} value={alias} placeholder="Editing" onChange={e=>setAlias(e.target.value)}/></label>}
    {current?.id.startsWith('Safari:')&&<p>Open the named Safari window yourself. ClipForge asks before copying a link for you to paste. It never opens the default window.</p>}
    {current&&!brave&&!current.id.startsWith('Safari:')&&<p>This uses the browser’s active profile. Check the signed-in account before each upload.</p>}
    <div className="network-actions">
      {routes?.brave&&<button className="text-button" disabled={busy} onClick={()=>void act('create')}>Create Brave profile</button>}
      <button className="secondary-button" disabled={busy||!current} onClick={()=>void act('test')}>Test profile</button>
    </div>
    {message&&<p role="status">{message}</p>}{error&&<p role="alert">{error}</p>}
    <div className="network-actions"><button disabled={busy||!current||!!group.problem&&tested!==identity} className="primary-button" onClick={()=>void act('save')}>{group.problem?'Confirm replacement':'Connect profile'}</button><button className="text-button" onClick={cancel}>Cancel</button></div>
  </div>;
}

function YouTubeConnection({group,port,directory,refresh,cancel,account}:FormProps&{directory:Directory;account?:Account}){
  const [client,setClient]=useState(directory.managed?'default':account?'saved':'file');
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
  const safari=group.profile?.folder.startsWith('Safari:');
  async function run(step:'api'|'clients'|'audience'|'connect'){
    setBusy(true);setError('');setMessage('');
    try{
      if(step!=='connect'){
        await request(port,'/youtube/console/'+step,'POST',{group_id:group.id});
        setMessage(safari?'Paste the copied link in '+group.profile?.label+'.':'Continue in the selected browser.');
        return;
      }
      await request(port,'/youtube/connect','POST',{group_id:group.id,client_source:client,reconnect_id:account?.id});
      await refresh();cancel();
    }catch(e){setError(String(e));}finally{setBusy(false);}
  }
  return <div className="brand-form">
    <h3>{account?'Reconnect '+account.name:'Connect YouTube'}</h3>
    <p>{group.name} · {group.profile?.label}</p>
    {account?<p>Choose {account.name} ({account.channel}) in Google. ClipForge checks this channel before saving any changes.</p>:
      <p>Choose one channel in Google. Repeat for each channel, even when they share a login. Uploads stay private.</p>}
    {!directory.managed&&<>
      {account&&<label>Google OAuth client
        <select value={client} disabled={busy} onChange={e=>setClient(e.target.value)}>
          <option value="saved">Use this channel’s saved client</option>
          <option value="file">Choose a Desktop JSON for this channel</option>
        </select>
      </label>}
      {client==='file'&&<p>Select your Google Desktop OAuth JSON in the Mac file picker. You can reuse a valid file or choose a different one for each channel. Other connections stay unchanged.</p>}
    </>}
    {safari&&<p>Copy the sign-in link when prompted and paste it in <strong>{group.profile?.label}</strong>.</p>}
    <details className="google-guide"><summary>Google setup and sign-in help</summary>
      <ol>
        <li><button className="text-button" disabled={busy} onClick={()=>void run('api')}>YouTube Data API v3</button> must be enabled in the project.</li>
        <li>For a 403 while testing, add your Google sign-in email under <button className="text-button" disabled={busy} onClick={()=>void run('audience')}>Audience → Test users</button>.</li>
        <li>For 401 deleted_client, restore the deleted client in Google Cloud or create a <button className="text-button" disabled={busy} onClick={()=>void run('clients')}>Desktop app client</button>. {directory.managed?'Ask the app administrator to configure the replacement.':'Select its JSON here and keep the file private.'}</li>
      </ol>
    </details>
    {error&&<p role="alert">{error}</p>}{message&&<p role="status">{message}</p>}
    <div className="network-actions">
      <button className="primary-button" disabled={busy} onClick={()=>void run('connect')}>{busy?'Waiting…':client==='file'?'Choose JSON and sign in':'Sign in with Google'}</button>
      <button className="text-button" disabled={busy} onClick={cancel}>Cancel</button>
    </div>
  </div>;
}

function ChannelCheck({account,port,reconnect,refresh}:{account:Account;port:number;reconnect:()=>void;refresh:Refresh}){
  const [busy,setBusy]=useState(false),[message,setMessage]=useState(''),[error,setError]=useState('');
  async function check(){
    setBusy(true);setError('');setMessage('');
    try{
      const result=await request<{channel:string;name:string}>(port,'/accounts/'+account.id+'/youtube/check','POST');
      if(result.channel!==account.channel)throw new Error('Channel changed. Refresh Social and check again.');
      if(result.name!==account.name)await refresh();
      setMessage('Verified '+result.name+' at '+new Date().toLocaleTimeString()+'.');
    }catch(e){setError(String(e));}finally{setBusy(false);}
  }
  return <>
    <button className="secondary-button" disabled={busy} onClick={()=>void check()}>{busy?'Checking…':'Check connection'}</button>
    <button className="text-button" disabled={busy} onClick={reconnect}>Reconnect</button>
    {error&&<p className="channel-status" role="alert">{error}</p>}
    {message&&<p className="channel-status" role="status">{message}</p>}
  </>;
}

function ConnectAccount({group,port,provider,refresh,cancel}:FormProps&{provider:Exclude<Provider,'youtube'>}){
  const [username,setUsername]=useState(''),[name,setName]=useState('');
  const [opened,setOpened]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const group_id=group.id;
  async function act(kind:string){
    setError('');setBusy(true);
    try{
      if(kind==='signin'){await request(port,'/groups/'+group.id+'/signin','POST',{username,provider});setOpened(true);return;}
      else await request(port,'/accounts','POST',{provider,group_id,name:name.trim()||username,username,verified:true});
      await refresh();cancel();
    }catch(e){setError(String(e));}finally{setBusy(false);}
  }
  return <div className="brand-form">
    <h3>Connect {platforms[provider]}</h3>
    <p>{group.name} · {group.profile?.label}</p>
      <p>{provider==='instagram'?'First confirm the handle, then set up automatic uploads on the saved account.':'Manual upload only.'} Open {provider==='twitch'?'Video Producer':'Instagram and choose Create'}, sign in, and verify the active username yourself.</p>
      <div className="network-fields">
        <label>Platform username<input disabled={busy} maxLength={30} value={username} onChange={e=>{setUsername(e.target.value);setOpened(false);}} placeholder="@username"/></label>
        <label>Account label<input disabled={busy} value={name} maxLength={80} placeholder="Optional" onChange={e=>setName(e.target.value)}/></label>
      </div>
      {opened&&<p>Only verify if you saw @{username.replace(/^@/,'')} signed in. This saves your confirmation and does not check browser data.</p>}
    {error&&<p role="alert">{error}</p>}
    <div className="network-actions">
      <button className="primary-button" disabled={busy||!username.trim()} onClick={()=>void act(opened?'save':'signin')}>
        {busy?'Waiting…':opened?'Verify account':'Open '+platforms[provider]}</button>
      <button className="text-button" disabled={busy} onClick={cancel}>Cancel</button>
    </div>
  </div>;
}
function ManualInstagramName({account,port,refresh}:{account:Account;port:number;refresh:Refresh}){
  const [editing,edit]=useState(false),[name,setName]=useState(''),[confirmed,confirm]=useState(false);
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const username=name.trim().replace(/^@/,'');
  const valid=/^[a-zA-Z0-9_.]{1,30}$/.test(username)&&username!==account.username;
  async function save(){
    if(busy||!valid||!confirmed)return;
    setBusy(true);setError('');
    try{
      await request(port,'/accounts/'+account.id+'/instagram/username','POST',{
        group_id:account.group_id,previous:account.username,username,verified:true
      });
      edit(false);await refresh();
    }catch(e){setError(String(e));}finally{setBusy(false);}
  }
  if(!editing)return <button className="text-button" onClick={()=>{
    setError('');setName(account.username||'');confirm(false);edit(true);
  }}>Update username</button>;
  return <form className="manual-rename" onSubmit={e=>{e.preventDefault();void save();}}>
    <label>New Instagram username<input autoFocus value={name} disabled={busy} maxLength={31}
      autoCapitalize="none" spellCheck={false} onChange={e=>{setName(e.target.value);confirm(false);setError('');}}/></label>
    <p>Check the signed-in account in {account.browser}. This updates the manual destination only. To switch accounts, add another account.</p>
    {valid&&<label className="network-actions"><input type="checkbox" checked={confirmed} disabled={busy}
      onChange={e=>confirm(e.target.checked)}/>I verified that @{account.username} is now @{username}.</label>}
    {!!username&&username!==account.username&&!valid&&<p role="alert">Use up to 30 letters, numbers, periods or underscores.</p>}
    {error&&<p role="alert">{error}</p>}
    <div className="network-actions">
      <button type="submit" className="primary-button" disabled={busy||!valid||!confirmed}>Save username</button>
      <button type="button" className="text-button" disabled={busy} onClick={()=>edit(false)}>Cancel</button>
    </div>
  </form>;
}

const loginNames={unified:'Unified Login',instagram:'Instagram Login',facebook:'Facebook Login'};
type Login=keyof typeof loginNames;
const stamp=(time?:number|null)=>time?new Date(time*1000).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'}):'—';

function InstagramSetup({account:a,port,refresh}:{account:Account;port:number;refresh:Refresh}){
  const [busy,setBusy]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState('');
  const [method,setMethod]=useState<Login>(a.ig_method||'unified');
  const [setup,setSetup]=useState(!a.ig_id);
  const connected=a.ig_status==='connected';
  const expired=a.ig_status==='expired';
  const base='/accounts/'+a.id+'/instagram';
  async function run(action:'keychain'|'manual'|'check'|'automatic'|'disconnect'){
    const linking=action==='keychain'||action==='manual';
    setBusy(action);setNotice('');setError('');
    try{
      const result=await request<{username?:string}>(port,base+(linking?'':'/'+action),'POST',
        linking?{source:action,method}:action==='automatic'?{enabled:!a.ig_auto}:undefined);
      await refresh();
      if(linking)setSetup(false);
      if(action==='disconnect')setSetup(true);
      if(result.username)setNotice('Verified @'+result.username+'.');
    }catch(e){setError(String(e));await refresh();}finally{setBusy('');}
  }
  return <section className="ig-connection" aria-label={'Instagram @'+a.username}>
    <div className="network-line">
      <div><strong className={connected?'ig-linked':''}>{connected?'Connected':expired?'Expired':'Disconnected'}</strong>
        <span> · {a.ig_method?loginNames[a.ig_method]:'Manual'} · {a.browser}</span></div>
      {a.ig_id&&<small>Instagram ID {a.ig_id}</small>}
    </div>
    {a.ig_id&&<div className="ig-dates">
      <div>Last checked<strong>{stamp(a.ig_checked)}</strong></div>
      <div>Token expires<strong>{a.ig_expires_at?stamp(a.ig_expires_at):'Not reported by Meta'}</strong></div>
      <div>Last upload<strong>{a.ig_uploaded_at?stamp(a.ig_uploaded_at):'No uploads yet'}</strong></div>
    </div>}
    {connected&&a.ig_method!=='instagram'&&<label className="ig-auto">
      <input type="checkbox" checked={!!a.ig_auto} disabled={!!busy} onChange={()=>void run('automatic')}/>
      Automatic upload for review
    </label>}
    {connected&&<small>{a.ig_method==='instagram'?'Use Upload, then provide a matching public MP4 link in Social. Unified Login accepts files from this Mac.':
        a.ig_auto?'Select this account when adding a source. New clips go to review for 24 hours.':'Choose clips in Upload to send for 24-hour review.'} Publishing always requires confirmation.</small>}
    {expired&&<p role="alert">Reconnect the original account to resume transfers.</p>}
    {connected&&a.ig_renew_failed&&<p role="alert">Automatic renewal failed. Reconnect with a valid long-lived Instagram token.</p>}
    {setup&&<div className="ig-setup">
      <label>Login method <select value={method} disabled={!!busy||!!a.ig_method&&a.ig_status!=='disconnected'} onChange={e=>setMethod(e.target.value as Login)}>
        {Object.entries(loginNames).map(([id,name])=><option value={id} key={id}>{name}</option>)}
      </select></label>
      <small>{method==='unified'?'Use your business portfolio token. No Facebook Page required.':method==='instagram'?'Use an Instagram user token. Reels need a hosted MP4.':'Use a Facebook user token with a linked Page.'} Secure entry opens a hidden Mac prompt.</small>
      <div className="network-actions">
        <button className="primary-button" disabled={!!busy} onClick={()=>void run('keychain')}>{busy==='keychain'?'Checking…':(a.ig_id?'Reconnect':'Connect')+' from Keychain'}</button>
        <button className="text-button" disabled={!!busy} onClick={()=>void run('manual')}>Enter securely…</button>
      </div>
    </div>}
    {a.ig_id&&<div className="network-actions">
      {connected&&<button className="secondary-button" disabled={!!busy} onClick={()=>void run('check')}>{busy==='check'?'Checking…':'Test connection'}</button>}
      <button className="text-button" disabled={!!busy} onClick={()=>setSetup(!setup)}>{setup?'Close setup':'Reconnect'}</button>
      {(connected||expired)&&<button className="text-button" disabled={!!busy} onClick={()=>void run('disconnect')}>Disconnect</button>}
    </div>}
    {error&&<p role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
  </section>;
}

function Receipt({row,port,refresh}:{row:Delivery;port:number;refresh:()=>Promise<void>}){
  const [message,setMessage]=useState(''),[busy,setBusy]=useState(false);
  const done=['verified','confirmed'].includes(row.state);
  const [counts,setCounts]=useState<Record<string,string>>({});
  const fields=row.channel?['views','likes','comments']:['views','likes','comments','shares','retention','watch_seconds','subscribers'];
  const metricNames:Record<string,string>={retention:'Watched %',watch_seconds:'Avg watch (s)',subscribers:'Subscribers gained'};
  const problem=['failed','uncertain','paused','ig_expired'].includes(row.state);
  const base='/'+row.id+'/'+row.account;
  async function action(path:string){
    setBusy(true);setMessage('');
    try {
      if(path==='finder')await invoke('open_in_finder',{path:row.path});
      else if(path==='counts'){
        const body=Object.fromEntries(Object.entries(counts).filter(([,v])=>v!=='').map(([k,v])=>[k,Number(v)]));
        await request(port,base+'/metrics','POST',{...row.metrics,...body});setCounts({});await refresh();
      }else {await request(port,path,'POST');await refresh();}
    }catch(e){setMessage(String(e));}
    finally{setBusy(false);}
  }
  return <article className="delivery">
    <div className="network-line">
      <PlatformIcon provider={row.provider}/>
      <div className="network-title"><strong>{row.posts.title||row.posts.caption?.split('\n')[0]}</strong>
        <small>{platforms[row.provider]} · {row.name}{row.username?' · @'+row.username:''}{row.remote?' · '+row.remote:''}</small></div>
      <span className={'delivery-state '+(done?'success':problem||row.state==='blocked'?'warning':'')}>{row.metrics_error?'Check needed':row.posted?'Posted':row.ig_owner&&done?'Check post':row.scheduled&&row.scheduled*1000>Date.now()&&['queued','ig_queued'].includes(row.state)?'Scheduled · '+new Date(row.scheduled*1000).toLocaleString():labels[row.state]}</span>
    </div>
    <p>{row.metrics_error?'Unable to check the current post. Any counts shown are from a previous check.':row.posted?'Posting confirmed.':row.detail||(!row.channel?'Check the active account before uploading. Only confirm a permanent, playable copy.':'')}</p>
    {row.state==='ig_url'&&<button className="secondary-button" disabled={busy} onClick={()=>void action(base+'/instagram-url')}>Verify hosted MP4…</button>}
    {row.ig_permalink&&<div className="post-field"><p>{row.ig_permalink}</p><button className="text-button" onClick={()=>void navigator.clipboard.writeText(row.ig_permalink!).then(()=>setMessage('Link copied.')).catch(()=>setMessage('Select the link to copy it.'))}>Copy Reel link</button></div>}
    {row.state==='ig_ready'&&row.path&&<div className="ig-review">
      <ClipPlayer key={row.path} path={row.path} title={'Review Reel for @'+row.username} duration={0}
        src={'http://127.0.0.1:'+port+'/editor/'+row.id+'/final?v='+encodeURIComponent(row.path.split('/').pop()||'')}/>
      <div><strong>@{row.username}</strong><p>{row.posts.caption}</p></div>
    </div>}
    {row.state==='ig_ready'&&!!row.ig_expires&&<p>Review the MP4 and caption here before {new Date(row.ig_expires*1000).toLocaleString()}.</p>}
    <div className="network-actions">
      {!!row.active&&<button disabled={busy} className="secondary-button" onClick={()=>void action(row.channel&&row.remote?base+'/review':'/accounts/'+row.account+'/open')}>{row.channel&&row.remote?'Review in Studio':'Open '+platforms[row.provider]}</button>}
      {row.state==='ig_ready'&&!!row.path&&!!row.active&&<button disabled={busy} className="secondary-button" onClick={()=>void action(base+'/publish-instagram')}>Publish Reel…</button>}
      {row.path&&<button className="text-button" disabled={busy} onClick={()=>void action('finder')}>Show in Finder</button>}
      {problem&&!!row.active&&<button disabled={busy} className="text-button" onClick={()=>void action(base+'/retry')}>{row.state==='ig_expired'?'Upload again…':row.remote||row.ig_container?'Check processing':'Retry'}</button>}
      {!row.ig_owner&&(!row.group_id||(!row.channel&&!!row.active))&&(row.state==='manual'||problem)&&<button className="text-button" disabled={busy} onClick={()=>void action(base+'/confirm')}>Verify saved copy</button>}
    </div>
    {done&&<div className="post-metrics">
      <strong>{row.channel?'YouTube performance':'Manual tracking'}</strong>
      <div className="metric-values">{fields.map(k=><div key={k}><small>{metricNames[k]||k}</small><strong>{row.metrics[k]?.toLocaleString()??'—'}</strong></div>)}</div>
      <small>{row.sampled?'Last measured '+new Date(row.sampled*1000).toLocaleString():'No measurements yet'} · — unavailable</small>
      {row.channel?<><small>Public videos are checked every two days.{row.checked?' Last check '+new Date(row.checked*1000).toLocaleString():''}</small>
        {!!row.active&&<button className="text-button" disabled={busy} onClick={()=>void action(base+'/refresh')}>Check YouTube now</button>}</>:
        !!row.active&&(row.posted?<form className="manual-counts" onSubmit={e=>{e.preventDefault();void action('counts');}}>
          {fields.map(k=><label key={k}>{metricNames[k]||k}<input type="number" max={k==='retention'?100:undefined} min="0" step="1" placeholder={String(row.metrics[k]??'—')} value={counts[k]??''} onChange={e=>setCounts({...counts,[k]:e.target.value})}/></label>)}
          <button className="secondary-button" disabled={busy||!Object.values(counts).some(Boolean)}>Save counts</button>
        </form>:<button className="text-button" disabled={busy} onClick={()=>void action(base+'/posted')}>Confirm I posted this</button>)}
      {row.metrics_error&&<p role="alert">{row.metrics_error}</p>}
    </div>}
    <details><summary>Post details</summary>
      {Object.entries(row.posts).map(([field,text])=><div className="post-field" key={field}>
        <div className="network-line"><strong>{field}</strong><button className="text-button" onClick={()=>void navigator.clipboard.writeText(text).then(()=>setMessage('Copied '+field+'.')).catch(()=>setMessage('Select the text to copy it.'))}>Copy {field}</button></div>
        <p>{text}</p>
      </div>)}
    </details>
    {row.path&&!!row.cleanup&&row.export_state==='ready'&&<button className="text-button" disabled={busy} onClick={()=>void action('/'+row.id+'/keep')}>Keep local copy</button>}
    {row.rating!=null&&<small>Your rating · {row.rating}/10</small>}
    <small>{row.storage||(row.state==='blocked'?'Local copy kept.':row.cleanup?'Local files stay until every post is confirmed and you rate the clip.':'Local copy kept.')}</small>
    {message&&<p role="status">{message}</p>}
  </article>;
}


export default function Social({port,root,onCreate}:{port:number;root:string;onCreate:()=>void}){
  const [research,setResearch]=useState(false);
  const [directory,setDirectory]=useState<Directory>();
  const [groups,setGroups]=useState<Group[]>([]),[rows,setRows]=useState<Delivery[]>([]);
  const [selected,setSelected]=useState(''),[mode,setMode]=useState(''),[uploads,setUploads]=useState(false);
  const [provider,setProvider]=useState<Provider>(),[removing,setRemoving]=useState('');
  const [reconnect,setReconnect]=useState<Account>();
  const [error,setError]=useState(''),[connection,setConnection]=useState('');
  const [filter,setFilter]=useState(''),[limit,setLimit]=useState(12);
  async function refresh(){
    try{
      const [g,d,r]=await Promise.all([request<Group[]>(port,'/groups'),request<Directory>(port,'/accounts'),request<Delivery[]>(port,'')]);
      setGroups(g);setDirectory(d);setRows(r);setConnection('');
    }catch{setConnection('Cannot reach Social. Check the local engine in Settings. Retrying…');}
  }
  useEffect(()=>{
    void refresh();const timer=setInterval(refresh,6000);return ()=>clearInterval(timer);
  },[port]);
  async function changed(){
    window.dispatchEvent(new Event('social-change'));await refresh();
  }
  function reset(next=''){
    setMode(next);setProvider(undefined);setReconnect(undefined);setError('');setRemoving('');setFilter('');setLimit(12);
  }
  const group=groups.find(g=>g.id===selected)??groups.find(g=>!g.archived)??groups[0];
  const members=directory?.accounts.filter(a=>a.group_id===group?.id)??[];
  const legacy=directory?.accounts.filter(a=>!a.group_id)??[];
  const history=rows.filter(r=>r.group_id===(group?.id??null));
  async function action(path:string,method='POST'){
    try{if(group)setSelected(group.id);await request(port,path,method);await changed();reset();}catch(e){setError(String(e));}
  }
  const shared=group&&{group,port,cancel:()=>reset(),refresh:changed};
  const account=(a:Account)=><div className="network-line saved-account" key={a.id}>
    <PlatformIcon provider={a.provider}/>
    <div className="network-title"><strong>{a.name}</strong>
      <small>{platforms[a.provider]} · {a.channel|| (a.username?'@'+a.username:a.browser)}</small>
      <small>{a.channel?'Private upload':a.ig_id?'Review before publishing':a.username?'Confirmed by you · Manual upload':'Manual upload'}</small>
    </div>
    {removing===a.id?<><button className="secondary-button" onClick={()=>void action('/accounts/'+a.id,'DELETE')}>Confirm removal</button>
      <button className="text-button" onClick={()=>setRemoving('')}>Cancel</button></>:<>
      <button className="secondary-button" onClick={()=>void action('/accounts/'+a.id+'/open')}>Open</button>
      {a.channel&&a.group_id&&!group?.archived&&!group?.problem&&<ChannelCheck account={a} port={port} refresh={changed} reconnect={()=>{setReconnect(a);setProvider('youtube');}}/>}
      {a.provider==='instagram'&&a.group_id&&a.username&&!a.ig_id&&!group?.archived&&!group?.problem&&
        <ManualInstagramName key={a.username} account={a} port={port} refresh={changed}/>}
      <button className="text-button" onClick={()=>setRemoving(a.id)}>Remove</button></>}
    {a.provider==='instagram'&&a.group_id&&a.username&&!group?.archived&&!group?.problem&&<InstagramSetup account={a} port={port} refresh={changed}/>}
  </div>;
  const filtered=history.filter(r=>!filter||filter===r.account);
  return <div className="social-hub">
    <div className="network-line group-heading">
      <div className="source-tabs">
        <button className={!research&&!uploads?'selected':''} onClick={()=>{setResearch(false);setUploads(false);reset();}}>Groups</button>
        <button className={!research&&uploads?'selected':''} onClick={()=>{setResearch(false);setUploads(true);reset();}}>Uploads & performance</button>
        <button className={research?'selected':''} onClick={()=>{reset();setResearch(true);}}>Research</button>
      </div>
      {!research&&mode!=='new'&&!!groups.length&&<button className="primary-button" onClick={()=>{setResearch(false);setUploads(false);reset('new');}}>+ Create group</button>}
    </div>
    {(error||connection)&&<p role="alert">{error||connection}</p>}
    {research?<Research port={port} root={root} groups={groups}/>:<>
    {mode==='new'?<section className="panel networks"><GroupForm port={port} cancel={()=>reset()} saved={async id=>{await changed();setSelected(id);reset('profile');}}/></section>:
    !directory?<p>Loading groups…</p>:<div className={group?'brand-grid':''}>
      {!!group&&<aside className="panel group-list" aria-label="Content groups">
        {groups.map(g=><button key={g.id} className={g.id===group.id?'picked':''} aria-pressed={g.id===group.id} onClick={()=>{setSelected(g.id);reset();}}>
          <strong>{g.name}</strong>
          <small>{g.archived?'Archived':g.profile?.label||'Connect a profile'}</small>
        </button>)}
      </aside>}
      {uploads?<section className="panel deliveries">
        <div className="network-line delivery-heading"><h3>{group?.name||'Ungrouped'} uploads</h3>
          {!!history.length&&<select aria-label="Filter uploads by account" value={filter} onChange={e=>{setFilter(e.target.value);setLimit(12);}}>
            <option value="">All accounts</option>
            {[...new Map(history.map(r=>[r.account,r])).values()].map(a=><option key={a.account} value={a.account}>{platforms[a.provider]} · {a.name}{a.active?'':' (removed)'}</option>)}
          </select>}
        </div>
        {filtered.slice(0,limit).map(row=><Receipt key={row.id+row.account} row={row} port={port} refresh={refresh}/>)}
        {filtered.length>limit&&<button className="text-button" onClick={()=>setLimit(limit+12)}>Show more</button>}
        {!filtered.length&&<div className="delivery-empty"><Icon name="social" size={28}/><h4>No uploads yet</h4>
          <p>In Create, choose a source and a group, then turn on Upload after rendering.</p></div>}
      </section>:group&&shared?<section className="panel networks" key={group.id}>
        {mode==='edit'?<GroupForm group={group} port={port} cancel={()=>reset()} saved={async()=>{await changed();reset();}}/>:
         mode==='profile'?<BrowserWizard {...shared}/>:provider==='youtube'?<YouTubeConnection {...shared} account={reconnect} directory={directory}/>:provider?<ConnectAccount {...shared} provider={provider}/>:<>
          <div className="network-line">
            <div className="network-title"><h3>{group.name}</h3><p>{group.description}</p></div>
            <button className="text-button" onClick={()=>reset('edit')}>Edit group</button>
          </div>
          <div className="brand-profile">
            <div className="network-title"><strong>{group.profile?.label||'No browser connected'}</strong>
              <small>Groups / {group.folder}</small></div>
            {!group.archived&&<button className={group.profile?'secondary-button':'primary-button'} onClick={()=>reset('profile')}>{group.problem?'Repair profile':group.profile?'Manage profile':'Connect browser profile'}</button>}
          </div>
          {group.problem&&<p role="alert">{group.problem}</p>}
          {!!group.archived&&<p>Archived. Restore this group before using its accounts.</p>}
          {!group.archived&&group.profile&&!group.problem&&<>
            <div className="network-line"><h3>Accounts</h3>{!!members.length&&<button className="text-button" onClick={()=>reset(mode==='add'?'':'add')}>{mode==='add'?'Cancel':'Add another account'}</button>}</div>
            {(!members.length||mode==='add')&&<div className="connect-platforms">
              {(Object.keys(platforms) as Provider[]).map(p=><button className="secondary-button" key={p} onClick={()=>setProvider(p)}><PlatformIcon provider={p}/>Connect {platforms[p]}</button>)}
            </div>}
          </>}
          {members.map(account)}
          {!!members.length&&!group.archived&&<div className="network-actions brand-start"><button className="primary-button" onClick={()=>{window.dispatchEvent(new CustomEvent('group-source',{detail:group.id}));onCreate();}}>Add source <Icon name="arrow"/></button><button className="text-button" onClick={()=>{reset();setUploads(true);}}>Review uploads ({history.length})</button></div>}
          <div className="network-actions group-management">
            <button className="text-button" onClick={()=>void action('/groups/'+group.id+'/archive?archived='+!group.archived)}>{group.archived?'Restore group':'Archive group'}</button>
            {mode==='delete'?<><p>Disconnect accounts and delete this group? Files and upload receipts stay on this Mac.</p>
              <button className="secondary-button" onClick={()=>void action('/groups/'+group.id,'DELETE')}>Confirm deletion</button>
              <button className="text-button" onClick={()=>reset()}>Cancel</button></>:<button className="text-button" onClick={()=>reset('delete')}>Delete group</button>}
          </div>
        </>}
      </section>:<section className="panel networks brand-intro">
        <div className="brand-marks">{(Object.keys(platforms) as Provider[]).map(p=><PlatformIcon key={p} provider={p}/>)}</div>
        <h3>One group for each brand</h3>
        <p>Keep browser profiles, accounts and clip folders separate. Start with a name like Gaming or Podcast.</p>
        <button className="primary-button" onClick={()=>reset('new')}>Create group</button>
      </section>}
    </div>}
    {!!legacy.length&&!uploads&&<details className="panel networks"><summary>Existing accounts without a group</summary><p>Remove an account here before connecting it to a group.</p>{legacy.map(account)}</details>}
    {uploads&&rows.some(r=>r.group_id&&!groups.some(g=>g.id===r.group_id)||(!r.group_id&&group))&&
      <details className="panel networks"><summary>Previous uploads</summary>{rows.filter(r=>r.group_id?!groups.some(g=>g.id===r.group_id):!!group).map(r=><div key={r.id+r.account}><small>{r.group_id?'Deleted group · '+r.group_id:'Ungrouped'}</small><Receipt row={r} port={port} refresh={refresh}/></div>)}</details>}
    </>}
  </div>;
}
