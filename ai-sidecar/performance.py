"""Read-only channel metrics. Private transfers do not count as published posts."""
import json
import threading
import time
from fastapi import APIRouter,HTTPException
from pydantic import Field
from quality import Strict
import social
import social_youtube as youtube

router=APIRouter(prefix='/social')
period=48*3600
sync_lock=threading.Lock()

def owner(db,clip,key):
    item=social.delivery(db,clip,key)
    account=social.accounts(db,[key])[0]
    if account['group_id']!=item['group_id']:
        raise HTTPException(409,'Destination ownership changed.')
    if item['group_id']:social.groups.require(db,item['group_id'])
    if item['state'] not in ('confirmed','verified'):
        raise HTTPException(409,'Verify a saved copy first.')
    return item,account

class Metrics(Strict):
    retention:int|None=Field(None,ge=0,le=100,strict=True)
    watch_seconds:int|None=Field(None,ge=0,le=86400,strict=True)
    subscribers:int|None=Field(None,ge=0,le=2**53-1,strict=True)
    views:int|None=Field(None,ge=0,le=2**53-1,strict=True)
    likes:int|None=Field(None,ge=0,le=2**53-1,strict=True)
    comments:int|None=Field(None,ge=0,le=2**53-1,strict=True)
    shares:int|None=Field(None,ge=0,le=2**53-1,strict=True)

def sample(db,item,values,source,now):
    db.execute("""INSERT INTO social_samples(clip,account,group_id,remote,source,values_json,created)
               VALUES(?,?,?,?,?,?,?)""",(item['clip'],item['account'],item['group_id'],item['remote'],source,json.dumps(values),now))

@router.post('/{clip}/{account}/posted')
def posted(clip:str,account:str):
    with social.connect() as db:
        item,user=owner(db,clip,account)
        if user['channel']:raise HTTPException(409,'Use Check YouTube to confirm publication.')
    social.confirm('Confirm posting','Confirm you published this clip on '+user['provider']+' · '+user['name']+
                   '. A saved draft does not qualify.'+(' After you rate this clip and confirm every post, its local export will be removed.' if item['cleanup'] else ''))
    with social.lock,social.connect() as db:
        owner(db,clip,account)
        db.execute('UPDATE social_deliveries SET posted=coalesce(posted,?) WHERE clip=? AND account=?',(time.time(),clip,account))
    social.wake.set()
    return {'posted':True}

@router.post('/{clip}/{account}/metrics')
def manual(clip:str,account:str,values:Metrics):
    data=values.model_dump(exclude_none=True)
    with social.lock,social.connect() as db:
        item,user=owner(db,clip,account)
        if user['channel'] or not item['posted'] or not data:
            raise HTTPException(409,'Enter available counts for a confirmed manual post.')
        previous=db.execute('''SELECT values_json FROM social_samples WHERE clip=? AND account=?
            AND group_id IS ? AND source='manual' ORDER BY id DESC LIMIT 1''',(clip,account,item['group_id'])).fetchone()
        if previous:
            data=json.loads(previous[0])|data
        sample(db,item,data,'manual',time.time())
    return {'saved':True}

@router.post('/{clip}/keep')
def keep(clip:str):
    with social.lock,social.connect() as db:
        if not db.execute("""UPDATE social_exports SET cleanup=0 WHERE id=? AND state IN ('prepared','ready','retained')""",(clip,)).rowcount:
            raise HTTPException(409,'Local copy no longer available.')
    return {'kept':True}

def sync(clip,key,forced=False):
    with sync_lock:
        with social.connect() as db:
            item,account=owner(db,clip,key)
            if not account['channel'] or account['provider']!='youtube' or not item['remote']:
                raise HTTPException(409,'This destination uses manual tracking.')
            if not forced and item['refresh_at']>time.time():return
        failure=None
        values=None
        public=False
        try:
            token=youtube.token(account)
            videos=youtube.api('videos',token,part='snippet,status,statistics',id=item['remote'])
            if len(videos)!=1 or videos[0].get('id')!=item['remote'] or videos[0]['snippet']['channelId']!=account['channel']:
                raise HTTPException(409,'Video or owner could not be verified. Check the channel in Social.')
            video=videos[0]
            public=video['status'].get('privacyStatus')=='public' and video['status'].get('uploadStatus')=='processed'
            if public:
                stats=video.get('statistics') or {}
                values={key:int(stats[field]) for key,field in (('views','viewCount'),('likes','likeCount'),('comments','commentCount')) if stats.get(field) is not None}
        except HTTPException as exc:
            failure=str(exc.detail)[:220]
        except Exception:
            failure='YouTube metrics unavailable. Check the connection, API quota and channel access.'
        now=time.time()
        with social.lock,social.connect() as db:
            current,user=owner(db,clip,key)
            if current['remote']!=item['remote'] or user['channel']!=account['channel'] or current['group_id']!=item['group_id']:
                raise HTTPException(409,'Destination changed during refresh.')
            if values is not None:sample(db,item,values,'youtube',now)
            db.execute("""UPDATE social_deliveries SET checked=?,metrics_error=?,refresh_at=?,
                      posted=CASE WHEN ? IS NOT NULL THEN posted WHEN ? THEN coalesce(posted,?) ELSE NULL END
                      WHERE clip=? AND account=?""",
                      (now,failure,now+(3600 if failure else period),failure,public,now,clip,key))
        social.wake.set()
        return {'posted':public,'error':failure}

@router.post('/{clip}/{account}/refresh')
def refresh(clip:str,account:str):
    return sync(clip,account,True)

def due():
    with social.connect() as db:
        pending=db.execute("""SELECT d.clip,d.account FROM social_deliveries d JOIN social_accounts a ON a.id=d.account
          JOIN social_exports e ON e.id=d.clip LEFT JOIN content_groups g ON g.id=d.group_id
          WHERE d.state='verified' AND a.active=1 AND a.channel IS NOT NULL AND d.remote IS NOT NULL AND a.provider='youtube'
          AND a.group_id IS d.group_id AND e.group_id IS d.group_id AND (d.group_id IS NULL OR g.archived=0)
          AND d.refresh_at<=? ORDER BY d.refresh_at LIMIT 25""",(time.time(),)).fetchall()
    for clip,key in pending:
        if social.stop.is_set():break
        try:sync(clip,key)
        except HTTPException:continue

def loop():
    while not social.stop.is_set():
        try:due()
        except Exception as exc:social.logger.error('Post metrics paused (%s)',type(exc).__name__)
        if social.stop.wait(60):return
