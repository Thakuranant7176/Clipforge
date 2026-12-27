"""Pinned model library. Never load Python code from a selected folder."""
import json
from pathlib import Path
import shutil
import threading
import uuid
from typing import Literal
from fastapi import APIRouter,HTTPException
from quality import Strict
import model_setup as catalog
import inference

router=APIRouter(prefix='/library')
ROLES={'speech':[catalog.voice,catalog.turbo],'audio':[catalog.audio,'levels'],
       'vision':[inference.small,inference.large,catalog.vision],
       'reason':[inference.small,inference.large,catalog.expert]}
operation={'busy':False,'name':'','error':'','done':0,'total':0,'message':''}

def config():
    try:
        return json.loads((catalog.cache.parent/'clipforge-library.json').read_text())
    except FileNotFoundError:
        return {}

def save(data):
    target=catalog.cache.parent/'clipforge-library.json'
    target.parent.mkdir(parents=True,exist_ok=True)
    temp=target.with_suffix('.tmp')
    temp.write_text(json.dumps(data))
    temp.replace(target)

def location(name):
    cfg=config()
    folder=cfg.get('locations',{}).get(name)
    if folder:return Path(folder)
    if 'root' in cfg and not (catalog.cache/('models--'+catalog.repo(name).replace('/','--'))).exists():
        return Path(cfg['root'])
    return catalog.cache

def compatible(name,hw):
    if name in (inference.large,catalog.vision,catalog.turbo,catalog.expert) and (hw['ram']<15*inference.GiB or hw['gpu_budget']<8*inference.GiB):
        return 'Needs more unified memory'
    if name==catalog.expert:
        import expert_profile
        profile=expert_profile.read(hw)
        if not profile.get('compatible'):
            if profile.get('recorded_compatible'):return 'Recorded review only · use automatic routing'
            return 'Requires a passing SSD and memory test in Settings'
    return ''

def auto_route():
    return config().get('auto_route',True)

def apply(mode,spec,hw,job,adapter_active=False,skip_reason=False):
    custom=config().get('modes',{}).get(mode,{})
    for role,name in custom.items():
        if skip_reason and role=='reason':continue
        if adapter_active and role in ('vision','reason'):continue
        if name not in ROLES.get(role,[]):continue
        if compatible(name,hw) or (name==catalog.expert and hw['memory'].get('warning')):
            inference.note(job,'Using the default for '+role+' due to memory or compatibility limits.')
            continue
        spec[role]=None if name=='levels' else name
    spec['ssd_experts']=spec['reason']==catalog.expert
    spec['context']=4096 if spec['reason']==inference.small else 8192
    return spec

def selected():
    import server,model_lab
    busy={inference.resident}
    if not any(catalog.missing(catalog.voice)):busy.add(catalog.voice)
    if server.MODEL_ID:busy.add(server.MODEL_ID.split('/')[-1])
    if model_lab.selected()!='ClipForge-Qwen-v0':busy.add(inference.large)
    for roles in config().get('modes',{}).values():busy.update(roles.values())
    return busy

def size(name):
    total=0
    for file in catalog.manifest[name]['files']:
        try:total+=(catalog.snapshot(name)/file).stat().st_size
        except OSError:pass
    return total

@router.get('')
def library():
    import server,model_lab
    cfg=config()
    hw=inference.hardware()
    active=selected()
    models=[]
    plans=catalog.mode_plans() if server.MODEL_ID else []
    routes=inference.routes((server.MODEL_ID or inference.small).split('/')[-1],hw,model_lab.selected())
    for n,entry in catalog.manifest.items():
        models.append(dict(name=n,installed=not any(catalog.missing(n)),size=size(n),revision=entry['revision'],
                       storage=str(location(n)),required=sum(s for s,_ in entry['files'].values()),
                       problem=compatible(n,hw),protected=n in active))
    progress=operation.copy()
    if progress['busy'] and progress['message']=='Downloading':
        name=progress['name']
        folder=catalog.snapshot(name).parents[1]/'blobs'
        progress['done']=min(progress['total'],progress['done']+sum(p.stat().st_size for p in folder.glob('*.incomplete') if p.is_file()))
    return dict(config=cfg.get('modes',{}),root=cfg.get('root',str(catalog.cache)),default_root=str(catalog.cache),
                roles=ROLES,models=models,plans=plans,progress=progress,ram=round(hw['ram']/inference.GiB),
                resident=inference.resident,adapter=model_lab.selected()!='ClipForge-Qwen-v0',
                auto_route=cfg.get('auto_route',True),routes=routes)

class Mode(Strict):
    mode: str
    choices: dict[str,str]

def idle():
    import model_lab,server
    if operation['busy'] or inference.switching.is_set() or (server.model_future and not server.model_future.done()):
        raise HTTPException(409,'Wait for the active model operation to finish.')
    model_lab.idle(setup=True)

class Routing(Strict):
    auto_route:bool

@router.post('/routing')
def routing(item:Routing):
    import model_lab
    with model_lab.exclusive:
        idle()
        data=config()
        data['auto_route']=item.auto_route
        save(data)
    return library()

@router.post('/mode')
def mode(item:Mode):
    import model_lab
    with model_lab.exclusive:
        idle()
        if item.mode not in inference.MODES:raise HTTPException(422,'Unknown processing mode.')
        data=config()
        previous=data.get('modes',{}).get(item.mode,{})
        for role,name in item.choices.items():
            if name not in ROLES.get(role,[]):raise HTTPException(422,'Incompatible model and role.')
            if role in ('vision','reason') and model_lab.selected()!='ClipForge-Qwen-v0':
                if name==previous.get(role):continue
                raise HTTPException(409,'Switch off the active adapter first in Model Lab.')
            error=compatible(name,inference.hardware())
            if error:raise HTTPException(409,error)
            if name!='levels' and any(catalog.missing(name)):raise HTTPException(409,'Download or import this model first.')
        data.setdefault('modes',{})[item.mode]=item.choices
        save(data)
    return library()

class Folder(Strict):
    path: str

def folder(path):
    dest=Path(path).expanduser()
    if not dest.is_absolute() or not dest.is_dir() or dest.resolve()==Path('/'):
        raise HTTPException(422,'Choose an existing model folder.')
    return dest.resolve()

@router.post('/storage')
def storage(item:Folder):
    import model_lab
    with model_lab.exclusive:
        idle()
        data=config()
        root=folder(item.path)
        if root!=catalog.cache:root=root/'ClipForge Models'
        if root.is_symlink():raise HTTPException(409,'Choose a direct folder.')
        try:
            root.mkdir(exist_ok=True)
            check=root/('.write-'+uuid.uuid4().hex)
            check.touch(exist_ok=False)
            check.unlink()
        except OSError:raise HTTPException(409,'Cannot write to this location.') from None
        for name in catalog.manifest:
            if size(name):data.setdefault('locations',{})[name]=str(location(name))
        data['root']=str(root)
        save(data)
    return library()

def remove_snapshot(name,path,old_root=None):
    # Only remove known files in the pinned snapshot. Shared Hugging Face
    # blobs stay in the cache when another snapshot could reference them.
    if path != catalog.path_at(name,old_root or location(name)) or path.resolve()!=path:
        raise ValueError('Unsafe model path.')
    manifest=catalog.manifest[name]['files']
    model_dir=path.parents[1]
    targets=[]
    for file,(length,digest) in manifest.items():
        source=path/file
        if source.parent.resolve()!=source.parent:raise ValueError('Unexpected model subfolder.')
        if not source.exists() and not source.is_symlink():continue
        if source.is_symlink():
            blob=model_dir/'blobs'/digest
            if source.readlink()!=Path('../../blobs')/digest or blob.parent.resolve()!=blob.parent:
                raise ValueError('Unexpected cache link.')
            if blob.is_file() and not blob.is_symlink() and catalog.valid(blob,length,digest):
                if not any(p!=source and p.is_symlink() and p.resolve()==blob for p in (model_dir/'snapshots').rglob('*')):
                    targets.append(blob)
        elif not source.is_file() or not catalog.valid(source,length,digest):
            raise ValueError('Unknown file in model folder.')
        targets.insert(0,source)
    for f in set(targets):f.unlink(missing_ok=True)
    try:path.rmdir()
    except OSError:pass

def copy_pinned(name,source,destination):
    if destination.resolve()!=destination or destination==source:
        raise ValueError('Choose a different direct storage location.')
    files=catalog.manifest[name]['files']
    if shutil.disk_usage(destination.parents[2]).free < sum(n for n,_ in files.values())+inference.GiB:
        raise ValueError('Insufficient free storage for a verified copy.')
    destination.parent.mkdir(parents=True,exist_ok=True)
    temp=destination.with_name('.incoming-'+uuid.uuid4().hex)
    temp.mkdir()
    try:
        for file,(length,digest) in files.items():
            src=source/file
            if not src.is_file() or src.stat().st_size!=length:raise ValueError('Missing or incompatible '+file)
            target=temp/file
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(src,target)
            if not catalog.valid(target,length,digest):raise ValueError('Checksum mismatch for '+file)
            operation['done']+=length
        if destination.exists():
            if any(destination.iterdir()):raise ValueError('Destination occupied. Remove the unused copy or choose another location.')
        temp.replace(destination)
    finally:
        if temp.exists():shutil.rmtree(temp)

class Action(Strict):
    name: str
    action: Literal['download','import','delete','move']
    path: str=''

def manage(item):
    import model_lab
    name=item.name
    try:
        with catalog.download_lock:
            source=catalog.snapshot(name)
            cfg=config()
            where=location(name)
            if item.action=='delete':
                remove_snapshot(name,source)
                cfg.setdefault('locations',{}).pop(name,None)
                operation['message']='Removed the pinned copy. Shared cache files are retained.'
            else:
                if item.action=='download':
                    def notify(_,size):operation['done']+=size
                    catalog.ensure(name,notify)
                else:
                    if item.action=='move':
                        where=Path(cfg.get('root',catalog.cache))
                    target=catalog.path_at(name,where)
                    copy_pinned(name,source if item.action=='move' else folder(item.path),target)
                cfg.setdefault('locations',{})[name]=str(where)
                operation['message']='Verified all pinned files.'
            save(cfg)
            if item.action=='move':
                # The new, verified copy is already active. Only the previous
                # managed snapshot is eligible for removal.
                remove_snapshot(name,source,old_root=source.parents[2])
    except Exception as exc:
        operation['error']=str(exc) if isinstance(exc,ValueError) else 'Model operation failed. Check storage, network and folder permissions.'
        operation['message']=''
    finally:
        with model_lab.exclusive:operation['busy']=False

@router.post('/manage')
def start(item:Action):
    import model_lab
    with model_lab.exclusive:
        idle()
        if item.name not in catalog.manifest:raise HTTPException(422,'Unknown model.')
        if item.action!='download' and item.name in selected():
            raise HTTPException(409,'This model is active. Change its selection before modifying it.')
        if item.action=='import':folder(item.path)
        if item.action in ('delete','move') and not size(item.name):raise HTTPException(409,'No installed copy.')
        if item.action=='download' and not any(catalog.missing(item.name)):raise HTTPException(409,'Model already installed.')
        if item.action in ('import','download'):
            issue=compatible(item.name,inference.hardware())
            if issue:raise HTTPException(409,issue)
        total=sum(s for s,_ in catalog.manifest[item.name]['files'].values())
        operation.update(busy=True,name=item.name,total=total,done=0,error='',
                         message={'download':'Downloading','import':'Validating import','move':'Moving','delete':'Removing'}[item.action])
        threading.Thread(target=manage,args=(item,),daemon=True).start()
    return {'started':True}
