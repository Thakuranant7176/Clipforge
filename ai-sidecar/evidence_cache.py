"""Independent, atomic caches for expensive ASR and measured video features."""
import hashlib,json,logging,uuid
from pathlib import Path

def source_identity(path):
 path=Path(path).resolve();stat=path.stat()
 return [str(path),stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns]

def cached(root,stage,identity,compute,*,refresh=False):
 root=Path(root);root.mkdir(parents=True,exist_ok=True)
 digest=hashlib.sha256(json.dumps(identity,sort_keys=True,allow_nan=False).encode()).hexdigest()
 target=root/(stage+'-'+digest+'.json')
 if not refresh and target.is_file():
  try:return json.loads(target.read_text())
  except (ValueError,OSError):logging.getLogger('clipforge-cache').warning('Unreadable %s cache; recomputing',stage)
 value=compute()
 temporary=target.with_suffix('.'+uuid.uuid4().hex+'.tmp')
 try:
  temporary.write_text(json.dumps(value,allow_nan=False));temporary.replace(target)
 finally:
  if temporary.exists():temporary.unlink()
 return value

def evidence(root,path,q,regions,transcribe,extract,transcription_version,skip_speech=False,actual_version=None,word_clock=None,repair_speech=None):
 from features import VERSION
 identity=source_identity(path)
 # These are exactly the settings consumed by features.extract.
 feature_config={key:getattr(q,key) for key in ('audio_spike_db','silence_db','frame_interval')}
 cues=cached(root,'features',[identity,VERSION,feature_config,regions],lambda:extract(path,q,regions))
 # Exact digital silence can produce spurious Whisper tokens (including on a cache hit).
 # Missing measurements and quiet but audible speech must still reach ASR.
 silent=bool(cues.get('audio')) and all(t.get('rms')==0 for t in cues['audio'])
 if skip_speech or silent:
  words=[]
 elif not word_clock and not actual_version:
  words=cached(root,'speech',[identity,transcription_version],lambda:transcribe(path))
 else:
  # Keep the raw audio-local words in the cache. Validate on every read,
  # including older checkpoints, and never save a malformed model response.
  key=[identity,transcription_version]
  digest=hashlib.sha256(json.dumps(key,sort_keys=True,allow_nan=False).encode()).hexdigest()
  save=False
  try:raw=json.loads((root/('speech-'+digest+'.json')).read_text())
  except (OSError,ValueError):
   raw=transcribe(path)
   save=True
  try:
   words=word_clock(raw) if word_clock else raw
  except ValueError:
   if not repair_speech:raise
   raw=repair_speech(path)
   try:words=word_clock(raw)
   except ValueError as exc:
    raise ValueError('Transcription timing failed after decoding the audio again. '
                     'Retry from the saved segment or import a complete recording. '+str(exc)) from exc
   save=True
  if save:
   if actual_version:transcription_version[1]=actual_version()
   cached(root,'speech',key,lambda:raw,refresh=True)
 return {'words':words,'cues':cues}
