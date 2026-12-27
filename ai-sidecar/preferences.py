"""Local user ratings. A rating never approves, exports or trains an adapter."""
from collections import Counter
import hashlib
import json
import time
import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import Field
from quality import Strict, Weights
import quality_store as store

router = APIRouter(prefix='/preferences')
CATEGORIES = {'Podcast':'podcast','Gaming':'gaming','Latent':'standup','Anonymous':'general'}
DIMENSIONS = list(Weights.model_fields)
SCHEMA = """
CREATE TABLE IF NOT EXISTS clip_categories(name TEXT PRIMARY KEY COLLATE NOCASE,kind TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS clip_labels(clip TEXT PRIMARY KEY,category TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS clip_ratings(id INTEGER PRIMARY KEY,clip TEXT NOT NULL,rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 10),
 note TEXT NOT NULL,export_path TEXT,evidence TEXT NOT NULL,created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS rating_latest ON clip_ratings(clip,id);
CREATE TABLE IF NOT EXISTS preference_models(id INTEGER PRIMARY KEY,body TEXT NOT NULL,created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS preference_state(id INTEGER PRIMARY KEY CHECK(id=1),enabled INTEGER NOT NULL,model INTEGER);
"""

def category_for(kind, split=False, title=''):
    # Older predictions predate content classification. Use their own saved
    # framing and title without modifying the immutable prediction.
    if not kind or kind=='auto':
        from context_ai import fallback
        kind=fallback(title or '')
        if kind=='general' and split:kind='gaming'
    return {'podcast':'Podcast','gaming':'Gaming','standup':'Latent'}.get(kind,'Anonymous')

def categories(db):
    return CATEGORIES | dict(db.execute('SELECT name,kind FROM clip_categories ORDER BY name'))

class Category(Strict):
    name: str = Field(min_length=1,max_length=42)
    kind: str = 'auto'

@router.get('/categories')
def options():
    with store.connect() as db:
        return categories(db)

@router.post('/categories')
def add_category(item: Category):
    from typing import get_args
    from quality import ContentType
    name = item.name.strip()
    with store.connect() as db:
        if not name or not name.isprintable() or name.casefold() in {c.casefold() for c in [*categories(db),'Other','Auto','Auto Detect']}:
            raise HTTPException(422,'Choose a unique category name.')
        if item.kind not in ('auto',*get_args(ContentType)):
            raise HTTPException(422,'Choose an available editing style.')
        db.execute('INSERT INTO clip_categories VALUES(?,?)',(name,item.kind))
        return categories(db)

class Review(Strict):
    rating: float | None = Field(None,strict=True,ge=1,le=10)
    note: str = Field('',max_length=2000)
    category: str | None = None
    rendition: str | None = None

def vector(detector):
    scores = detector.get('scores') or {}
    return [((scores.get(k) if scores.get(k) is not None else 50)-50)/50 for k in DIMENSIONS]

@router.post('/clips/{key}')
def review(key:str, item:Review):
    import social
    with social.lock, store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT * FROM quality_candidates WHERE id=?',(key,)).fetchone()
        if not row:
            raise HTTPException(404,'Clip unavailable.')
        p = json.loads(row['original'])
        if item.category is not None:
            if item.category not in categories(db):
                raise HTTPException(422,'Unknown category.')
            db.execute('INSERT OR REPLACE INTO clip_labels VALUES(?,?)',(key,item.category))
        if item.rating is not None:
            if item.rendition != row['output']:
                raise HTTPException(409,'The export changed. Refresh and rate the current version.')
            label = db.execute('SELECT category FROM clip_labels WHERE clip=?',(key,)).fetchone()
            evidence = {k:p.get(k) for k in ('start','end','inference','model','model_revisions','prompt_version','pipeline_version','edit','content_type','group_id','detector','source_group','session_id','score','base_score','preference_version','editorial','full_review','output_mode')}
            regions=p.get('source_regions') or {}
            evidence['category'] = label[0] if label else p.get('category') or category_for(
                p.get('content_type'),isinstance(regions,dict) and regions.get('facecam') and regions.get('gameplay'),p.get('title'))
            evidence['vector'] = vector(p.get('detector') or {})
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='pipeline_jobs'").fetchone() and row['output']:
                job = db.execute("""SELECT payload FROM pipeline_jobs WHERE kind='render'
                  AND json_extract(payload,'$.candidate_id')=? AND json_extract(result,'$.path')=?
                  ORDER BY rowid DESC LIMIT 1""",(key,row['output'])).fetchone()
                if job:
                    draft = json.loads(job[0])
                    evidence['render'] = {k:draft.get(k) for k in ('start','end','edit')}
            if 'render' not in evidence and db.execute("SELECT 1 FROM sqlite_master WHERE name='edit_revisions'").fetchone():
                rev = db.execute('SELECT body FROM edit_revisions WHERE candidate_id=? ORDER BY id DESC LIMIT 1',(key,)).fetchone()
                if rev:evidence['last_edit'] = json.loads(rev[0])
            db.execute('INSERT INTO clip_ratings(clip,rating,note,export_path,evidence,created) VALUES(?,?,?,?,?,?)',
                       (key,item.rating,(item.note.strip() if 'note' in item.model_fields_set else (db.execute('SELECT note FROM clip_ratings WHERE clip=? ORDER BY id DESC LIMIT 1',(key,)).fetchone() or [''])[0]),row['output'],json.dumps(evidence),time.time()))
    social.wake.set()
    return {'saved':True}

def state(db):
    row = db.execute('SELECT enabled,model FROM preference_state WHERE id=1').fetchone()
    return (bool(row[0]),row[1]) if row else (False,None)

def ratings(db):
    return [dict(json.loads(r[0]),rating=r[1],clip=r[2],rating_id=r[4]) | ({'category':r[3]} if r[3] else {})
            for r in db.execute("""SELECT r.evidence,r.rating,r.clip,l.category,r.id FROM clip_ratings r
             LEFT JOIN clip_labels l ON l.clip=r.clip WHERE r.id IN (SELECT MAX(id) FROM clip_ratings GROUP BY clip)""")]

def scope(group,category):
    return json.dumps([group,category])

def active(group,category):
    with store.connect() as db:
        enabled,version = state(db)
        if not enabled or not version:return None
        model = json.loads(db.execute('SELECT body FROM preference_models WHERE id=?',(version,)).fetchone()[0])
        profile = model['profiles'].get(scope(group,category))
        return dict(profile,version=version) if profile else None

def adjustment(profile,detector):
    if not profile or not profile.get('weights'):return 0.
    return float(np.clip(np.dot(vector(detector),profile['weights']),-8,8))

def style(r):
    edit = (r.get('render') or r.get('last_edit') or {}).get('edit') or {}
    return (edit.get('captions') or {}).get('style') or (r.get('edit') or {}).get('caption_style')

def evaluate(rows):
    # Entire sources stay together. A stable partition avoids shifting examples
    # between fitting and validation when additional clips are rated.
    profiles,report,drafts = {},[],{}
    for key in sorted({scope(r.get('group_id'),r['category']) for r in rows}):
        subset = [r for r in rows if scope(r.get('group_id'),r['category'])==key and (r.get('detector') or {}).get('scores')]
        train,test = [],[]
        for r in subset:
            identity = r.get('source_group') or r['session_id']
            (test if int(hashlib.sha256(identity.encode()).hexdigest(),16)%4==0 else train).append(r)
        entry = dict(category=json.loads(key)[1],group_id=json.loads(key)[0],train=len(train),test=len(test),ranking=False,editing=False)
        entry['performance']=sum('retention' in r for r in subset)
        report.append(entry)
        entry['sources']=len({r.get('source_group') or r['session_id'] for r in subset})
        if len(train)<2:continue
        x = np.array([r['vector'] for r in train])
        # Audience assistance needs examples on both sides of the split.
        use_metrics=sum('target' in r for r in train)>=8 and sum('target' in r for r in test)>=4
        entry['performance_evaluated']=use_metrics
        def target(r):
            return r.get('target',r['rating']) if use_metrics else r['rating']
        y = np.array([target(r) for r in train],float)
        weights = np.linalg.solve(x.T@x+np.eye(x.shape[1])*3,x.T@(y-y.mean()))*4
        trial = {'weights':weights.tolist()}
        # A provisional fit is never a deployable profile. Keep the holdout
        # untouched until there are enough distinct sources and comparisons.
        if np.ptp(y)>0 and np.linalg.norm(weights)>0:
            drafts[key]=trial
            entry['trained']=True
        if len(train)<8 or len(test)<4:continue
        base = np.array([r['base_score'] if r.get('base_score') is not None else r.get('score') or 0 for r in test])
        tuned = base + [adjustment(trial,r['detector']) for r in test]
        pairs = [(i,j) for i,r in enumerate(test) for j,s in enumerate(test) if target(r)>target(s)]
        def accuracy(scores):
            return sum(1. if scores[i]>scores[j] else .5 if scores[i]==scores[j] else 0. for i,j in pairs)/len(pairs)
        profile = {}
        if len(pairs)>=4:
            entry.update(before=accuracy(base),after=accuracy(tuned))
            # A new audience signal must not weaken agreement with the owner's ratings.
            human=[(i,j) for i,r in enumerate(test) for j,s in enumerate(test) if r['rating']>s['rating']]
            def hits(scores,comparisons):
                return sum((1 if scores[i]>scores[j] else .5 if scores[i]==scores[j] else 0) for i,j in comparisons)
            if entry['after']>entry['before'] and hits(tuned,human)>=hits(base,human):
                profile.update(trial)
                entry['ranking']=True
                drafts.pop(key,None)
        # Estimate caption preference separately. Require high ratings and
        # better held-out agreement than the default, with a minimum sample.
        styles = Counter(style(r) for r in train if r['rating']>=8 and style(r))
        liked = [style(r) for r in test if r['rating']>=8 and style(r)]
        if styles and len(liked)>=3:
            choice,count = styles.most_common(1)[0]
            entry.update(style_before=liked.count('highlight')/len(liked),style_after=liked.count(choice)/len(liked))
            if count>=3 and entry['style_after']>max(.5,entry['style_before']):
                profile['caption_style']=choice
                entry['editing']=True
        if profile:profiles[key]=profile
    return dict(report=report,profiles=profiles,drafts=drafts,ratings=[r['rating_id'] for r in rows])

@router.get('/learning')
def learning():
    with store.connect() as db:
        enabled,current = state(db)
        history = [dict(id=r[0],report=json.loads(r[1])['report'],created=r[2]) for r in
                   db.execute('SELECT * FROM preference_models ORDER BY id DESC')]
        count=db.execute('SELECT COUNT(DISTINCT clip) FROM clip_ratings').fetchone()[0]
        groups = dict(db.execute('SELECT id,name FROM content_groups')) if db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='content_groups'").fetchone() else {}
        for version in history:
            for row in version['report']:row['group_name']=groups.get(row.get('group_id'))
    return dict(enabled=enabled,current=current,history=history,count=count)

class Choice(Strict):
    enabled: bool
    version: int | None = None

@router.post('/learning')
def choose(item: Choice):
    with store.connect() as db:
        if item.version is not None:
            found = db.execute('SELECT body FROM preference_models WHERE id=?',(item.version,)).fetchone()
            if not found or not json.loads(found[0])['profiles']:
                raise HTTPException(409,'No validated improvement for this version.')
        db.execute('INSERT OR REPLACE INTO preference_state VALUES(1,?,?)',(item.enabled,item.version))
    return learning()

class Evaluation(Strict):
    use_performance: bool = False


@router.post('/evaluate')
def fit(options: Evaluation | None = None):
    with store.connect() as db:
        if not state(db)[0]:raise HTTPException(409,'Enable local learning first.')
        rows=ratings(db)
        if options and options.use_performance:add_performance(db,rows)
        result=evaluate(rows)
        db.execute('INSERT INTO preference_models(body,created) VALUES(?,?)',(json.dumps(result),time.time()))
    return learning()
def add_performance(db,rows):
    """Use only manually recorded outcomes of confirmed posts for the rated export.

    Keep the original rating untouched. A second target gives audience retention
    a minority vote. Never use provider API data or mix accounts across brands.
    """
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='social_samples'").fetchone():return
    samples={}
    for r in db.execute("""SELECT m.clip,m.values_json FROM social_samples m
       JOIN social_accounts a ON a.id=m.account AND a.group_id IS m.group_id AND a.active=1
       JOIN social_deliveries d ON d.clip=m.clip AND d.account=m.account AND d.group_id IS m.group_id
       JOIN social_exports e ON e.id=m.clip AND e.group_id IS m.group_id
       JOIN quality_candidates c ON c.id=m.clip AND c.group_id IS m.group_id
       JOIN clip_ratings t ON t.id=(SELECT MAX(id) FROM clip_ratings WHERE clip=m.clip)
       WHERE m.source='manual' AND a.channel IS NULL AND d.posted IS NOT NULL
       AND e.path=t.export_path AND m.id=(SELECT MAX(id) FROM social_samples
          WHERE clip=m.clip AND account=m.account AND source='manual')"""):
        data=json.loads(r['values_json'])
        if (data.get('views') or 0)<50 or data.get('retention') is None:continue
        samples.setdefault(r['clip'],[]).append(data['retention'])
    for row in rows:
        values=samples.get(row['clip'])
        if values:
            row['retention']=min(100,float(np.mean(values)))
            row['target']=.7*row['rating']+.3*(1+9*row['retention']/100)
