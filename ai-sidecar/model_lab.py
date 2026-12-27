"""Local adapter registry and permission-backed training. Nothing auto-promotes."""
import json,time,uuid,hashlib,os,shutil,threading,subprocess,sys
from pathlib import Path
from collections import Counter
from typing import Literal
from pydantic import Field
from fastapi import APIRouter,HTTPException
from quality import Strict,MODEL_VERSION
import quality_store as store
import job_queue
router=APIRouter(prefix='/models');exclusive=threading.RLock();busy=False

def root():
 p=Path(os.environ.get('CLIPFORGE_MODEL_LAB',str(Path.home()/'Library/Application Support/ClipForge/model-lab')));p.mkdir(parents=True,exist_ok=True);return p

def connect():
 db=store.connect();db.executescript('''CREATE TABLE IF NOT EXISTS model_registry(id TEXT PRIMARY KEY,body TEXT NOT NULL,created REAL NOT NULL); CREATE TABLE IF NOT EXISTS model_selection(id INTEGER PRIMARY KEY CHECK(id=1),model_id TEXT NOT NULL); CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY,applied REAL NOT NULL);''')
 db.execute('INSERT OR IGNORE INTO schema_migrations VALUES(3,?)',(time.time(),))
 db.execute('INSERT OR IGNORE INTO model_registry VALUES(?,?,?)',('ClipForge-Qwen-v0',json.dumps({'id':'ClipForge-Qwen-v0','base':MODEL_VERSION,'adapter':None,'status':'baseline','approved':True,'compatibility':'production inference verified'}),time.time()))
 db.execute("INSERT OR IGNORE INTO model_selection VALUES(1,'ClipForge-Qwen-v0')");db.commit();return db

def selected():
 with connect() as db:return db.execute('SELECT model_id FROM model_selection WHERE id=1').fetchone()[0]

def registry():
 with connect() as db:return [json.loads(r['body']) for r in db.execute('SELECT body FROM model_registry ORDER BY created')]

def put(item):
 with connect() as db:db.execute('INSERT OR REPLACE INTO model_registry VALUES(?,?,?)',(item['id'],json.dumps(item,allow_nan=False),time.time()))

def capture_guard(fn):
 from functools import wraps
 @wraps(fn)
 def guarded(*args,**kwargs):
  with exclusive:
   import server,model_setup,inference
   if (server.model is None and not inference.switching.is_set()) or any(model_setup.missing(model_setup.voice)):
    raise HTTPException(409,'Choose a model and finish setup before clipping.')
   if active():raise HTTPException(409,'Finish or cancel Model Lab work before starting capture')
   return fn(*args,**kwargs)
 return guarded

def active():
 import model_setup
 import model_library
 return busy or model_library.operation['busy'] or model_setup.progress['busy'] or any(j['kind'] in ('training','model-evaluation','compatibility') and j['state'] in ('queued','running') for j in job_queue.jobs())

def idle(*,setup=False):
 import server
 import smart_capture,live_capture
 if any(j.get('state') in ('processing','recording','starting','reconnecting') for j in [*smart_capture.jobs.values(),*live_capture._sessions.values()]):raise HTTPException(409,'Stop active captures and let processing finish before entering Model Lab exclusive mode')
 if active():raise HTTPException(409,'A model operation is already queued or running')
 from system_api import memory
 if memory().get('warning'):raise HTTPException(409,'Memory pressure is high; close extra applications before model work')

 if not setup and (server.MODEL_ID!=MODEL_VERSION or server.model is None):
  raise HTTPException(409,'Model Lab requires the 9B model. Choose it in Settings first.')

class TrainConfig(Strict):
 task:Literal['highlight_detection','boundary_correction','editing']='highlight_detection'
 rank:int=Field(4,ge=2,le=8)
 learning_rate:float=Field(0.00001,gt=0,le=0.0001)
 steps:int=Field(20,ge=1,le=500)
 sequence_length:int=Field(512,ge=128,le=1024)
 commercial:bool=False
 resume_model:str|None=None


def data(config,rows=None):
 from feedback import dataset_rows
 if rows is None:rows,skipped=dataset_rows()
 else:rows,skipped=rows
 rows=[r for r in rows if not r.get('test_fixture',False) and r['task']==config.task and (not config.commercial or r['commercial_authorized'])]
 counts=Counter(r['split'] for r in rows);groups=Counter(r['session_group'] for r in rows)
 blockers=[]
 if counts['train']<20:blockers.append('Collect at least 20 reviewed, training-authorised examples for this task')
 if counts['validation']<2 or counts['test']<2:blockers.append('Collect at least two validation and two test examples from separate source-session groups')
 if len(groups)<3:blockers.append('At least three source-session groups are required')
 return rows,{'examples':len(rows),'splits':dict(counts),'session_groups':len(groups),'games':dict(Counter(r.get('game') or 'Unspecified' for r in rows)),'skipped':skipped,'blockers':blockers}

@router.get('')
def overview():
 path=root()/'compatibility.json';compat=json.loads(path.read_text()) if path.exists() else {'verified':False,'reason':'Run the short local compatibility check before training'}
 from feedback import dataset_rows
 snapshot=dataset_rows()
 return {'active':selected(),'busy':active(),'registry':registry(),'compatibility':compat,'readiness':{task:data(TrainConfig(task=task),snapshot)[1] for task in ('highlight_detection','boundary_correction','editing')},'defaults':TrainConfig().model_dump(),'schema':TrainConfig.model_json_schema()}

@router.post('/compatibility')
def probe():
 with exclusive:idle();return job_queue.enqueue('compatibility',{})

@router.post('/train')
def train(config:TrainConfig):
 with exclusive:
  idle();rows,readiness=data(config);compat=overview()['compatibility']
  if not compat.get('verified'):raise HTTPException(409,'Adapter backward/save/reload compatibility must pass first')
  if readiness['blockers']:raise HTTPException(409,'; '.join(readiness['blockers']))
  adapter=None
  if config.resume_model:
   previous=next((r for r in registry() if r['id']==config.resume_model),None)
   if not previous or not previous.get('adapter'):raise HTTPException(422,'Checkpoint not found')
   adapter=previous['adapter']
  digest=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest();folder=root()/('run-'+uuid.uuid4().hex);folder.mkdir()
  (folder/'dataset.json').write_text(json.dumps(rows));(folder/'config.json').write_text(config.model_dump_json())
  return job_queue.enqueue('training',{'folder':str(folder),'config':config.model_dump(),'dataset_version':digest,'resume_adapter':adapter})

class Selection(Strict):
 model_id:str

@router.post('/approve')
def approve(request:Selection):
 item=next((r for r in registry() if r['id']==request.model_id),None)
 if not item:raise HTTPException(404,'Model not found')
 if item.get('status')!='complete' or not item.get('evaluation'):raise HTTPException(409,'Complete training and inspect held-out evaluation before approval')
 item['approved']=True;item['approved_at']=time.time();put(item);return item

@router.post('/deploy')
def deploy(request:Selection):
 with exclusive:
  idle();item=next((r for r in registry() if r['id']==request.model_id),None)
  if not item or not item.get('approved'):raise HTTPException(409,'Manually approve this evaluated adapter before deployment')
  import server
  server.model_worker.submit(server.reload_model,item.get('adapter')).result()
  if server.model is None:raise HTTPException(409,'Model load failed; baseline fallback attempted')
  if server.model_error:raise HTTPException(409,server.model_error)
  with connect() as db:db.execute('UPDATE model_selection SET model_id=? WHERE id=1',(item['id'],))
  return {'active':item['id']}

@router.post('/evaluate')
def evaluate(request:Selection):
 with exclusive:
  idle();item=next((r for r in registry() if r['id']==request.model_id),None)
  if not item or not item.get('folder'):raise HTTPException(409,'Choose a completed adapter with its immutable training dataset')
  return job_queue.enqueue('model-evaluation',{'model_id':item['id'],'folder':item['folder'],'adapter':item['adapter']})


def run(payload,cancel,progress,kind):
 global busy
 import server
 with exclusive:busy=True
 folder=Path(payload.get('folder') or root()/('probe-'+uuid.uuid4().hex));folder.mkdir(exist_ok=True)
 request=dict(payload,kind=kind,folder=str(folder),base=server.model_source(MODEL_VERSION));(folder/'request.json').write_text(json.dumps(request))
 process=None
 try:
  if shutil.disk_usage(folder).free<3*1024**3:raise RuntimeError('Keep at least 3 GB free before model work')
  server.model_worker.submit(server.unload_model).result()
  with (folder/'worker.log').open('w') as log:
   process=subprocess.Popen([sys.executable,str(Path(__file__).with_name('training_worker.py')),str(folder/'request.json')],stdout=log,stderr=log,env={**os.environ,'HF_HUB_OFFLINE':'1','TOKENIZERS_PARALLELISM':'false'})
   cancelled_at=None
   while process.poll() is None:
    if cancel.is_set():
     (folder/'CANCEL').touch()
     cancelled_at=cancelled_at or time.monotonic()
     if time.monotonic()-cancelled_at>20:process.terminate()
     if time.monotonic()-cancelled_at>25:process.kill()
    status=folder/'progress.json'
    if status.exists():
     try:progress(json.loads(status.read_text()).get('progress',0))
     except (ValueError,OSError):pass
    time.sleep(.5)
  resultpath=folder/'result.json'
  result=json.loads(resultpath.read_text()) if resultpath.exists() else {'error':(folder/'worker.log').read_text()[-1500:]}
  if kind=='compatibility':
   result['verified']=process.returncode==0 and result.get('reload_verified',False);(root()/'compatibility.json').write_text(json.dumps(result,indent=2))
  elif kind=='training':
   item={'id':'ClipForge-Qwen-'+folder.name,'base':MODEL_VERSION,'folder':str(folder),'adapter':str(folder/'adapters.safetensors') if (folder/'adapters.safetensors').exists() else None,'config':payload['config'],'dataset_version':payload['dataset_version'],'approved':False,'status':'cancelled' if cancel.is_set() else ('complete' if process.returncode==0 else 'failed'),'training':result,'compatibility':overview()['compatibility']}
   put(item)
  elif kind=='model-evaluation' and process.returncode==0:
   item=next(r for r in registry() if r['id']==payload['model_id']);item['evaluation']=result;put(item)
  if process.returncode!=0:raise RuntimeError(result.get('error','Model operation interrupted; available adapter checkpoint retained'))
  return result|{'folder':str(folder)}
 finally:
  if process and process.poll() is None:process.terminate();process.wait(timeout=15)
  current=next(r for r in registry() if r['id']==selected())
  server.model_worker.submit(server.reload_model,current.get('adapter')).result()
  with exclusive:busy=False
