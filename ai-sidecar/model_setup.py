"""Explicit, local-only model setup. Downloads are limited to pinned public weights."""
from pathlib import Path
import hashlib, json, logging, os, shutil, threading, subprocess
from fastapi import APIRouter, HTTPException
from huggingface_hub import hf_hub_download, constants
from pydantic import BaseModel
from typing import Literal

router=APIRouter(prefix='/setup')
manifest=json.loads(Path(__file__).with_name('model_manifest.json').read_text())
choices={'small':'Qwen3.5-4B-4bit','large':'Qwen3.5-9B-4bit'}
voice='whisper-small-mlx'
turbo='whisper-large-v3-turbo'
audio='panns_Cnn6'
vision='Qwen3-VL-8B-Instruct-4bit'
expert='Qwen3.6-35B-A3B-4bit'
download_lock=threading.RLock()
checked={}
def repo(name):
    return manifest[name].get('repo','mlx-community/'+name)

cache=Path(constants.HF_HUB_CACHE)
settings=cache.parent/'clipforge-selection.json'
progress={'busy':False,'step':'','error':'','target':None,'total':0,'done':0}
try:
    memory=int(subprocess.check_output(['/usr/sbin/sysctl','-n','hw.memsize'],text=True))/2**30
except (OSError,ValueError,subprocess.SubprocessError):
    memory=0

def snapshot(name):
    from model_library import location
    return path_at(name,location(name))

def path_at(name,cache):
    return cache/('models--'+repo(name).replace('/','--'))/'snapshots'/manifest[name]['revision']

def missing(name):
    root=snapshot(name)
    for file,(size,digest) in manifest[name]['files'].items():
        try:
            if (root/file).stat().st_size==size: continue
        except OSError: pass
        yield file,size,digest

def remaining(key):
    return sum(size for name in (voice,choices[key]) for _,size,_ in missing(name))

def preference():
    try:
        key=json.loads(settings.read_text())['selected']
        if key in choices:return key
    except (OSError,ValueError,KeyError,TypeError):pass
    # Only migrate the complete 9B cache used by earlier versions.
    return 'large' if not settings.exists() and not remaining('large') else None

def valid(path,size,digest):
    try:
        stat=path.stat()
        stamp=(stat.st_ino,stat.st_mtime_ns,stat.st_ctime_ns,stat.st_size,digest)
        if stat.st_size!=size:return False
        if checked.get(path)==stamp:return True
        h=hashlib.sha256() if len(digest)==64 else hashlib.sha1(f'blob {size}\0'.encode())
        with path.open('rb') as stream:
            for block in iter(lambda:stream.read(4*1024*1024),b''):h.update(block)
        if h.hexdigest()!=digest:return False
        checked[path]=stamp
        return True
    except OSError:return False

def ensure(name,notify=None):
    # Only local manifest entries may determine a repository, revision or path.
    with download_lock:
        for file,(size,digest) in manifest[name]['files'].items():
            path=snapshot(name)/file
            if not valid(path,size,digest):
                destination=snapshot(name).parents[2]
                destination.mkdir(parents=True,exist_ok=True)
                if shutil.disk_usage(destination).free<size+3*1024**3:raise OSError('Low model storage')
                if notify:notify(name,0)
                for retry in (False,True):
                    hf_hub_download(repo(name),file,revision=manifest[name]['revision'],
                        cache_dir=destination,token=False,force_download=retry or path.exists())
                    if valid(path,size,digest):break
                else:raise ValueError('Invalid model file: '+name)
            if notify:notify(name,size)
        return snapshot(name)

def fetch(key):
    def notify(name,size):
        progress['step']='Checking model files' if size else ('Downloading speech model' if name==voice else 'Downloading '+name.split('-4bit')[0])
        progress['done']+=size
    for name in (voice,choices[key]):ensure(name,notify)

def install(key):
    import server,model_lab
    old=server.MODEL_ID
    was_ready=server.model is not None
    try:
        if not settings.exists():
            settings.write_text(json.dumps({'selected':next((k for k,v in choices.items() if old=='mlx-community/'+v),None)}))
        fetch(key)
        progress['step']='Loading your model'
        def activate():
            server.unload_model()
            server.MODEL_ID='mlx-community/'+choices[key]
            server.load_qwen()
            if server.model is None:raise RuntimeError('Failed to open model')
            temp=settings.with_suffix('.tmp')
            temp.write_text(json.dumps({'selected':key}))
            temp.replace(settings)
            server.startup_fallback=None
        server.model_worker.submit(activate).result()
    except Exception as exc:
        logging.getLogger('clipforge-setup').error('Setup failed at %s (%s)',progress['step'],type(exc).__name__)
        if progress['step']=='Loading your model':
            def restore():
                server.unload_model()
                server.MODEL_ID=old
                if was_ready:server.load_qwen()
            server.model_worker.submit(restore).result()
            progress['error']='Could not load this model. Free some memory or choose the smaller model.'
        else:
            progress['error']='Download or file check failed. Check your connection and disk space, then retry.'
    finally:
        with model_lab.exclusive:progress.update(busy=False,step='')

@router.get('')
def status():
    import server,inference
    selected=next((k for k,v in choices.items() if server.MODEL_ID=='mlx-community/'+v),None)
    report=progress.copy()
    if report['busy'] and report['step'].startswith('Downloading'):
        name=voice if report['step'].endswith('speech model') else choices.get(report['target'],expert)
        for _,size,digest in missing(name):
            try:
                partials=(snapshot(name).parents[1]/'blobs').glob(digest+'*.incomplete')
                report['done']+=min(size,max((f.stat().st_size for f in partials),default=0))
            except OSError:pass
            break
    return {**report,'selected':selected,'recommended':'large' if memory>=16 else 'small',
        'ready':(server.model is not None or inference.switching.is_set()) and not progress['busy'] and not list(missing(voice)),
        'loading':bool(server.model_future and not server.model_future.done()),
        'error':progress['error'] or server.startup_fallback or ('Could not load the saved model. Try selecting it again.' if server.model_error and not progress['busy'] else ''),
        'choices':[{'key':k,'name':v.removesuffix('-4bit'),'bytes':remaining(k)} for k,v in choices.items()]}

@router.get('/modes')
def mode_plans():
    import server, inference, model_lab
    if not server.MODEL_ID:
        raise HTTPException(409, 'Select your highlight model to see mode details.')
    selected=server.MODEL_ID.split('/')[-1]
    hw=inference.hardware()
    adapter=model_lab.selected()
    plans=[]
    for mode in inference.MODES:
        job={'processing_mode':mode}
        plan=inference.resolve(job,selected,hw,adapter)
        names={plan[role] for role in ('speech','audio','vision','reason')}
        extra=sum(size for name in names if name for _,size,_ in missing(name))
        plans.append(dict(plan,download_bytes=extra,notes=job.get('fallbacks',[])))
    return plans

class Pick(BaseModel):
    key:Literal['small','large']

@router.post('/select')
def select(item:Pick):
    import server,model_lab
    with model_lab.exclusive:
        if progress['busy'] or (server.model_future and not server.model_future.done()):
            raise HTTPException(409,'Wait for the current model to finish loading.')
        model_lab.idle(setup=True)
        if model_lab.selected()!='ClipForge-Qwen-v0' and item.key!='large':
            raise HTTPException(409,'Switch off the custom adapter in Model Lab before changing the base model.')
        cache.mkdir(exist_ok=True,parents=True)
        if shutil.disk_usage(cache).free < remaining(item.key)+2*1024**3:
            raise HTTPException(409,'Free enough space for the download and at least 2 GB for clips.')
        total=sum(size for name in (voice,choices[item.key]) for size,_ in manifest[name]['files'].values())
        progress.update(busy=True,step='Preparing download',error='',target=item.key,done=0,total=total)
        threading.Thread(target=install,args=(item.key,),daemon=True).start()
        return status()

@router.get('/expert')
def expert_status():
    import expert_profile,inference
    hw=inference.machine()
    size=sum(size for _,size,_ in missing(expert))
    return dict(bytes=size,device=hw['gpu'],ram=hw['ram'],eligible=bool(hw['ssd'] and hw['ram']>=15*2**30 and hw['gpu_budget']>=9*2**30),
        measured=expert_profile.read(hw),busy=progress['busy'],error=progress['error'])

def check_expert():
    import server,model_lab,inference,expert_profile
    try:
        def update(name,size):
            progress['step']='Downloading optional 35B model' if not size else 'Checking 35B files'
            progress['done']+=size
        ensure(expert,update)
        progress['step']='Checking 35B generation and memory on this SSD'
        server.model_worker.submit(inference.release).result()
        try:expert_profile.sample(inference.hardware())
        finally:
            progress['step']='Restoring your model'
            server.model_worker.submit(server.load_qwen).result()
    except Exception as exc:
        logging.warning('Optional expert check failed (%s)',type(exc).__name__)
        progress['error']='Could not complete the 35B check. Check storage and connectivity. Your standard model is still selected.'
    finally:
        with model_lab.exclusive:progress.update(busy=False,step='')

@router.post('/expert')
def test_expert():
    import server,model_lab
    with model_lab.exclusive:
        model_lab.idle(setup=True)
        report=expert_status()
        if not report['eligible'] or server.model is None:
            raise HTTPException(409,'Finish model setup on a compatible Mac with an SSD and at least 16 GB of memory.')
        if shutil.disk_usage(cache).free<report['bytes']+6*1024**3:raise HTTPException(409,'Keep at least 6 GB free after the model download.')
        progress.update(busy=True,step='Preparing optional download',error='',target=None,done=0,
            total=sum(x[0] for x in manifest[expert]['files'].values()))
        threading.Thread(target=check_expert,daemon=True).start()
        return {'started':True}
