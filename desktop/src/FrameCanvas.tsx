import {useEffect,useRef,useState,type RefObject} from 'react';
import './FrameCanvas.css';

type Props={base:string;id:string;edit:any;position:number;video:RefObject<HTMLVideoElement|null>};
type Rect=[number,number,number,number];
type Layout={width:number;height:number;panels:{source:Rect;target:Rect;fit?:boolean}[]};

// Fetch small crop rectangles only. A retained video already loaded by the editor
// supplies the pixels. This never captures the desktop or other browser tabs.
export function FrameCanvas({base,id,edit,position,video}:Props){
  const canvas=useRef<HTMLCanvasElement>(null);
  const [size,setSize]=useState<[number,number]>([0,0]);
  const [geometry,setGeometry]=useState<Layout|null>(null);
  const [error,setError]=useState('');
  useEffect(()=>{
    const v=video.current;
    if(!v)return;
    const update=()=>setSize([v.videoWidth,v.videoHeight]);
    update();
    v.addEventListener('resize',update);
    v.addEventListener('loadedmetadata',update);
    return ()=>{v.removeEventListener('resize',update);v.removeEventListener('loadedmetadata',update);};
  },[video,id]);

  // Caption and audio settings do not change crop geometry. Only tracked shots
  // need to request updated coordinates while the source is playing.
  const request=JSON.stringify({edit:{layout:edit.layout,resolution:edit.resolution,facecam:edit.facecam,
    gameplay:edit.gameplay,split_ratio:edit.split_ratio,camera:edit.camera,max_upscale:edit.max_upscale,
    zooms:edit.zooms,focus_overrides:edit.focus_overrides},position:edit.layout==='follow'?position:0,
    width:size[0],height:size[1]});
  useEffect(()=>{
    if(!size[0]||!size[1])return;
    const controller=new AbortController();
    const frame=requestAnimationFrame(async()=>{
      try{
        const response=await fetch(base+'/editor/'+id+'/framing',{method:'POST',headers:{'Content-Type':'application/json'},
          body:request,signal:controller.signal});
        const layout=await response.json();
        if(controller.signal.aborted)return;
        if(!response.ok)throw Error(typeof layout.detail==='string'?layout.detail:'Check the crop coordinates and layout.');
        setGeometry(layout);setError('');
      }catch(e){if(!controller.signal.aborted){setError(String(e));setGeometry(null);}}
    });
    return ()=>{cancelAnimationFrame(frame);controller.abort();};
  },[base,id,request,size]);

  useEffect(()=>{
    const v=video.current,screen=canvas.current;
    if(!v||!screen||!geometry)return;
    const {width,height,panels}=geometry;
    const ratio=Math.min(1,850/Math.max(width,height));
    screen.width=Math.round(width*ratio);
    screen.height=Math.round(height*ratio);
    const ctx=screen.getContext('2d');
    if(!ctx)return;
    const draw=()=>{
      if(v.readyState<2||v.seeking)return;
      ctx.setTransform(screen.width/width,0,0,screen.height/height,0,0);
      ctx.fillStyle='#121212';ctx.fillRect(0,0,width,height);
      for(const {source,target,fit} of panels){
        if(fit){
          ctx.save();ctx.filter='blur(15px) brightness(55%)';ctx.drawImage(v,...source,-30,-30,width+60,height+60);ctx.restore();
        }
        ctx.drawImage(v,...source,...target);
      }
    };
    draw();
    const events=['loadeddata','seeked','timeupdate','pause'];
    for(const event of events)v.addEventListener(event,draw);
    return ()=>{for(const event of events)v.removeEventListener(event,draw);};
  },[video,geometry]);
  return <><canvas className="frame-canvas" ref={canvas} aria-label="Framing at current source position"/>
    {error&&<span role="alert" className="frame-error">{error}</span>}</>;
}

type Camera={zoom:number;x:number;y:number};
const initial:Camera={zoom:1,x:.5,y:.33};
export function CameraControls({adjust,...props}:Props&{adjust:(k:string,value:unknown)=>void}){
  const {edit}=props;
  const camera:Camera=edit.camera??initial;
  const ratio=edit.resolution==='source'?16/9:edit.resolution.split('x').map(Number).reduce((x:number,y:number)=>x/y);
  const slider=(key:keyof Camera,label:string,base:number)=>
    <label>{label} · {Math.round(camera[key]*100)}%
      <input type="range" min={base} max={base+1} step={.01} value={camera[key]}
        onChange={event=>adjust('camera',{...camera,[key]:event.currentTarget.valueAsNumber})}/>
    </label>;
  return <div className="camera-controls">
    <div className="camera-screen" style={{aspectRatio:String(ratio),maxWidth:Math.min(440,400*ratio)}}>
      <FrameCanvas {...props}/>
    </div>
    <div>
      <strong>Facecam framing</strong>
      <p>Scrub the source to check the composition. Zoom in to make room to pan inside the camera crop.</p>
      {slider('zoom','Zoom',1)}
      {slider('x','Horizontal position',0)}
      {slider('y','Vertical position',0)}
      {edit.layout!=='reaction'&&<label>Camera height · {Math.round(edit.split_ratio*100)}%
        <input type="range" min={.2} max={.6} step={.01} value={edit.split_ratio}
          onChange={event=>adjust('split_ratio',event.currentTarget.valueAsNumber)}/>
      </label>}
      <button className="text-button" onClick={()=>adjust('camera',initial)}>Reset zoom and position</button>
      <p>Changes apply to camera shots. Render a preview to check transitions and effects.</p>
    </div>
  </div>;
}
