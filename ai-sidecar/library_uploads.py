"""Reviewed library transfers. No change to recording plans, files or predictions."""
import hashlib
import json
from pathlib import Path
import re
import time

from fastapi import APIRouter, HTTPException
from pydantic import Field

import content_groups as groups
import creator_browser
import preferences
from quality import Strict


router = APIRouter(prefix='/library')
SCHEMA = """
CREATE TABLE IF NOT EXISTS library_routes(
 clip TEXT PRIMARY KEY, group_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS library_approvals(
 clip TEXT NOT NULL, account TEXT NOT NULL, group_id TEXT NOT NULL, target TEXT NOT NULL,
 source TEXT NOT NULL, file_hash TEXT NOT NULL, copy_hash TEXT NOT NULL, scheduled REAL NOT NULL,
 created REAL NOT NULL, PRIMARY KEY(clip,account));
"""
SELECT = """SELECT c.*,l.category AS label,r.seconds AS duration,
 m.group_id AS assigned,e.group_id AS owner,e.path AS approved_path,e.posts AS approved_posts,
 e.state AS export_state,e.files AS approved_files,
 EXISTS(SELECT 1 FROM library_approvals a WHERE a.clip=c.id) AS library
 FROM quality_candidates c LEFT JOIN clip_labels l ON l.clip=c.id
 LEFT JOIN export_ranges r ON r.candidate_id=c.id AND r.path=c.output
 LEFT JOIN library_routes m ON m.clip=c.id
 LEFT JOIN social_exports e ON e.id=c.id """


class Pick(Strict):
    id: str
    revision: str


class Batch(Strict):
    group: str
    accounts: list[str] = Field(min_length=1, max_length=100)
    clips: list[Pick] = Field(min_length=1, max_length=100)
    start_at: float | None = None
    spacing_minutes: int = Field(0, ge=0, le=10080, strict=True)


class Assignment(Pick):
    group: str


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def source(row):
    return digest([row['id'],row['session_id'],row['group_id'],row['original'],row['output']])


def target(account):
    route=json.loads(account['route'])
    keys=[account['group_id'],account['provider'],account['channel'],account['ig_id'],
          account['ig_page'],route.get('selected'),route.get('identity')]
    if account['ig_method'] in ('unified','instagram'):
        keys.extend([account['ig_method'],account['ig_business']])
    return digest(keys)


def direct(account):
    return bool((account['provider']=='youtube' and account['channel']) or
                (account['provider']=='instagram' and account['ig_id'] and account['ig_status']=='connected'
                 and (not account['ig_expires_at'] or account['ig_expires_at']>time.time())))


def brand_map(db):
    return {r['id']:groups.snapshot(r) for r in db.execute(
        'SELECT * FROM content_groups WHERE archived=0 ORDER BY created')}


def route(row,record,brands):
    regions=record.get('source_regions') or {}
    split=isinstance(regions,dict) and regions.get('facecam') and regions.get('gameplay')
    category=row['label'] or record.get('category') or preferences.category_for(
        record.get('content_type'),split,record.get('title'))
    if row['group_id']!=record.get('group_id') or (
            row['export_state'] and row['group_id'] and row['owner']!=row['group_id']):
        raise HTTPException(409,'The saved group does not match this clip. Check My clips.')
    gid=row['group_id'] or row['owner'] or row['assigned']
    if not gid:
        matches=[k for k,v in brands.items() if v['name'].strip().casefold()==category.strip().casefold()]
        if len(matches)==1:
            gid=matches[0]
    return gid,category


def export_path(row):
    import social
    try:
        path=social.check_path({'id':row['id'],'path':row['output']})
        if not path.is_file() or not path.stat().st_size:
            raise ValueError
        return path
    except (OSError,TypeError,ValueError,RuntimeError):
        raise HTTPException(409,'Export unavailable. Find the original export in My clips.') from None


def previous_test(key,account):
    # Early private tests saved a receipt outside social_deliveries. Even an
    # interrupted send must be reconciled in Studio before another attempt.
    channel=account['channel']
    if not channel or not re.fullmatch(r'UC[\w-]{22}',channel) or not re.fullmatch(r'[\w-]+',key):
        return None
    path=creator_browser.SUPPORT/'ClipForge'/'private-upload-tests'/f'{key}-{channel}.json'
    if not path.is_file():
        return None
    try:
        data=json.loads(path.read_text())
        if (data['candidate']==key and data['channel']==channel and data['state']=='verified'
                and re.fullmatch(r'[\w-]{11}',data['remote'])):
            return 'verified'
    except (OSError,KeyError,TypeError,ValueError):
        pass
    return 'uncertain'


def describe(db,row,brands,accounts):
    import social
    path=export_path(row)
    info=path.stat()
    record=json.loads(row['original'])
    gid,category=route(row,record,brands)
    if gid and gid not in brands:
        return None
    if row['export_state'] and not row['owner']:
        return None  # ungrouped legacy transfers are managed in Social
    posts={}
    problem=''
    if row['export_state']:
        if row['approved_path']!=str(path) or row['export_state']!='ready':
            problem='An earlier transfer belongs to another export. Check Social.'
        elif not row['library']:
            problem='Managed by the original upload plan in Social.'
        posts=json.loads(row['approved_posts'])
    elif gid:
        posts,_=social.group_copy(db,row,brands[gid])
    tests={a['id']:state for a in accounts if a['group_id']==gid and (state:=previous_test(row['id'],a))}
    revision=digest([source(row),gid,info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,posts])
    return dict(id=row['id'],group=gid,category=category,title=record.get('title') or 'Untitled clip',
                creator=record.get('streamer') or '',path=str(path),created=info.st_mtime,
                duration=row['duration'] or max(0,(record.get('end') or 0)-(record.get('start') or 0)),
                revision=revision,posts=posts,tests=tests,problem=problem,
                movable=not row['group_id'] and not row['export_state'])


@router.get('')
def board():
    import social
    with social.connect() as db:
        brands=brand_map(db)
        accounts=db.execute('SELECT * FROM social_accounts WHERE active=1 ORDER BY created').fetchall()
        sections={gid:dict(id=gid,name=brand['name'],clips=[],accounts=[],manual=[],problem='')
                  for gid,brand in brands.items()}
        for a in accounts:
            section=sections.get(a['group_id'])
            if not section:
                continue
            try:
                groups.check_account(db,a,a['group_id'])
            except HTTPException as exc:
                section['problem']=exc.detail
            section['accounts' if direct(a) else 'manual'].append(social.present(a))
        unassigned=[]
        unavailable=0
        for row in db.execute(SELECT+" WHERE c.state='exported' AND c.output IS NOT NULL ORDER BY c.created DESC").fetchall():
            try:
                clip=describe(db,row,brands,accounts)
            except (HTTPException,OSError,ValueError,TypeError,KeyError):
                unavailable+=1
                continue
            if clip:
                (sections[clip['group']]['clips'] if clip['group'] else unassigned).append(clip)
        for section in sections.values():
            section['clips'].sort(key=lambda c:c['created'],reverse=True)
        return dict(groups=list(sections.values()),unassigned=unassigned,unavailable=unavailable)


def candidate(db,key):
    row=db.execute(SELECT+' WHERE c.id=?',(key,)).fetchone()
    if not row or row['state']!='exported' or not row['output']:
        raise HTTPException(409,'The clip is no longer a finished export. Refresh Upload.')
    return row


@router.post('/assign')
def assign(item:Assignment):
    import social
    with social.lock,social.connect() as db:
        groups.require(db,item.group)
        row=candidate(db,item.id)
        if row['group_id'] or row['export_state']:
            raise HTTPException(409,'This clip already belongs to a group or transfer.')
        clip=describe(db,row,brand_map(db),[])
        if not clip or item.revision!=clip['revision']:
            raise HTTPException(409,'The clip changed. Refresh Upload.')
        db.execute('INSERT OR REPLACE INTO library_routes(clip,group_id) VALUES(?,?)',(item.id,item.group))
    return {'assigned':True}


def approval(db,clip,account):
    return db.execute('SELECT * FROM library_approvals WHERE clip=? AND account=?',(clip,account)).fetchone()


def check_owner(db,clip,key,item):
    approved=approval(db,clip,key)
    if not approved:
        return False
    row=candidate(db,clip)
    account=db.execute('SELECT * FROM social_accounts WHERE id=? AND active=1',(key,)).fetchone()
    if (not account or account['group_id']!=approved['group_id'] or item['group_id']!=approved['group_id']
            or target(account)!=approved['target'] or source(row)!=approved['source']
            or row['output']!=item['path'] or row['group_id'] not in (None,item['group_id'])
            or json.loads(item['files']).get('.mp4')!=approved['file_hash']
            or digest(json.loads(item['posts']))!=approved['copy_hash']):
        raise HTTPException(409,'The approved clip, copy or destination changed. Check Upload before retrying.')
    return True


def selection(db,item):
    import social
    brands=brand_map(db)
    brand=groups.require(db,item.group)
    accounts=social.accounts(db,item.accounts)
    for a in accounts:
        groups.check_account(db,a,item.group)
        if not direct(a):
            raise HTTPException(409,'This account only supports manual upload. Check Social.')
    records=[]
    for pick in item.clips:
        row=candidate(db,pick.id)
        clip=describe(db,row,brands,accounts)
        if not clip or clip['group']!=item.group:
            raise HTTPException(409,'Choose clips from the selected group only.')
        if clip['problem'] or clip['revision']!=pick.revision:
            raise HTTPException(409,clip['problem'] or 'The export or its metadata changed. Refresh Upload and review it again.')
        for account in accounts:
            if account['id'] in clip['tests'] or db.execute(
                    'SELECT 1 FROM social_deliveries WHERE clip=? AND account=?',(pick.id,account['id'])).fetchone():
                raise HTTPException(409,'This clip already has an upload for that account. Check Social.')
        records.append((row,clip))
    return brand,accounts,records


@router.post('/enqueue')
def enqueue(item:Batch):
    import social
    if len({pick.id for pick in item.clips})!=len(item.clips):
        raise HTTPException(422,'Select each clip only once.')
    if item.start_at is not None and not time.time()<item.start_at<253402300800:
        raise HTTPException(422,'Choose a future local upload time.')
    with social.connect() as db:
        brand,destinations,rows=selection(db,item)
    labels=[f"YouTube · {a['name']} ({a['channel']}) · private" if a['channel'] else
            f"Instagram · @{a['username']} · temporary review" for a in destinations]
    when=time.strftime('%d %b %Y, %H:%M %Z',time.localtime(item.start_at)) if item.start_at else 'Now'
    if len(rows)>1 and item.spacing_minutes:
        when+=f' · {item.spacing_minutes} minutes apart'
    titles='\n'.join(c['posts']['youtube']['title'] if any(a['channel'] for a in destinations)
                     else c['posts']['instagram']['caption'].split('\n')[0][:100] for _,c in rows[:5])
    if len(rows)>5:
        titles+=f'\n+ {len(rows)-5} more'
    social.confirm('Confirm upload',f"{brand['name']} · {len(rows)} selected\n{titles}\n\n"+
                   '\n'.join(labels)+f'\n\n{when}\nNothing will be published. Local files stay on your Mac.')
    # Hash outside the DB transaction. Recheck the stat snapshot and all
    # identities after the system dialog, then commit the entire batch once.
    try:
        hashes={c['id']:social.file_hash(export_path(r)) for r,c in rows}
    except OSError:
        raise HTTPException(409,'A selected file is unavailable. No uploads were queued.') from None
    with social.lock,social.connect() as db:
        latest,accounts,records=selection(db,item)
        if latest['name']!=brand['name'] or list(map(target,accounts))!=list(map(target,destinations)):
            raise HTTPException(409,'A destination changed. Review the group again.')
        now=time.time()
        if item.start_at and item.start_at<=now:
            raise HTTPException(409,'The scheduled time passed before confirmation. Choose a new time.')
        db.execute('BEGIN IMMEDIATE')
        for index,(row,clip) in enumerate(records):
            key=clip['id']
            scheduled=(item.start_at or now)+index*item.spacing_minutes*60
            if source(candidate(db,key))!=source(row):
                raise HTTPException(409,'Export changed. Refresh Upload.')
            if row['export_state']:
                if json.loads(row['approved_files'])['.mp4']!=hashes[key]:
                    raise HTTPException(409,'The previously approved file changed. Check Social.')
            else:
                db.execute("""INSERT INTO social_exports(id,path,files,posts,cleanup,state,created,group_id)
                           VALUES (?,?,?,?,0,'ready',?,?)""",
                           (key,clip['path'],json.dumps({'.mp4':hashes[key]}),json.dumps(clip['posts']),now,item.group))
            for a in accounts:
                state='queued' if a['channel'] else 'ig_queued'
                db.execute("""INSERT INTO library_approvals
                         (clip,account,group_id,target,source,file_hash,copy_hash,scheduled,created)
                         VALUES(?,?,?,?,?,?,?,?,?)""",
                         (key,a['id'],item.group,target(a),source(row),hashes[key],digest(clip['posts']),scheduled,now))
                db.execute("""INSERT INTO social_deliveries(clip,account,state,due,group_id,ig_owner)
                         VALUES(?,?,?,?,?,?)""",(key,a['id'],state,scheduled,item.group,a['ig_id']))
    social.wake.set()
    return {'queued':len(records)*len(accounts),'start':item.start_at or now}


@router.post('/{clip}/{account}/cancel')
def cancel(clip:str,account:str):
    import social
    with social.lock,social.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if not approval(db,clip,account) or not db.execute("""DELETE FROM social_deliveries
                WHERE clip=? AND account=? AND state IN ('queued','ig_queued') AND attempts=0
                AND remote IS NULL AND ig_container IS NULL""",(clip,account)).rowcount:
            raise HTTPException(409,'Only a queued upload that has not started can be cancelled.')
        db.execute('DELETE FROM library_approvals WHERE clip=? AND account=?',(clip,account))
        db.execute("""DELETE FROM social_exports WHERE id=? AND cleanup=0 AND NOT EXISTS
                     (SELECT 1 FROM social_deliveries WHERE clip=?)""",(clip,clip))
    return {'cancelled':True}
