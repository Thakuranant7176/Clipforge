"""Stage planning and memory ownership for the serial MLX worker."""
from pathlib import Path
import gc,importlib,os,platform,plistlib,shutil,subprocess,threading
from functools import lru_cache
from contextlib import contextmanager
from contextvars import ContextVar
import model_setup as catalog

GiB=1024**3
MODES=('Fast','Balanced','Maximum Quality')
small,large=catalog.choices.values()
switching=threading.Event()
resident=None
current_job=ContextVar('clipforge_analysis_job',default=None)

@contextmanager
def watch(job):
    """Associate a generation with its job without sharing callbacks across sources."""
    token=current_job.set(job)
    try:yield
    finally:current_job.reset(token)

def interrupted(job):
    return bool(job and (job.get('pause_requested') or (job.get('stop') and job['stop'].is_set())))

@lru_cache(maxsize=1)
def machine():
    import mlx.core as mx
    info=mx.device_info()
    result=dict(backend='MLX',cpu=platform.machine(),cores=os.cpu_count(),gpu=info['device_name'],
        ram=info['memory_size'],gpu_budget=info['max_recommended_working_set_size'],ssd=None)
    try:
        mount=subprocess.check_output(['/bin/df','-P',str(catalog.cache)],text=True,timeout=3).splitlines()[-1].split()[0]
        result['ssd']=plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil','info','-plist',mount],timeout=4)).get('SolidState')
        result['cpu']=subprocess.check_output(['/usr/sbin/sysctl','-n','machdep.cpu.brand_string'],text=True,timeout=2).strip()
    except (OSError,ValueError,subprocess.SubprocessError,IndexError):pass
    return result

def hardware():
    from system_api import memory
    disk=shutil.disk_usage(catalog.cache if catalog.cache.exists() else Path.home())
    return dict(machine(),free_disk=disk.free,disk_size=disk.total,memory=memory())

def note(job,text):
    notes=job['fallbacks']=job.get('fallbacks') or []
    if text not in notes:notes.append(text)

def plan(mode,selected,hw):
    light=mode=='Fast' or hw['ram']<15*GiB or hw['gpu_budget']<8*GiB
    maximum=mode=='Maximum Quality' and not light
    reason=small if light else large if maximum else selected
    return dict(mode=mode,backend='MLX',reason=reason,vision=catalog.vision if maximum else reason,
        speech=catalog.voice if light else catalog.turbo,audio=catalog.audio,
        context=4096 if reason==small else 8192,quantization=4,ssd_experts=False)

def routes(selected,hw,adapter):
    """Return the same automatic routing plan for Settings and worker startup."""
    notes=[]
    if adapter!='ClipForge-Qwen-v0':
        notes.append('A local adapter requires the original model for every source.')
        return dict(live=selected,recording=selected,notes=notes)
    if hw['ram']<15*GiB or hw['gpu_budget']<8*GiB:
        notes.append('Using 4B for both sources on this memory budget.')
        return dict(live=small,recording=small,notes=notes)
    import expert_profile
    profile=expert_profile.read(hw)
    recording=large
    if hw.get('memory',{}).get('warning'):
        notes.append('Using 9B for this recording because of memory pressure.')
    elif profile.get('recorded_compatible') or profile.get('compatible'):
        recording=catalog.expert
    else:
        reason=profile.get('error') or 'Run the 35B SSD and memory check in Settings to enable it.'
        notes.append('Using 9B for recordings. '+reason)
    return dict(live=large,recording=recording,notes=notes)

def resolve(job, selected, hw, adapter):
    """Plan stages without loading weights. Shared by Settings and actual jobs."""
    mode=job.get('processing_mode') or 'Balanced'
    spec=plan(mode,selected,hw)
    import model_library
    source=job.get('source_kind')
    automatic=source in ('video','local','live') and model_library.auto_route()
    if mode=='Maximum Quality' and spec['reason']!=large:note(job,'Memory budget limits analysis to the smaller models.')
    if adapter!='ClipForge-Qwen-v0':
        spec.update(reason=selected,vision=selected)
        note(job,'Your local adapter requires its original base model for vision and editing.')
    if not automatic and mode=='Maximum Quality' and spec['reason']==large and adapter=='ClipForge-Qwen-v0':
        import expert_profile
        profile=expert_profile.read(hw)
        if profile.get('compatible') and not hw['memory'].get('warning'):
            spec.update(reason=catalog.expert,ssd_experts=True)
        elif profile.get('recorded_compatible'):
            note(job,'The 35B model is reserved for automatic recorded review.')
        elif profile:
            note(job,'Using 9B. '+profile.get('error','Not enough free memory for streamed experts.'))
        else:note(job,'Using 9B for reasoning. The optional 35B model has no verified speed and memory profile for this Mac.')
    spec=model_library.apply(mode,spec,hw,job,adapter_active=adapter!='ClipForge-Qwen-v0',skip_reason=automatic)
    if automatic:
        route=routes(selected,hw,adapter)
        reason=route['live' if source=='live' else 'recording']
        spec.update(reason=reason,scan=route['live'],ssd_experts=reason==catalog.expert,
                    context=4096 if reason==small else 8192)
        if source!='live':
            for message in route['notes']:note(job,message)
    return spec

def configure(job):
    import server,model_lab
    hw=hardware()
    if server.startup_fallback:note(job,server.startup_fallback)
    selected=server.MODEL_ID.split('/')[-1]
    spec=resolve(job,selected,hw,model_lab.selected())
    job['models']=spec
    verified=set()
    for role in ('audio','speech','scan','reason','vision'):
        name=spec.get(role)
        if not name or name in verified:continue
        if job['stop'].is_set():return
        job['phase']='Preparing '+name
        try:
            catalog.ensure(name)
            verified.add(name)
        except Exception as exc:
            # A streamed expert is a text reviewer. Never substitute it for a
            # vision model, even if the requested image checkpoint is missing.
            base=spec.get('scan',large) if spec['reason']==catalog.expert else spec['reason']
            substitute={'vision':base,'reason':base if name==catalog.expert else selected,
                        'scan':selected,'audio':None,'speech':catalog.voice}[role]
            if substitute==name:raise ValueError('Could not verify '+name+'. Check the model files and network connection.') from exc
            spec[role]=substitute
            if role in ('reason','scan'):
                if spec['reason']==name:spec['reason']=substitute
                if spec['vision']==name:spec['vision']=substitute
                spec.update(ssd_experts=spec['reason']==catalog.expert,
                            context=4096 if small in (spec.get('scan'),spec['reason']) else 8192)
            if substitute:
                catalog.ensure(substitute)
                verified.add(substitute)
            note(job,f'{name} unavailable ({type(exc).__name__}). Using {substitute or "measured audio changes"}.')
    job['hardware']={k:v for k,v in hw.items() if k!='memory'}

def policy(job,q):
    mode=job.get('processing_mode')
    if not mode:return q
    values={'Fast':dict(processing='speed',second_pass=False,detailed=False,automatic_editing=False,export_preset='Fast'),
        'Balanced':dict(processing='balanced'),
        'Maximum Quality':dict(processing='quality',detailed=True,second_pass=True,automatic_editing=True,export_preset='High Quality')}[mode]
    return q.model_copy(update=values)

def clear_speech():
    holder=importlib.import_module('mlx_whisper.transcribe').ModelHolder
    holder.model=holder.model_path=None

def release():
    import server
    global resident
    clear_speech()
    server.unload_model()
    resident=None

def switch(name):
    """Run on the inference worker only. The user's selected default stays unchanged."""
    import server,mlx.core as mx
    global resident
    if server.model is not None and (resident or server.MODEL_ID.split('/')[-1])==name:return
    release()
    hw=machine()
    mx.set_cache_limit(min(hw['gpu_budget']//12,768*1024**2))
    if name==catalog.expert:
        import expert_stream,expert_profile
        profile=expert_profile.read(hw)
        if not (profile.get('recorded_compatible') or profile.get('compatible')):raise RuntimeError('No qualified storage profile')
        mx.set_cache_limit(384*1024**2)
        server.model,server.processor=expert_stream.load(catalog.ensure(name),expert_profile.budget(hw))
    elif catalog.repo(name)==server.MODEL_ID:
        server.load_qwen()
        if server.model is None:raise RuntimeError('Unable to reload the selected highlight model.')
    else:
        server.model,server.processor=server.load(str(catalog.ensure(name)))
    resident=name
    server.model_error=None

def stage(job,role):
    import server
    if not job.get('models'):return
    spec=job['models']
    name=spec.get('scan',spec['reason']) if role=='scan' else spec[role]
    default=server.MODEL_ID.split('/')[-1]
    switching.set()
    try:
        try:server.model_worker.submit(switch,name).result()
        except Exception as exc:
            backup=large if name==catalog.expert or (role=='vision' and spec['reason']==catalog.expert) else spec['reason'] if role=='vision' and spec['reason']!=name else small if name!=small else default
            if name==backup:raise
            note(job,f'{name} could not load ({type(exc).__name__}). Switched to {backup}.')
            catalog.ensure(backup)
            server.model_worker.submit(switch,backup).result()
            spec[role]=backup
            if role=='scan' and spec['reason']==name:spec['reason']=backup
            if role in ('reason','scan'):
                spec.update(ssd_experts=spec['reason']==catalog.expert,context=4096 if small in (spec.get('scan'),spec['reason']) else 8192)
    finally:switching.clear()

def transcribe(job,path):
    import server
    spec=job.get('models',{})
    name=spec.get('speech',catalog.voice)
    def run():
        # Do not overlap speech and a multi-billion parameter model on unified memory.
        release()
        try:
            return server._transcribe_audio(server.TranscribeRequest(audio_path=str(path),model_name=catalog.repo(name)))['words']
        finally:
            clear_speech()
            import mlx.core as mx
            gc.collect()
            mx.clear_cache()
    with server.transcribe_lock:
        switching.set()
        try:
            try:return server.model_worker.submit(run).result()
            except Exception as exc:
                if name==catalog.voice:raise
                note(job,f'Whisper Turbo failed ({type(exc).__name__}). Retried with Whisper Small.')
                name=catalog.voice
                spec['speech']=name
                return server.model_worker.submit(run).result()
        finally:
            # The analysis owner keeps the service available until the next Qwen stage.
            if not job.get('models'):switching.clear()

def retry_speech(job,path,duration):
    """Regenerate invalid timestamps from a clean mono PCM track, once."""
    import tempfile,wave,live_capture
    with tempfile.TemporaryDirectory(dir=job['scratch'],prefix='asr-') as folder:
        wav=Path(folder)/'speech.wav'
        try:
            subprocess.run([live_capture.FFMPEG,'-nostdin','-v','error','-xerror','-i',str(path),
                            '-map','0:a:0','-vn','-ac','1','-ar','16000','-c:a','pcm_s16le',str(wav)],
                           capture_output=True,check=True,timeout=max(90,duration))
            with wave.open(str(wav),'rb') as audio:
                decoded=audio.getnframes()/audio.getframerate()
        except (OSError,subprocess.SubprocessError,wave.Error) as exc:
            raise ValueError('Transcription failed while decoding audio. Retry the range or import a complete recording.') from exc
        if abs(decoded-duration)>.15:
            raise ValueError(f'Transcription decoded {decoded:.3f}s of a {duration:.3f}s audio track. '
                             'Retry this range or import a complete recording.')
        note(job,'Rechecked transcript timing using the decoded audio track.')
        return transcribe(job,wav)


def evidence(job,path,q,*,ahead=False):
    from features import extract
    import audio_events
    from evidence_cache import evidence as collect,cached,source_identity
    from media_timeline import check_part,video_span,track_span
    from quality import excerpt_words
    duration,streams=check_part(path,allow_partial_video=True)
    audio=track_span(streams,duration,'audio')
    video=video_span(streams,duration)
    spec=job.get('models',{})
    root=Path(job['scratch'])/'evidence-cache'
    name=spec.get('speech',catalog.voice)
    result=collect(root,path,q,job.get('regions') if job.get('source_raw') else None,
        lambda p:transcribe(job,p),extract,['mlx-whisper-0.4.3',name,'words-2'],
        skip_speech=ahead or not audio or job.get('no_audio',False),
        actual_version=lambda:spec.get('speech',name),
        word_clock=lambda words:excerpt_words(words,duration,*audio),
        repair_speech=lambda p:retry_speech(job,p,audio[1]-audio[0]))
    cues=result['cues']
    result['timing']={'clock':'excerpt','duration':duration,'audio':audio,'video':video}
    if video[0]>.12 or video[1]<duration-.15:
        cues.setdefault('unavailable',[]).append('partial_video')
        note(job,'Reduced visual coverage: some pictures are missing. Only complete video ranges can be exported.')
    if spec.get('audio') and any(a['rms']>0 for a in cues.get('audio',[])):
        try:
            model=catalog.snapshot(catalog.audio)/'model.safetensors'
            cues['panns']=cached(root,'panns',[source_identity(path),catalog.manifest[catalog.audio]['revision'],'cnn6-2'],
                lambda:audio_events.classify(path,model))
            cues['unavailable']=[v for v in cues.get('unavailable',[]) if v!='laughter_classifier']
        except Exception as exc:
            note(job,f'PANNs failed ({type(exc).__name__}). Using measured audio changes.')
    # Audio features and PANNs are computed on decoded audio just like ASR.
    # Keep their cached readings untouched so restarting cannot add offsets twice.
    if audio:
        for field in ('loudest_seconds','audio','panns'):
            if field in cues:
                cues[field]=[dict(row,time=row['time']+audio[0]) for row in cues[field]
                             if 0<=row['time']+audio[0]<min(duration,audio[1])]
    return result
