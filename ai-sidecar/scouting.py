"""Optional read-only YouTube watchlists. No channel grants or social destinations."""
from datetime import datetime
import json
from pathlib import Path
import re
import subprocess
import threading
import time
from urllib.parse import urlencode
import uuid
from fastapi import HTTPException
from pydantic import Field,model_validator

from quality import Strict
import research
import social
import social_youtube

router=research.router
DAY=86400
lock=threading.RLock()
SCHEMA="""
CREATE TABLE IF NOT EXISTS watch_channels(
 id TEXT PRIMARY KEY,group_id TEXT,channel TEXT,uploads TEXT,name TEXT,root TEXT,
 monitor INTEGER,created REAL,checked REAL DEFAULT 0,live_checked REAL DEFAULT 0,
 items TEXT DEFAULT '[]',problem TEXT DEFAULT '',next_check REAL DEFAULT 0, UNIQUE(group_id,channel));
CREATE TABLE IF NOT EXISTS watch_queued(
 group_id TEXT,video TEXT,source_id TEXT,created REAL,PRIMARY KEY(group_id,video));
CREATE TABLE IF NOT EXISTS watch_settings(id INTEGER PRIMARY KEY, configured INTEGER);
"""


def connect():
    db=social.connect()
    db.executescript(SCHEMA)
    return db


def configured(db):
    return bool(db.execute('SELECT 1 FROM watch_settings WHERE id=1').fetchone())


@router.post('/key')
def key_setup(remove:bool=False):
    # The webview never sees the key. No secrets in URLs, logs, argv or SQLite.
    with lock:
        if remove:
            social_youtube.vault('public-research','delete')
            with connect() as db:
                db.execute('DELETE FROM watch_settings')
                db.execute("UPDATE watch_channels SET items='[]',checked=0,monitor=0,problem='Research key removed.'")
        else:
            script='text returned of (display dialog "Enter a YouTube Data API v3 key for public channel research. Use a key restricted to this API." default answer "" with hidden answer with title "ClipForge")'
            try:
                result=subprocess.run(['/usr/bin/osascript','-e',script],capture_output=True,text=True,timeout=180)
            except (OSError,subprocess.TimeoutExpired):
                raise HTTPException(409,'Could not open the key dialog.') from None
            value=result.stdout.strip()
            if result.returncode:raise HTTPException(409,'Key setup cancelled.')
            if not re.fullmatch(r'[A-Za-z0-9_-]{25,100}',value):raise HTTPException(422,'Check the API key.')
            social_youtube.vault('public-research','write',value)
            with connect() as db:
                db.execute('INSERT OR REPLACE INTO watch_settings VALUES(1,1)')
                db.execute('UPDATE watch_channels SET next_check=0')
    research.wake.set()
    return {'configured':not remove}


def api(key,resource,**params):
    try:
        data=research.get('https://youtube.googleapis.com/youtube/v3/'+resource+'?'+urlencode(params),
                          {'X-Goog-Api-Key':key})
        return json.loads(data)['items']
    except Exception:
        raise HTTPException(409,'Channel lookup failed. Check your connection, YouTube API key and quota.') from None


class Follow(Strict):
    channel:str=Field(min_length=2,max_length=100)
    root:str=''
    monitor:bool=False
    permitted:bool=False

    @model_validator(mode='after')
    def validate_permission(self):
        if self.monitor and (not self.permitted or not Path(self.root).expanduser().is_absolute()):
            raise ValueError('Confirm clipping permission and choose an output folder.')
        return self


@router.get('/channels/{group}')
def channels(group:str):
    with connect() as db:
        social.groups.require(db,group)
        rows=db.execute("""SELECT id,channel,name,monitor,checked,items,problem FROM watch_channels
                         WHERE group_id=? ORDER BY created""",(group,)).fetchall()
        return dict(configured=configured(db),channels=[
            dict(r)|{'items':json.loads(r['items']) if r['checked']>=time.time()-2*DAY else []} for r in rows])


@router.post('/channels/{group}')
def follow(group:str,item:Follow):
    with connect() as db:
        social.groups.require(db,group)
        if not configured(db):raise HTTPException(409,'Set up a public YouTube API key first.')
    ref=item.channel.strip()
    if re.fullmatch(r'UC[\w-]{22}',ref):query={'id':ref}
    elif re.fullmatch(r'@[\w.-]{1,60}',ref):query={'forHandle':ref}
    else:raise HTTPException(422,'Enter a YouTube @handle or channel ID.')
    result=api(social_youtube.vault('public-research'),'channels',part='snippet,contentDetails',**query)
    if len(result)!=1:raise HTTPException(404,'Channel not found.')
    c=result[0]
    uploads=c['contentDetails']['relatedPlaylists']['uploads']
    with lock,connect() as db:
        social.groups.require(db,group)
        if not configured(db):raise HTTPException(409,'Configure research first.')
        if db.execute('SELECT 1 FROM watch_channels WHERE group_id=? AND channel=?',(group,c['id'])).fetchone():
            raise HTTPException(409,'Already on this watchlist. Remove it before changing modes.')
        db.execute("""INSERT INTO watch_channels(id,group_id,channel,uploads,name,root,monitor,created)
                      VALUES(?,?,?,?,?,?,?,?)""",(uuid.uuid4().hex,group,c['id'],uploads,c['snippet']['title'],
                                                    str(Path(item.root).expanduser()) if item.monitor else '',item.monitor,time.time()))
    research.wake.set()
    return channels(group)


@router.post('/channels/{group}/{watch}/remove')
def remove(group:str,watch:str):
    with lock,connect() as db:
        social.groups.require(db,group)
        db.execute('DELETE FROM watch_channels WHERE group_id=? AND id=?',(group,watch))
    return channels(group)


def queue(row,video):
    import overnight
    import smart_capture
    from directors import source_group
    group=row['group_id']
    link='https://www.youtube.com/watch?v='+video
    with lock,overnight.guard:
        with connect() as db:
            social.groups.require(db,group)
            if not configured(db) or not db.execute('SELECT 1 FROM watch_channels WHERE id=? AND monitor=1 AND group_id=?',
                                                      (row['id'],group)).fetchone():return
            if db.execute('SELECT 1 FROM watch_queued WHERE group_id=? AND video=?',(group,video)).fetchone():return
        with overnight.connect() as db:
            if db.execute('SELECT 1 FROM night_sources WHERE source=?',(source_group(link),)).fetchone():return
            empty=not db.execute("SELECT 1 FROM night_sources WHERE state IN ('queued','waiting','running')").fetchone()
        request=smart_capture.Request(url=link,source_kind='auto',processing_mode='By source',
            storage_root=row['root'],group_id=group,social_accounts=[],cleanup_uploaded=False)
        result=overnight.add(request,start_now=empty)
        with connect() as db:
            db.execute('INSERT OR IGNORE INTO watch_queued VALUES(?,?,?,?)',(group,video,result['added_id'],time.time()))


def lookup(row,key,now):
    uploads=api(key,'playlistItems',part='contentDetails',playlistId=row['uploads'],maxResults=20)
    ids=[i['contentDetails']['videoId'] for i in uploads]
    live_checked=row['live_checked']
    warning=''
    if row['monitor'] and now-live_checked>=3600:
        # Search calls have separate quotas. Uploads-only polling continues if exhausted.
        with connect() as db:
            db.execute('UPDATE watch_channels SET live_checked=? WHERE id=?',(now,row['id']))
        live_checked=now
        try:
            live=api(key,'search',part='id',channelId=row['channel'],eventType='live',type='video',maxResults=5)
        except HTTPException:
            live=[]
            warning='Live search unavailable. Checking uploads and replays. Retrying live search in an hour.'
        ids=[v['id']['videoId'] for v in live]+ids
    if not ids:return [],live_checked,warning
    items=api(key,'videos',part='snippet,contentDetails,statistics,liveStreamingDetails,status',
              id=','.join(dict.fromkeys(ids)))
    result=[]
    for v in items:
        s=v['snippet']
        if (s['channelId']!=row['channel'] or v['status']['privacyStatus']!='public'
                or not re.fullmatch(r'[A-Za-z0-9_-]{11}',v['id'])):continue
        state=s.get('liveBroadcastContent','none')
        details=v.get('liveStreamingDetails') or {}
        if state=='upcoming':continue
        live=state=='live'
        if not live and (v['status']['uploadStatus']!='processed' or
                         v['contentDetails']['duration'] in ('P0D','PT0S')):continue
        when=details.get('actualEndTime') or s['publishedAt']
        if row['monitor'] and (live or datetime.fromisoformat(when).timestamp()>=row['created']):
            queue(row,v['id'])
        result.append(dict(id=v['id'],title=s['title'],published=s['publishedAt'],
                           duration=v['contentDetails']['duration'],live=live,
                           views=v.get('statistics',{}).get('viewCount')))
    return result,live_checked,warning


def poll():
    now=time.time()
    with connect() as db:
        db.execute("DELETE FROM watch_channels WHERE group_id NOT IN (SELECT id FROM content_groups)")
        db.execute("UPDATE watch_channels SET items='[]' WHERE checked<? AND items!='[]'",(now-2*DAY,))
        if not configured(db):return
        rows=db.execute("""SELECT w.* FROM watch_channels w JOIN content_groups g ON g.id=w.group_id
                           WHERE g.archived=0 AND w.next_check<=? ORDER BY w.next_check LIMIT 12""",(now,)).fetchall()
    if not rows:return
    key=None
    for row in rows:
        if research.stop.is_set():return
        try:
            if not key:key=social_youtube.vault('public-research')
            items,last,warning=lookup(row,key,now)
            with lock,connect() as db:
                if not configured(db):return
                db.execute("""UPDATE watch_channels SET checked=?,items=?,next_check=?,problem=?,live_checked=?
                              WHERE id=?""",(now,json.dumps(items),now+(900 if row['monitor'] else DAY),warning,last,row['id']))
        except Exception as exc:
            with connect() as db:
                db.execute('UPDATE watch_channels SET next_check=?,problem=? WHERE id=?',
                    (now+900,str(exc.detail) if isinstance(exc,HTTPException) else 'Check failed. Retrying later.',row['id']))
