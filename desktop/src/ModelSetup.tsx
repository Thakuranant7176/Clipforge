import CreatorBrowser from './CreatorBrowser';
import {useEffect, useState} from 'react';
import {Icon} from './StudioIcons';

type Key='small'|'large';
type Setup={
  choices:{key:Key;name:string;bytes:number}[];selected:Key|null;recommended:Key;
  busy:boolean;loading:boolean;ready:boolean;error:string;step:string;target:Key|null;total:number;done:number;
};

export function useSetup(port?:number){
  const [info,setInfo]=useState<Setup>();
  const [offline,setOffline]=useState(false);
  const [sending,setSending]=useState(false);
  const [error,setError]=useState('');
  const url='http://127.0.0.1:'+port+'/setup';
  useEffect(()=>{
    if(!port||sending)return;
    let stopped=false, failures=0;
    let timer:number;
    async function check(){
      let delay=1200;
      try{
        const res=await fetch(url,{signal:AbortSignal.timeout(8000)});
        if(!res.ok)throw Error();
        const next:Setup=await res.json();
        if(stopped)return;
        failures=0;setOffline(false);setInfo(next);
        if(next.ready)delay=8000;
      }catch{
        if(!stopped&&++failures>=12)setOffline(true);
      }finally{
        if(!stopped)timer=window.setTimeout(check,delay);
      }
    }
    void check();
    return ()=>{stopped=true;window.clearTimeout(timer);};
  },[url,sending,port]);
  async function select(key:Key){
    setSending(true);setError('');
    try{
      const res=await fetch(url+'/select',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({key})});
      const data=await res.json();
      if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:'Could not change models.');
      setInfo(data);
    }catch(e){setError(String(e));}finally{setSending(false);}
  }
  return {info,select,error,sending,offline,ready:!!info?.ready&&!offline};
}

export default function ModelSetup({setup,retry}:{setup:ReturnType<typeof useSetup>;retry:()=>void}){
  const {info,select,sending,error,offline}=setup;
  const [choice,setChoice]=useState<Key>();
  const [savingBrowser,setSavingBrowser]=useState(false);
  if(offline)return <section className="panel model-setup"><h3>Couldn’t start the local engine</h3><p>Your clips folder is still available in Finder.</p><button className="secondary-button" onClick={retry}>Try again</button></section>;
  if(!info||info.loading||info.busy){
    const pct=info?.total?Math.min(100,Math.round(info.done/info.total*100)):null;
    return <section className="panel model-setup" role="status">
      <h3>{info?.step||(info?.loading?'Loading your model…':'Starting ClipForge…')}</h3>
      <progress aria-label="Model setup" max={100} value={pct??undefined}/>
      {info?.busy&&<p>{pct!==null?pct+'% · ':''}Keep ClipForge open while setup finishes.</p>}
    </section>;
  }
  const key=choice||(info.error&&info.target)||info.selected||info.recommended;
  const selected=info.choices.find(c=>c.key===key)!;
  const current=info.ready&&key===info.selected;
  return <section className="model-setup panel">
    <h3>{info.ready?'Startup model':'Set up ClipForge'}</h3>
    <p>Choose the model ClipForge loads at startup. Customize each processing mode in Models.</p>
    <div className="model-options" role="radiogroup" aria-label="Highlight model">
      {info.choices.map(c=><label key={c.key} className={key===c.key?'chosen':''}>
        <input type="radio" name="model" checked={key===c.key} onChange={()=>setChoice(c.key)} disabled={sending}/>
        <span><strong>{c.name.replace('-',' ')}</strong>
          <small>{c.key==='small'?'Uses less memory':'For Macs with 16 GB or more'}</small>
          <small>{c.bytes?((c.bytes/1e9).toFixed(2)+' GB download'):'Installed'}</small>
        </span>
        {c.key===info.recommended&&<span className="model-tag">Recommended</span>}
      </label>)}
    </div>
    {!info.ready&&<CreatorBrowser inline onSaving={setSavingBrowser}/>}
    {(error||info.error)&&<p role="alert">{error||info.error}</p>}
    <div className="button-row">
      {current?<span className="current-model">Selected at startup</span>:<button className="primary-button" disabled={sending||savingBrowser} onClick={()=>void select(selected.key)}><Icon name={selected.bytes?'export':'spark'}/>{sending?'Preparing…':selected.bytes?'Download & start':'Use this model'}</button>}
      {!!selected.bytes&&<span className="hint">Includes Whisper Small. Other models download on first use.</span>}
    </div>
  </section>;
}
