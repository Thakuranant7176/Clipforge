import {useEffect,useState} from 'react';

type Profile={bytes:number;device:string;ram:number;eligible:boolean;measured:{compatible?:boolean;recorded_compatible?:boolean;rate?:number;error?:string};busy:boolean;error:string};

export default function ExpertSettings({port}:{port:number}){
 const url='http://127.0.0.1:'+port+'/setup/expert';
 const [profile,setProfile]=useState<Profile>();
 const [error,setError]=useState('');
 const [checking,setChecking]=useState(false);
 useEffect(()=>{
   let stale=false;
   async function refresh(){
     try{
       const r=await fetch(url);
       if(!r.ok)throw Error();
       const info=await r.json();
       if(!stale){setProfile(info);if(!info.busy)setChecking(false);}
     }catch{if(!stale)setError('Model status is unavailable.');}
   }
   void refresh();
   const timer=setInterval(refresh,checking?3000:20000);
   return ()=>{stale=true;clearInterval(timer);};
 },[url,checking]);
 async function check(){
   setError('');
   try{
     const response=await fetch(url,{method:'POST'});
     if(!response.ok)throw Error((await response.json()).detail);
     setChecking(true);
   }catch(e){setError(String(e));}
 }
 if(!profile?.eligible)return null;
 const {rate,compatible,recorded_compatible:recorded}=profile.measured;
 return <div className="expert-settings">
   <h3>Optional 35B reasoning model</h3>
   <p>{profile.device} · {Math.round(profile.ram/2**30)} GB. Test 35B on this Mac’s SSD for recorded videos. Choose by source in Settings → Models to use it automatically.</p>
   {(compatible!==undefined||recorded!==undefined)&&<p role="status">
    {compatible?'Available for manual selection.':recorded?'Ready for recorded videos. Live streams keep a faster model.':profile.measured.error||'35B unavailable on this Mac.'}
    {rate!=null&&' Measured '+rate.toFixed(2)+' tokens/s.'}
   </p>}
   <button className="secondary-button" disabled={checking||profile.busy} onClick={()=>void check()}>
     {checking?'Checking…':profile.bytes?'Download '+(profile.bytes/1e9).toFixed(1)+' GB and test':'Test on this Mac'}
   </button>
   {error&&<p role="alert">{error}</p>}
 </div>;
}
