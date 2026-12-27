"""Low-priority public feeds. Only the selected country leaves the machine."""
import json
import logging
import re
import threading
import time
from email.utils import parsedate_to_datetime
from urllib.request import Request, build_opener
from xml.etree import ElementTree
from fastapi import APIRouter
from typing import Literal
from distribution import NoRedirect
from quality import Strict
import quality_store

router = APIRouter(prefix='/research')
wake = threading.Event()
stop = threading.Event()
guard = threading.Lock()
worker = None
HOUR = 3600
TTL = {'Google Trends':6*HOUR, 'Mastodon.social':12*HOUR}
SCHEMA = """
CREATE TABLE IF NOT EXISTS research_settings(id INTEGER PRIMARY KEY,region TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS trend_feeds(region TEXT, provider TEXT, checked REAL,
 refreshed REAL, entries TEXT, error TEXT, PRIMARY KEY(region,provider));
"""


def connect():
    db=quality_store.connect()
    db.executescript(SCHEMA)
    return db


def region(db):
    return (db.execute('SELECT region FROM research_settings WHERE id=1').fetchone() or ('IN',))[0]


def get(url,headers=None):
    request=Request(url,headers={'User-Agent':'ClipForge/0.12',**(headers or {})})
    with build_opener(NoRedirect()).open(request,timeout=8) as response:
        raw=response.read(2_000_001)
    if len(raw)>2_000_000:
        raise ValueError('Oversized feed')
    return raw


def fetch(provider,geo,now):
    if provider=='Google Trends':
        raw=get('https://trends.google.com/trending/rss?geo='+geo)
        if re.search(b'<!DOCTYPE|<!ENTITY',raw,re.I):
            raise ValueError('Unexpected XML declaration')
        items=ElementTree.fromstring(raw).findall('./channel/item')
        terms=[]
        for item in items[:80]:
            when=parsedate_to_datetime(item.findtext('pubDate')).timestamp()
            if -900<=now-when<48*HOUR:
                terms.append(item.findtext('title',''))
    else:
        items=json.loads(get('https://mastodon.social/api/v1/trends/tags?limit=40'))
        terms=[r['name'] for r in items if any(0<=now-float(h['day'])<48*HOUR and int(h['uses'])>0
                                               for h in r.get('history',[])[:2])]
    return list(dict.fromkeys(t.strip() for t in terms if re.fullmatch(r"[\w .’'-]{2,64}",t)))


def refresh():
    if not guard.acquire(blocking=False):
        return
    try:
        for provider,ttl in TTL.items():
            with connect() as db:
                geo=region(db)
                if not geo or stop.is_set():return
                row=db.execute('SELECT * FROM trend_feeds WHERE region=? AND provider=?',(geo,provider)).fetchone()
            now=time.time()
            if row and now-row['checked']<(900 if row['error'] else ttl):continue
            try:
                data=fetch(provider,geo,now)
                error=''
            except Exception:
                data=[]
                error='Feed unavailable. Using local evidence and retrying later.'
            with connect() as db:
                if region(db)==geo:
                    db.execute('INSERT OR REPLACE INTO trend_feeds VALUES(?,?,?,?,?,?)',
                               (geo,provider,now,0 if error else now,json.dumps(data),error))
    finally:
        guard.release()


@router.get('')
def status():
    with connect() as db:
        geo=region(db)
        feeds=[]
        for r in db.execute('SELECT * FROM trend_feeds WHERE region=?',(geo,)):
            fresh=0<=time.time()-r['refreshed']<TTL[r['provider']]
            feeds.append(dict(provider=r['provider'],refreshed=r['refreshed'],error=r['error'],
                              terms=json.loads(r['entries']) if fresh else []))
    return dict(region=geo,feeds=feeds)


class Settings(Strict):
    region:Literal['','IN','US','GB','CA','AU','DE','FR','BR','JP','ES','MX','ID','ZA']


@router.post('')
def configure(settings:Settings):
    with connect() as db:
        if region(db)!=settings.region:
            db.execute('DELETE FROM trend_feeds')
        db.execute('INSERT OR REPLACE INTO research_settings VALUES(1,?)',(settings.region,))
    wake.set()
    return status()


def loop():
    import scouting,creative
    while not stop.is_set():
        wake.clear()
        for task in (refresh,scouting.poll,creative.update):
            if stop.is_set():break
            try:task()
            except Exception:
                logging.getLogger('clipforge').warning('Background research deferred (%s)',task.__name__)
        wake.wait(300)


def start():
    global worker
    if worker and worker.is_alive():return
    stop.clear()
    worker=threading.Thread(name='clipforge-research',target=loop,daemon=True)
    worker.start()


def shutdown():
    stop.set()
    wake.set()
    if worker:worker.join(timeout=1)
