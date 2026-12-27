"""Non-destructive FFmpeg rendering from validated edit decisions."""
import hashlib,json,shutil,subprocess,time,signal,threading
render_lock=threading.Lock()
ENGINE_VERSION='2.5.0'
from panel_geometry import cover,split_panels
from export_checks import EncodingError,overlap,source_rate,inspect
from pathlib import Path
from caption_track import prepare_fonts
from editing import Crop,EditDecision,validate_plan,remap_words,subtitle_text
import live_capture as live

def remap_layout(record,intervals,fps,overrides=None):
 """Map source-relative crops onto retained frames, including trims and user cuts."""
 timeline=record['auto_framing']['timeline']
 first=record['start']
 elapsed=0.
 result=[]
 def append(a,b,run):
  i,j=round(a*fps),round(b*fps)
  if j<=i:return
  if result and result[-1]['end_frame']!=i:raise ValueError('Non-contiguous tracking data. Choose Fit or Main view.')
  result.append(dict(run,start_frame=i,end_frame=j,start=i/fps,end=j/fps))
 for left,right in intervals:
  cursor=left
  for index,run in enumerate(timeline):
   if overrides and index in overrides:
    selected=overrides[index]
    run=dict(run,crop=selected.model_dump() if selected else None,regions=None,subject=None)
   a=max(left,first+run['start']);b=min(right,first+run['end'])
   if b<=a:continue
   if a>cursor:append(elapsed+cursor-left,elapsed+a-left,{})
   append(elapsed+a-left,elapsed+b-left,run)
   cursor=b
  if right>cursor:append(elapsed+cursor-left,elapsed+right-left,{})
  elapsed+=right-left
 if not result:raise ValueError('Selection is shorter than one frame.')
 return result

def filter_graph(edit,intervals,origin,width,height,has_audio,words,timeline=None,source_size=None,caption_offset=0):
 graph=[];labels=[]
 for i,(a,b) in enumerate(intervals):
  graph.append(f'[0:v]trim=start={a-origin}:end={b-origin},setpts=PTS-STARTPTS[v{i}]')
  labels.append(f'[v{i}]')
  if has_audio:
   graph.append(f'[0:a]aresample=async=1:first_pts=0,atrim=start={a-origin}:end={b-origin},asetpts=PTS-STARTPTS[a{i}]');labels.append(f'[a{i}]')
 graph.append(''.join(labels)+f'concat=n={len(intervals)}:v=1:a={int(has_audio)}[joined]'+('[audio]' if has_audio else ''))
 def crop(r):return f'crop=trunc(iw*{r.width}/2)*2:trunc(ih*{r.height}/2)*2:trunc(iw*{r.x}/2)*2:trunc(ih*{r.y}/2)*2'
 upscale=edit.max_upscale/max([1]+[z.factor for z in edit.zooms])
 def soft_fit(source,label,w,h):
  # Blur fills the panel while the sharp foreground obeys its source pixel limit.
  # Never stretch a small camera crop to fill the whole export.
  graph.extend([f'[{source}]split=2[{label}bg][{label}fg]',
   f'[{label}bg]scale=20:20:flags=area,boxblur=4:2,eq=brightness=-0.16:saturation=0.65,scale={w}:{h}:flags=bilinear[{label}blur]',
   f"[{label}fg]scale=w='min({w},iw*{upscale})':h='min({h},ih*{upscale})':force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos[{label}sharp]",
   f'[{label}blur][{label}sharp]overlay=(W-w)/2:(H-h)/2,setsar=1[{label}]'])
 def fill(source,label,panel):
  x,y,cw,ch=panel['source']
  _,_,w,h=panel['target']
  # Scale both axes by a common factor. Remove at most the rounding excess.
  graph.append(f'[{source}]crop={cw}:{ch}:{x}:{y},scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2:flags=lanczos,crop={w}:{h},setsar=1[{label}]')
 def stack(source,label,face,play):
  if overlap(face,play):
   soft_fit(source,label,width,height);return
  if not source_size:raise ValueError('Source dimensions are required for split framing.')
  camera,gameplay=split_panels(edit,face,play,source_size,width,height)
  graph.append(f'[{source}]split=2[{label}face][{label}game]')
  fill(label+'face',label+'fc',camera)
  fill(label+'game',label+'gp',gameplay)
  graph.append(f'[{label}fc][{label}gp]vstack=inputs=2[{label}]')
 if timeline:
  # Normalize once and partition by integer frame index to avoid per-turn drift.
  graph.append(f'[joined]fps={edit.fps},split={len(timeline)}'+''.join(f'[raw{i}]' for i in range(len(timeline))))
  for i,run in enumerate(timeline):
   graph.append(f"[raw{i}]trim=start_frame={int(run['start_frame'])}:end_frame={int(run['end_frame'])},setpts=PTS-STARTPTS[part{i}]")
   boxes=run.get('regions')
   if boxes:stack(f'part{i}',f'run{i}',Crop.model_validate(boxes['facecam']),Crop.model_validate(boxes['gameplay']))
   elif run.get('crop'):
    region=Crop.model_validate(run['crop'])
    transform=crop(region)
    if i and run.get('subject') is not None:
     prev=timeline[i-1]
     if prev.get('crop') and (prev.get('shot'),prev.get('subject'))==(run.get('shot'),run.get('subject')):
      old=Crop.model_validate(prev['crop'])
      # Ease tracking corrections within one shot. Speaker changes are hard cuts.
      ramp=f'min(1,t/{min(.35,run["end"]-run["start"]):.6f})'
      transform=transform.rsplit(':',2)[0]+f":'trunc(iw*({old.x}+({region.x-old.x})*{ramp})/2)*2':'trunc(ih*({old.y}+({region.y-old.y})*{ramp})/2)*2'"
    graph.append(f'[part{i}]'+transform+f'[focus{i}]')
    soft_fit(f'focus{i}',f'run{i}',width,height)
   else:soft_fit(f'part{i}',f'run{i}',width,height)
  graph.append(''.join(f'[run{i}]' for i in range(len(timeline)))+f'concat=n={len(timeline)}:v=1:a=0,setpts=N/({edit.fps}*TB)[layout]')
 elif edit.layout=='fit':
  soft_fit('joined','layout',width,height)
 elif edit.layout=='split':
  stack('joined','layout',edit.facecam,edit.gameplay)
 elif edit.layout=='reaction' and source_size:
  rect=cover(edit.facecam,source_size,(width,height),edit.camera)
  fill('joined','layout',dict(source=rect,target=[0,0,width,height]))
 else:
  region=edit.facecam if edit.layout=='reaction' else edit.gameplay if edit.layout=='gameplay' else None
  if region:
   graph.append('[joined]'+crop(region)+'[region]');soft_fit('region','layout',width,height)
  else:soft_fit('joined','layout',width,height)
 duration=sum(b-a for a,b in intervals)
 filters=[f'fps={edit.fps}']
 if edit.zooms:
  expression='1';elapsed=0
  for a,b in intervals:
   for z in edit.zooms:
    x=max(a,z.start);y=min(b,z.end)
    if y>x:expression=f'if(between(on/{edit.fps},{elapsed+x-a},{elapsed+y-a}),{z.factor},{expression})'
   elapsed+=b-a
  filters.append(f"zoompan=z='{expression}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={width}x{height}:fps={edit.fps}")
 if edit.edge_fade:
  fade=min(edit.edge_fade,duration/4);filters += [f'fade=t=in:st=0:d={fade}',f'fade=t=out:st={duration-fade}:d={fade}']
 if edit.captions.enabled and words:
  if caption_offset:filters.append(f'setpts=PTS+{caption_offset:.9f}/TB')
  filters.append('ass=captions.ass:fontsdir=fonts')
  if caption_offset:filters.append('setpts=PTS-STARTPTS')
 filters.append('format=yuv420p');graph.append('[layout]'+','.join(filters)+'[video]')
 if has_audio:
  options=edit.audio;effects=[]
  if options.denoise:effects.append('afftdn=nr=10')
  if options.voice_enhance:effects+=['highpass=f=80','equalizer=f=2000:t=q:w=1:g=2']
  if options.gain_db:effects.append(f'volume={options.gain_db}dB')
  if options.normalize:effects.append(f'loudnorm=I={options.target_lufs}:TP={options.peak_limit}:LRA=11')
  effects.append(f'alimiter=limit={10**(options.peak_limit/20)}:level=false:latency=true')
  if options.fade_seconds:
   fade=min(options.fade_seconds,duration/4);effects += [f'afade=t=in:st=0:d={fade}',f'afade=t=out:st={duration-fade}:d={fade}']
  # loudnorm buffers samples and can emit discontinuous final PTS on a trimmed
  # concat input. Preserve every sample and regenerate timestamps at 48 kHz.
  graph.append('[audio]'+','.join(effects)+',aresample=48000,asetpts=N/SR/TB[aout]')
 return ';'.join(graph)

def render(payload,cancel,progress):
 while not render_lock.acquire(timeout=.25):
  if cancel.is_set():raise ValueError('Render cancelled while queued')
 try:
  try:return _render(payload,cancel,progress)
  except EncodingError:
   if cancel.is_set():raise
   # One independent software encode from the original, never from the failed pass.
   return _render(payload,cancel,progress,software=True)
 finally:render_lock.release()

def render_input(record,asset,origin,software):
 # Decode a local master once when its identity and timeline still match the analysis.
 from evidence_cache import source_identity
 from smart_capture import media_info
 source=record.get('source')
 identity=record.get('original_identity')
 if record.get('recording_identity'):
  identity=record['recording_identity']
  source=identity[0]
 if not software and record.get('source_raw') and identity and source:
  try:
   path=Path(source)
   if path.is_absolute() and source_identity(path)==identity:
    duration,streams=media_info(path)
    media=[s for s in streams if s.get('codec_type') in ('video','audio')]
    if (duration+.15>=record['end'] and sum(s['codec_type']=='video' for s in media)==1
        and sum(s['codec_type']=='audio' for s in media)<=1
        and all(abs(float(s.get('start_time',0)))<.045 for s in media)):
     return path,(['-ss',f'{origin:.6f}'] if origin else [])
  except (OSError,ValueError,KeyError,subprocess.SubprocessError):pass
 return asset,[]

def output_dimensions(edit,record,video):
 width,height=(video['width']//2*2,video['height']//2*2) if edit.resolution=='source' else map(int,edit.resolution.split('x'))
 if record.get('output_mode')=='highlights' and edit.layout=='fit' and width*9==height*16:
  # Keep native 16:9 recordings up to the chosen export size. Preserve the
  # whole composition for other aspect ratios, including vertical sources.
  unit=min(width//32,max(1,max(video['width']//32,video['height']//18)))
  width,height=unit*32,unit*18
 return width,height

def _render(payload,cancel,progress,software=False):
 try:return _attempt(payload,cancel,progress,software)
 except MusicError:
  if cancel.is_set():raise
  return _attempt(payload,cancel,progress,software,dry=True)

class MusicError(EncodingError):pass

def _attempt(payload,cancel,progress,software,dry=False):
 from smart_capture import media_info
 import quality_store as store
 record=payload['record'];edit=EditDecision.model_validate(payload['edit']);asset=Path(payload['asset'])
 if not asset.is_file():raise ValueError('Original review footage is missing')
 start,end=payload['start'],payload['end'];intervals=validate_plan(edit,start,end,record)
 duration,streams=media_info(asset);origin=record['source_origin']
 if end>origin+duration+.05:raise ValueError('Selected timestamps exceed the media file')
 video=next(s for s in streams if s['codec_type']=='video');has_audio=any(s['codec_type']=='audio' for s in streams)
 if edit.fps=='source':edit.fps=round(source_rate(video),5)
 if edit.layout=='split' and overlap(edit.facecam,edit.gameplay):
  if not payload.get('automatic'):raise ValueError('The facecam and main frame overlap. Separate the crops or choose Fit.')
  edit.layout='fit';edit.facecam=None
 if payload.get('automatic') and min(video['width'],video['height'])<1080:
  edit.resolution={'1080x1920':'720x1280','1920x1080':'1280x720','1080x1080':'720x720'}.get(edit.resolution,edit.resolution)
 width,height=track_size=output_dimensions(edit,record,video)
 if payload.get('preview'):width,height=(width//2//2*2,height//2//2*2)
 words=remap_words(payload.get('words',record['transcript']),origin,intervals)
 import music_mix
 mix,extra=({'warning':'Music encode failed. Exported the original sound.'},[]) if dry else music_mix.plan(record,edit,intervals,words)
 extension=''
 if extra:
  try:extension=';'+music_mix.graph(mix,edit,has_audio)
  except Exception:
   mix,extra={'warning':'Music planning failed. Using original sound.'},[]
 revision=hashlib.sha256(json.dumps([ENGINE_VERSION,payload,mix],sort_keys=True).encode()).hexdigest()[:16]
 gid=record.get('group_id')
 root=Path(edit.output_folder).expanduser() if edit.output_folder and not gid else asset.parents[2]
 if gid:
  brand=record.get('brand') or {}
  if (gid!=brand.get('id') or root.parent.parent.name!=brand.get('folder')
      or root.parent.parent.parent.name!='Groups' or asset.resolve()!=asset):
   raise ValueError('Content group folder changed. Check your original clip folder.')
  if edit.output_folder and Path(edit.output_folder).expanduser().resolve()!=root:
   raise ValueError('This clip stays in its content group. Clear the custom output folder.')
 if not root.is_absolute():raise ValueError('Choose an absolute output folder')
 if payload.get('preview'):root=asset.parent/'previews'
 root.mkdir(parents=True,exist_ok=True)
 if shutil.disk_usage(root).free<1024**3:raise ValueError('Less than 1 GB free; free space before rendering')
 root=root.resolve()
 output=root/(payload['candidate_id']+'-'+revision+('_preview.mp4' if payload.get('preview') else '_captioned.mp4'))
 work=asset.parent/('edit-'+revision);work.mkdir(exist_ok=True)
 prepare_fonts(work)
 subs=subtitle_text(words,edit.captions,*track_size)
 if gid:subs=subs.replace('[Script Info]','[Script Info]\n; group_id='+gid,1)
 (work/'captions.ass').write_text(subs,encoding='utf-8')
 timeline=remap_layout(record,intervals,edit.fps,edit.focus_overrides) if edit.layout=='follow' else None
 (work/'decision.json').write_text(json.dumps({'group_id':gid,'output_mode':record.get('output_mode','short'),'engine_version':ENGINE_VERSION,'music_mix':mix,'edit':edit.model_dump(),'start':start,'end':end,'intervals':intervals,'framing':timeline,'words':words},indent=2))
 target=work/'rendering.mp4';progress_file=work/'progress.txt'
 master,seek=render_input(record,asset,origin,software)
 # The retained analysis window can be a smaller proxy of a local master.
 # Always convert normalized crops using the pixels actually being decoded.
 decoded=video if master==asset else next(s for s in media_info(master)[1] if s['codec_type']=='video')
 graph=filter_graph(edit,intervals,origin,width,height,has_audio,words,timeline,source_size=(decoded['width'],decoded['height']))
 graph+=extension
 filters=['-filter_complex',graph]
 if len(graph)>65536:
  (work/'graph.txt').write_text(graph)
  filters=['-/filter_complex','graph.txt']
 args=[live.FFMPEG,'-y','-nostdin','-hide_banner','-loglevel','error',*seek,'-i',str(master),*extra,'-filter_complex_threads','3',*filters,'-map','[video]']
 if extra or has_audio:args+=['-map','[mixed]' if extra else '[aout]','-c:a','aac','-b:a','192k','-ar','48000']
 rate=4 if payload.get('preview') else min(36,round(edit.bitrate_mbps*max(1,edit.fps/40)))
 if software:args+=['-c:v','libx264','-preset','fast','-crf','17' if edit.export_preset=='High Quality' else '19','-threads','4']
 else:args+=['-c:v','h264_videotoolbox','-b:v',str(rate)+'M']
 args+=['-movflags','+faststart','-progress',str(progress_file),str(target)]
 expected=sum(b-a for a,b in intervals);started=time.monotonic()
 with (work/'ffmpeg-error.log').open('wb') as errors:
  process=subprocess.Popen(args,cwd=work,stdout=subprocess.DEVNULL,stderr=errors,env=live.ffmpeg_env())
  while process.poll() is None:
   if cancel.wait(.25) or time.monotonic()-started>max(900,expected*4):
    process.send_signal(signal.SIGINT)
    try:process.wait(timeout=8)
    except subprocess.TimeoutExpired:process.kill();process.wait()
    raise ValueError('Render cancelled; original footage preserved' if cancel.is_set() else 'Render timed out; retry or use fewer effects')
   if progress_file.exists():
    rows=[line.split('=',1) for line in progress_file.read_text().splitlines() if '=' in line]
    fields=dict(rows)
    try:progress(float(fields.get('out_time_us',0))/1e6/expected)
    except ValueError:pass
  if process.returncode and extra:raise MusicError('Music mix failed')
  if process.returncode:raise EncodingError('Encoder failed. '+(work/'ffmpeg-error.log').read_text(errors='replace')[-300:])
 try:
  length,outstreams=media_info(target)
  v=next(s for s in outstreams if s['codec_type']=='video')
 except (StopIteration,KeyError,ValueError,subprocess.SubprocessError) as exc:
  raise EncodingError('Cannot read rendered video. Check source and retry.') from exc
 if (v['width'],v['height'])!=(width,height) or abs(length-expected)>.15:raise EncodingError('Rendered video dimensions or duration failed validation')
 if extra and not any(s['codec_type']=='audio' and abs(float(s.get('duration',length))-expected)<=.15 for s in outstreams):
  raise MusicError('Incomplete audio after mixing')
 has_audio=has_audio or bool(extra)
 if has_audio:
  a=next((s for s in outstreams if s['codec_type']=='audio'),None)
  if not a or abs(float(a.get('start_time',0))-float(v.get('start_time',0)))>.1:raise EncodingError('Rendered audio/video synchronization check failed')
  if abs(float(a.get('duration',length))-float(v.get('duration',length)))>.15:raise EncodingError('Audio/video end times differ')
 if not payload.get('preview'):
  inspect(target,v,length,edit,words,expected,has_audio,
      silent_source=bool(record.get('nonverbal') and record.get('silent_source')),
      no_audio=bool(record.get('nonverbal') and record.get('no_audio')))
 if cancel.is_set():raise ValueError('Render cancelled; source preserved')
 import tempfile
 def temporary():
  return tempfile.NamedTemporaryFile(dir=output.parent,prefix='.'+output.name,suffix='.partial',delete=False)
 with temporary() as handle:
  staging=Path(handle.name)
 try:
  shutil.copyfile(target,staging)
  if not payload.get('preview'):
   import social,social_text
   from browser_session import posting_document
   import editorial
   draft,posts,audit=editorial.compose(dict(record,clip_id=payload['candidate_id']),editorial.seed(record,edit.posting,words)|{'music_credit':mix.get('credit','')})
   files={'.mp4':social.file_hash(staging)}
   attachments={'.edit.json':(work/'decision.json').read_bytes(),
                '.posting.json':posting_document(draft,payload['candidate_id'],revision,gid).encode(),
                '.social.txt':(('Content group · '+brand['name']+'\ngroup_id='+gid+'\n\n' if gid else '')+social_text.as_text(posts)).encode()}
   if edit.captions.enabled and words:attachments['.ass']=(work/'captions.ass').read_bytes()
   for ext,content in attachments.items():
    with temporary() as companion:
     temp=Path(companion.name)
     try:
      companion.write(content)
      companion.close()
      temp.replace(output.with_suffix(ext))
     finally:
      temp.unlink(missing_ok=True)
    files[ext]=hashlib.sha256(content).hexdigest()
   store.stage_export(payload['candidate_id'],output,{'group_id':gid,'files':files,'posts':posts,'intervals':intervals,'editorial':audit})
  staging.replace(output)
  if not payload.get('preview'):store.commit_export(payload['candidate_id'],output)
 finally:
  staging.unlink(missing_ok=True)
 try:
  target.unlink()
  audit={'music_mix':mix,'group_id':gid,'source':'original' if master!=asset else 'retained window','encoder':'libx264' if software else 'VideoToolbox',
         'width':width,'height':height,'fps':source_rate(v),'duration':length,'caption_words':len(words) if edit.captions.enabled else 0,
         'audio_present':has_audio,'audio_start_delta':round(float(a.get('start_time',0))-float(v.get('start_time',0)),4) if has_audio else None,
         'audio_end_delta':round(float(a.get('duration',length))-float(v.get('duration',length)),4) if has_audio else None,
         'full_decode_checked':not payload.get('preview'),'models':record.get('inference'),'fallbacks':record.get('fallbacks',[])}
  (work/'quality.json').write_text(json.dumps(audit,indent=2))
 except OSError:
  import logging
  logging.getLogger('clipforge-export').exception('Clip saved but companion files could not be written')
 return {'music':mix.get('warning') or (mix.get('track') or {}).get('title') or 'Source audio','group_id':gid,'path':str(output),'duration':length,'width':width,'height':height,'elapsed_seconds':round(time.monotonic()-started,2),'preview':bool(payload.get('preview')),
         'sha256':None if payload.get('preview') else files['.mp4']}
