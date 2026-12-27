"""Read-only health plus explicit, recoverable local maintenance operations."""
import os,json,time,uuid,sqlite3,shutil,subprocess,platform,importlib.metadata
from pathlib import Path
from pydantic import Field
from fastapi import APIRouter,HTTPException
from quality import Strict
import quality_store as store
import job_queue
router=APIRouter(prefix='/system');plans={}

def home():
 p=Path(os.environ.get('CLIPFORGE_MAINTENANCE',str(Path.home()/'Library/Application Support/ClipForge/maintenance')));p.mkdir(parents=True,exist_ok=True);return p

def dbpath():return Path(os.environ.get('CLIPFORGE_DB',str(Path.home()/'Movies/ClipForge/clipforge.db')))

def idle():
 import model_lab
 model_lab.idle(setup=True)
 if any(j['state'] in ('running','queued') for j in job_queue.jobs()):raise HTTPException(409,'Wait for queued work before maintenance')

def memory():
 try:
  rss=int(subprocess.check_output(['/bin/ps','-o','rss=','-p',str(os.getpid())],text=True).strip())*1024
  raw=subprocess.check_output(['/usr/bin/vm_stat'],text=True);page=int(raw.split('page size of ')[1].split(' bytes')[0]);values={line.split(':')[0]:int(line.split(':')[1].strip().strip('.')) for line in raw.splitlines()[1:] if ':' in line}
  available=page*(values.get('Pages free',0)+values.get('Pages inactive',0)+values.get('Pages speculative',0));total=int(subprocess.check_output(['/usr/sbin/sysctl','-n','hw.memsize'],text=True));return {'process_rss_bytes':rss,'reclaimable_estimate_bytes':available,'physical_bytes':total,'warning':available<1024**3,'note':'Reclaimable memory is an estimate; unified MLX and process memory overlap.'}
 except (OSError,ValueError,subprocess.SubprocessError,IndexError):return {'warning':False,'note':'Memory measurement unavailable on this host'}

@router.get('/health')
def health():
 import live_capture,smart_capture,model_lab,server
 from feedback import analytics
 disk=shutil.disk_usage(dbpath().parent);jobs=job_queue.jobs();sessions=[smart_capture.view(j) for j in smart_capture.jobs.values()]
 dependencies={}
 for name in ('mlx','mlx-vlm','mlx-whisper','yt-dlp','streamlink','fastapi'):
  try:dependencies[name]=importlib.metadata.version(name)
  except importlib.metadata.PackageNotFoundError:dependencies[name]='Missing'
 return {'model':server.health(),'selected_model':model_lab.selected(),'memory':memory(),'disk':{'free_bytes':disk.free,'total_bytes':disk.total,'warning':disk.free<5*1024**3,'path':str(dbpath().parent)},'dependencies':dependencies,'ffmpeg_available':Path(live_capture.FFMPEG).is_file(),'sessions':sessions,'queue':jobs,'analytics':analytics(),'preset':store.settings().preset,'restore_pending':(home()/'restore.json').exists(),'errors':[{'kind':j['kind'],'error':j['error'],'id':j['id']} for j in jobs if j['error']]}

@router.post('/backup')
def backup():
 folder=home()/'backups';folder.mkdir(exist_ok=True);target=folder/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]+'.sqlite')
 with store.connect() as source,sqlite3.connect(target) as dest:source.backup(dest)
 return {'path':str(target),'description':'Database, feedback, settings and registry snapshot. Media, model weights and browser cookies are not copied.'}

@router.get('/backups')
def backups():return [{'path':str(p),'bytes':p.stat().st_size,'created':p.stat().st_mtime} for p in sorted((home()/'backups').glob('*.sqlite'),reverse=True)]

class Restore(Strict):
 path:str
 confirmation:str=Field(default='')

@router.post('/restore')
def restore(request:Restore):
 idle();path=Path(request.path).resolve();allowed=(home()/'backups').resolve()
 if path.parent!=allowed or not path.is_file():raise HTTPException(422,'Select a ClipForge backup from this app')
 if request.confirmation!='RESTORE':raise HTTPException(422,'Type RESTORE to confirm replacing database state on restart')
 with sqlite3.connect(f'file:{path}?mode=ro',uri=True) as db:
  if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise HTTPException(422,'Backup failed integrity check')
  if not db.execute("SELECT 1 FROM sqlite_master WHERE name='quality_candidates'").fetchone():raise HTTPException(422,'Not a ClipForge database')
 before=backup();(home()/'restore.json').write_text(json.dumps({'path':str(path),'safety_backup':before['path']}))
 return {'restart_required':True,'safety_backup':before['path'],'message':'Quit and reopen ClipForge. Recordings are not removed; recent database changes after this point will be replaced.'}

def restore_on_start():
 marker=home()/'restore.json'
 if not marker.exists():return
 request=json.loads(marker.read_text());source=Path(request['path'])
 if source.resolve().parent!=(home()/'backups').resolve():raise ValueError('Invalid restore source')
 with sqlite3.connect(f'file:{source}?mode=ro',uri=True) as old,sqlite3.connect(dbpath()) as target:old.backup(target)
 marker.rename(home()/('restored-'+uuid.uuid4().hex+'.json'))

class Retention(Strict):
 days:int=Field(30,ge=1,le=365)

@router.post('/cleanup/preview')
def cleanup_preview(request:Retention):
 idle();paths=set();cutoff=time.time()-request.days*86400
 # Only disposable editor previews and temporary render files, never source windows or exports.
 for c in store.candidates():
  asset=Path(c['asset'] or '')
  if not asset.is_file():continue
  for parent in [asset.parent/'previews',*asset.parent.glob('edit-*')]:
   if not parent.is_dir() or parent.is_symlink():continue
   for p in parent.iterdir():
    if p.is_symlink() or not p.is_file() or p.stat().st_mtime>=cutoff:continue
    if parent.name=='previews' or p.name in ('rendering.mp4','progress.txt'):paths.add(str(p.resolve()))
 files=[{'path':p,'bytes':Path(p).stat().st_size,'mtime':Path(p).stat().st_mtime} for p in sorted(paths)]
 token=uuid.uuid4().hex;plans[token]={'files':files,'created':time.time()}
 return {'token':token,'files':files,'bytes':sum(f['bytes'] for f in files),'protection':'Original recordings, source windows, approved exports, datasets, adapters and backups are protected.'}

class Cleanup(Strict):
 token:str
 confirmation:str

@router.post('/cleanup/confirm')
def cleanup(request:Cleanup):
 idle();plan=plans.pop(request.token,None)
 if not plan or time.time()-plan['created']>300:raise HTTPException(409,'Cleanup preview expired; preview again')
 if request.confirmation!='DELETE PREVIEWS':raise HTTPException(422,'Type DELETE PREVIEWS to confirm')
 removed=0
 for item in plan['files']:
  p=Path(item['path'])
  if p.is_file() and not p.is_symlink() and p.stat().st_mtime==item['mtime'] and p.stat().st_size==item['bytes']:p.unlink();removed+=1
 return {'removed':removed}

@router.post('/diagnostics')
def diagnostics():
 info=health();safe={k:v for k,v in info.items() if k not in ('sessions','errors','queue','analytics')}
 safe['disk'].pop('path',None);safe['jobs']=[{k:j[k] for k in ('id','kind','state','progress','created','updated')} for j in info['queue']]
 safe['platform']=platform.platform();safe['created']=time.time();safe['privacy']='No transcripts, source URLs, browser cookies, local paths or raw logs included. Review before sharing.'
 path=home()/('diagnostics-'+uuid.uuid4().hex[:8]+'.json');path.write_text(json.dumps(safe,indent=2));return {'path':str(path)}

@router.post('/prepare-shutdown')
def prepare_shutdown():
 import smart_capture,live_capture,overnight
 overnight.shutdown()
 smart_capture.stop_all();live_capture.stop_all();job_queue.stop()
 return {'stopped':True}
