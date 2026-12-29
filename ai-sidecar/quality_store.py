"""Additive SQLite tables; existing workspace schema and files stay intact."""
import os,sqlite3,json,time,hashlib
from pathlib import Path
from quality import Quality,preset

class ClosingConnection(sqlite3.Connection):
    def __exit__(self,*args):
        try:return super().__exit__(*args)
        finally:self.close()

def group_column(db,table):
    # Older ungrouped rows keep a NULL owner. All new writes name the fields.
    def exists():
        return any(col[1]=='group_id' for col in db.execute('PRAGMA table_info('+table+')'))
    if not exists():
        try:db.execute('ALTER TABLE '+table+' ADD COLUMN group_id TEXT')
        except sqlite3.OperationalError:
            if not exists():raise

def database_path():
    return Path(os.environ.get('CLIPFORGE_DB',str(Path.home()/'Movies/ClipForge/clipforge.db')))

def readonly():
    db=sqlite3.connect(database_path().resolve().as_uri()+'?mode=ro',uri=True,timeout=2,factory=ClosingConnection)
    db.row_factory=sqlite3.Row
    return db

def connect():
    p=database_path()
    p.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(p,timeout=15,factory=ClosingConnection);db.row_factory=sqlite3.Row
    db.executescript('''CREATE TABLE IF NOT EXISTS quality_settings(scope TEXT PRIMARY KEY, config TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS quality_candidates(id TEXT PRIMARY KEY, session_id TEXT NOT NULL, original TEXT NOT NULL, state TEXT NOT NULL, asset TEXT, output TEXT, created REAL NOT NULL);
    CREATE INDEX IF NOT EXISTS quality_session ON quality_candidates(session_id,state);
    CREATE TABLE IF NOT EXISTS export_ranges(
      candidate_id TEXT NOT NULL, path TEXT NOT NULL, start REAL NOT NULL, end REAL NOT NULL,
      seconds REAL NOT NULL, PRIMARY KEY(candidate_id,path));
    CREATE TRIGGER IF NOT EXISTS preserve_quality_original BEFORE UPDATE OF original ON quality_candidates BEGIN SELECT RAISE(ABORT,'Original prediction is immutable'); END;''')
    group_column(db,"quality_candidates")
    from preferences import SCHEMA
    db.executescript(SCHEMA)
    return db

def available(path):
    try:
        return bool(path and Path(path).is_file() and Path(path).stat().st_size)
    except OSError:
        return False

def settings(scope='global'):
    with connect() as db:
        row=db.execute('SELECT config FROM quality_settings WHERE scope=?',(scope,)).fetchone()
        if row is None and scope!='global': row=db.execute('SELECT config FROM quality_settings WHERE scope="global"').fetchone()
    if not row:return Quality()
    config=json.loads(row[0])
    config.update(window=120,overlap=min(config.get('overlap',30),30))
    return Quality.model_validate(config)

def save_settings(scope,value):
    q=Quality.model_validate(value)
    q=q.model_copy(update={'window':120,'overlap':min(q.overlap,30)})
    with connect() as db: db.execute('INSERT OR REPLACE INTO quality_settings VALUES(?,?)',(scope,q.model_dump_json()))
    return q

def candidate_key(record):
    identity={k:record.get(k) for k in ('session_id','start','end','event_key','source_origin','available_end','settings','model','prompt_version','pipeline_version','detector','director')}
    if record.get('group_id'):identity['group_id']=record['group_id']
    return hashlib.sha256(json.dumps(identity,sort_keys=True,allow_nan=False).encode()).hexdigest()[:24]

def add_candidate(record,state,asset=None):
    raw=json.dumps(record,sort_keys=True,allow_nan=False)
    key=candidate_key(record)
    with connect() as db: db.execute('INSERT OR IGNORE INTO quality_candidates(id,session_id,original,state,asset,output,created,group_id) VALUES(?,?,?,?,?,?,?,?)',(key,record['session_id'],raw,state,asset,None,time.time(),record.get('group_id')))
    return key

def candidates():
    with connect() as db: rows=db.execute("SELECT * FROM quality_candidates WHERE state!='removed' ORDER BY created DESC").fetchall()
    return [dict(r)|{'original':p,'group_id':p.get('group_id')} for r in rows for p in (json.loads(r['original']),)]

def update_candidate(key,state,asset=None,output=None):
    with connect() as db: db.execute('UPDATE quality_candidates SET state=?,asset=COALESCE(?,asset),output=COALESCE(?,output) WHERE id=?',(state,asset,output,key))


def selections(session_id):
    with connect() as db:
        rows=db.execute("SELECT * FROM quality_candidates WHERE session_id=? AND state IN ('validated','ready for review','approved','exported','uploaded')",(session_id,)).fetchall()
    return [dict(r)|{'original':p,'group_id':p.get('group_id')} for r in rows for p in (json.loads(r['original']),)]

def candidate(key):
    with connect() as db:row=db.execute('SELECT * FROM quality_candidates WHERE id=?',(key,)).fetchone()
    if row:
        record=json.loads(row['original'])
        return dict(row)|{'original':record,'group_id':record.get('group_id')}


def stage_export(key, output, bundle=None):
    import social
    # Record the intended final name before the atomic move. A crash between
    # publication and indexing can then be repaired even for custom folders.
    with social.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS pending_exports(id TEXT PRIMARY KEY, path TEXT NOT NULL)')
        group_column(db,'pending_exports')
        db.execute('INSERT OR REPLACE INTO pending_exports(id,path,group_id) VALUES (?,?,?)',(key,str(output),(bundle or {}).get('group_id')))

        if bundle and 'intervals' in bundle:
            spans=bundle['intervals']
            db.execute('INSERT OR REPLACE INTO export_ranges VALUES (?,?,?,?,?)',
                       (key,str(output),spans[0][0],spans[-1][1],sum(y-x for x,y in spans)))
        if bundle:
            import editorial
            editorial.stage(db,key,output,bundle)
            social.stage(db,key,output,bundle)

def commit_export(key, output):
    import social
    with social.connect() as db:
        db.execute("UPDATE quality_candidates SET state='exported',output=? WHERE id=?",(str(output),key))
        db.execute('DELETE FROM pending_exports WHERE id=? AND path=?',(key,str(output)))

        db.execute("UPDATE social_exports SET state='ready' WHERE id=? AND path=? AND state='prepared'", (key,str(output)))
    social.wake.set()

def recover_exports():
    with connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS pending_exports(id TEXT PRIMARY KEY, path TEXT NOT NULL)')
        rows=db.execute('SELECT id,path FROM pending_exports').fetchall()
    for row in rows:
        path=Path(row['path'])
        if available(path) and path.name.startswith(row['id']+'-') and path.name.endswith('_captioned.mp4'):
            commit_export(row['id'],path)
