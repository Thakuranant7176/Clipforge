"""Local, consent-gated library. Research references are never audio inputs."""
import csv,hashlib,json,subprocess,time
from functools import lru_cache
from pathlib import Path
from typing import Literal
from pydantic import Field
from quality import Strict
import quality_store

MOODS=('playful','driving','tender','triumphant','tense','epic','calm','curious','warm','groove')
FORMATS={'.wav':'wav','.mp3':'mp3','.flac':'flac','.m4a':'mov','.aiff':'aiff','.ogg':'ogg'}
ROOT=Path(__file__).parent/'models'

class Options(Strict):
    enabled:bool=False
    intensity:int=Field(38,ge=0,le=100)
    genres:list[str]=Field(default_factory=list,max_length=100)
    learning:bool=False

class Import(Strict):
    path:str
    rights:Literal['owned','licensed','catalog']
    confirmed:Literal[True]
    title:str=Field('',max_length=120)
    mood:str='calm'
    genre:str=Field('',max_length=60)
    bpm:int|None=Field(None,ge=40,le=240)
    context:str=Field('',max_length=60)
    vocals:bool=False
    isrc:str=''
    license_note:str=Field('',max_length=300)
    credit:str=Field('',max_length=450)

@lru_cache(maxsize=1)
def catalog():
    with (ROOT/'music-catalog.csv').open() as f:
        return {t['isrc']:t for t in csv.DictReader(f)}

def connect():
    db=quality_store.connect()
    db.executescript('''
    CREATE TABLE IF NOT EXISTS music_tracks(id TEXT PRIMARY KEY, path TEXT, allowed INTEGER, data TEXT);
    CREATE TABLE IF NOT EXISTS music_config(name TEXT PRIMARY KEY, data TEXT);
    CREATE TABLE IF NOT EXISTS music_feedback(id INTEGER PRIMARY KEY, scope TEXT, source TEXT,
        clip TEXT, track TEXT, event TEXT, data TEXT, created REAL);
    CREATE INDEX IF NOT EXISTS music_scope ON music_feedback(scope,id);
    ''')
    return db

def read(db,key,default=None):
    row=db.execute('SELECT data FROM music_config WHERE name=?',(key,)).fetchone()
    return json.loads(row[0]) if row else default

def write(db,key,value):
    db.execute('INSERT OR REPLACE INTO music_config VALUES(?,?)',(key,json.dumps(value,allow_nan=False)))

def options(db):
    return Options.model_validate(read(db,'options',{}))

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def analyze(path):
    """First minute only. Positive flux of 10 ms RMS frames and its normalized autocorrelation."""
    import numpy as np
    import live_capture
    raw=subprocess.run([live_capture.FFMPEG,'-nostdin','-v','error','-protocol_whitelist','file,pipe',
        '-f',FORMATS[path.suffix.lower()],'-i',str(path),'-t','60','-vn','-ac','1','-ar','8000',
        '-f','f32le','pipe:1'],capture_output=True,timeout=25,check=True).stdout
    samples=np.frombuffer(raw,dtype='<f4')
    if len(samples)<32000 or not np.isfinite(samples).all():raise ValueError('Choose at least four seconds of playable audio.')
    rms=np.sqrt(np.mean(samples[:len(samples)//80*80].reshape(-1,80)**2,axis=1))
    level=float(np.sqrt(np.mean(rms**2)))
    if not .0001<level<=1:raise ValueError('Check the audio level. This file appears silent or invalid.')
    flux=np.maximum(np.diff(rms,prepend=0),0)
    flux=np.maximum(flux-np.mean(flux),0)
    power=float(flux@flux)
    corr=[float(flux[:-lag]@flux[lag:])/max(power,1e-9) for lag in range(33,121)]
    lag=33+int(np.argmax(corr))
    strength=max(corr)
    return dict(rms=level,tempo=round(6000/lag,1) if strength>.12 else None,
        pulse=round(strength,3),first_peak=float(np.argmax(flux[:min(300,len(flux))]))/100,
        brightness=float(np.mean(np.diff(np.signbit(samples)))),dynamics=float(np.std(rms)/level),
        sample_seconds=len(samples)/8000,analysis=1)

def register(item):
    p=Path(item.path).expanduser()
    if not p.is_absolute() or p.is_symlink() or not p.is_file() or p.suffix.lower() not in FORMATS or p.stat().st_size>512*1024**2:
        raise ValueError('Select a local audio file under 512 MB.')
    path=p.resolve()
    if path.suffix.lower() not in FORMATS:raise ValueError('Unsupported audio format.')
    meta=item.model_dump(exclude={'path','confirmed'})
    if item.rights=='catalog':
        entry=catalog().get(item.isrc)
        if not entry:raise ValueError('Match the file to its catalog entry first.')
        meta.update(entry,bpm=int(entry['bpm']))
    elif item.mood not in MOODS or not item.genre.strip() or not item.title.strip():
        raise ValueError('Enter a title, mood and genre.')
    elif item.rights=='licensed' and not item.license_note.strip():
        raise ValueError('Record the license or permission covering this file.')
    fingerprint=digest(path)
    with connect() as db:
        row=db.execute('SELECT data FROM music_tracks WHERE id=?',(fingerprint,)).fetchone()
    features=json.loads(row[0])['features'] if row else analyze(path)
    with connect() as db:
        db.execute('INSERT OR REPLACE INTO music_tracks VALUES(?,?,1,?)',(fingerprint,str(path),
            json.dumps(dict(meta,features=features,id=fingerprint,confirmed_at=time.time()))))
    return fingerprint

def tracks(db,allowed=False):
    return [dict(json.loads(r['data']),allowed=bool(r['allowed'])) for r in db.execute(
        'SELECT data,allowed FROM music_tracks WHERE allowed=1 OR ? ORDER BY id',(int(not allowed),))]

def resolve(track,*,preview=False):
    with connect() as db:
        row=db.execute('SELECT path,data FROM music_tracks WHERE id=? AND (allowed=1 OR ?)',(track['id'],int(preview))).fetchone()
    if not row or json.loads(row['data'])['confirmed_at']!=track['confirmed_at']:raise ValueError('Library changed')
    path=Path(row['path'])
    if not path.is_file() or path.is_symlink() or digest(path)!=track['id']:raise ValueError('File changed or missing')
    return path
