"""Read-only trend discovery. Only structured local recipes can influence a render."""
from datetime import datetime, timedelta, timezone
import hashlib
import html
import logging
import re
import threading
import time
from xml.etree import ElementTree
from fastapi import APIRouter, HTTPException
from pydantic import Field
from quality import Strict
import music_library as library
import research

router = APIRouter(prefix='/creative')
DAY = 86400
REFRESH = 6 * 3600
SOURCES = {
    'YouTube Shorts':'https://www.youtube.com/feeds/videos.xml?channel_id=UCBR8-60-B28hp2BmDPdntcQ',
    'YouTube music · Kworb':'https://kworb.net/youtube/trending_music.html',
    'Instagram Reels · Buffer':'https://buffer.com/resources/trending-audio-instagram/',
    'Instagram Reels · Later':'https://later.com/blog/instagram-reels-trends/',
}
YT_SEARCH='YouTube search'
# A reference can be used only for matching scene moods. Unclassified songs are listen-list entries.
STYLES = {
    'Reveal': (('playful','curious','groove'), 'pop','pause','Pause the bed before the reveal and bring the words in on the turn.'),
    'Beat cut': (('driving','epic','groove'), 'bold','build','Build to the action and align a percussion accent with the payoff.'),
    'Quiet tension': (('tense','curious'), 'entrance','build','Bring in a restrained phrase, then leave room before the reveal.'),
    'Slow build': (('calm','epic','tender','tense'), 'entrance','build','Ease the phrase in and let the music grow toward the main moment.'),
    'Warm story': (('warm','tender','calm'), 'clean','steady','Use simple white captions and keep the bed steady under the voice.'),
    'Comeback': (('triumphant','epic','driving'), 'highlight','build','Highlight the key words while the bed rises into the result.'),
    'Spoken insight': (('calm','curious'), 'podcast','steady','Use restrained podcast captions and a steady instrumental.'),
    'Groove': (('groove','playful','driving'), 'karaoke','steady','Use timed words and a syncopated backing track.'),
}
RULES = (
    (r'phonk|brazilian funk|baile funk|montagem|gaming|gtavi|gta ?6|speedrun|beat drop|action edit|car edit','Beat cut'),
    (r'plot twist|humble.brag|camera roll|joke|bait.and.switch|punchline|reveal|zoom[s]? out|prank|comedy|funny|expectation|reality','Reveal'),
    (r'funk|groove|dance|club mix|choreo|disco|remix|outfit|fashion|rhythm','Groove'),
    (r'slow.mo|slow motion|cinematic|soundtrack edit|theme song','Slow build'),
    (r'horror|suspense|creepy|mystery|scary|terrifying','Quiet tension'),
    (r'victory|comeback|football|sports|champion|challenge|running|motivation|workout|goal','Comeback'),
    (r'podcast|explained|overthinking|advice|lesson|tutorial|interview|learn','Spoken insight'),
    (r'relax|then and now|dreamy|love letters|memories|nostalgi\w*|childhood|reunion|wholesome|pets|friendship|acoustic|piano|emotional','Warm story'),
    (r'transition|before and after|transformation','Reveal'),
)
DEFAULTS={'gaming':'Beat cut','sports':'Comeback','podcast':'Spoken insight','education':'Spoken insight',
          'standup':'Reveal','reaction':'Reveal','vlog':'Groove','talking_head':'Spoken insight','entertainment':'Groove','movie':'Slow build','speech':'Spoken insight'}
guard=threading.Lock()

class Config(Strict):
    auto:bool=False
    apply:bool=False
    pin:str=Field('',pattern=r'^(?:[0-9a-f]{16})?$')

class Search(Strict):
    query:str=Field('',max_length=72)

def clean(text,limit=128):
    return ' '.join(html.unescape(re.sub(r'<[^>]*>',' ',text)).split())[:limit]

def tokens(text):
    text=re.sub(r'\bgta\s*(vi|6)\b','gta6',text.casefold())
    return set(re.findall(r'[\w]{4,}',text))-set('official video audio album music remix from original trend this that with about song edit shorts sound theme lyrics live youtube highlight first'.split())

def item(source,link,title,when,sound='',clues='',views=None,rank=None):
    title=clean(title)
    sound=clean(sound,100)
    text=' '.join((title,sound,clues[:600])).lower()
    recipe=next((key for pattern,key in RULES if re.search(r'(?<!\w)(?:'+pattern+r')(?!\w)',text)),None)
    genre=next((g for g in ['Brazilian Funk','Phonk','Funk'] if g.lower() in text),None)
    uid=hashlib.sha256((source+link).encode()).hexdigest()[:16]
    return dict(id=uid,source=source,url=link,title=title,sound=sound,published=when,genre=genre,
                style=recipe,idea=STYLES[recipe][3] if recipe else '',views=views,rank=rank)

def recent(row,now):
    return -DAY < now-row['published'] < (2*DAY if row['source']=='YouTube music · Kworb' else 35*DAY if row['source']=='Instagram Reels · Buffer' else 30*DAY)

def parse(source,data,now):
    text=data.decode('utf-8',errors='replace')
    results=[]
    if source=='YouTube Shorts':
        if re.search(r'<!DOCTYPE|<!ENTITY',text,re.I):raise ValueError('Unsafe XML')
        for entry in ElementTree.fromstring(data).findall('{*}entry'):
            link=entry.find('{*}link')
            if link is None or not re.fullmatch(r'https://www.youtube.com/shorts/[\w-]{11}',link.get('href','')):continue
            stats=entry.find('.//{*}statistics')
            when=datetime.fromisoformat(entry.findtext('{*}published')).timestamp()
            results.append(item(source,link.get('href'),entry.findtext('{*}title',''),when,
                                views=stats.get('views') if stats is not None else None))
    elif source=='YouTube music · Kworb':
        stamp=re.search(r'(\d{4}-\d\d-\d\d \d\d:\d\d) (EST|EDT)',text)
        if not stamp:return []
        tz=timezone(timedelta(hours=-5 if stamp[2]=='EST' else -4))
        when=datetime.strptime(stamp[1],'%Y-%m-%d %H:%M').replace(tzinfo=tz).timestamp()
        for m in re.finditer(r'<tr>\s*<td>(\d{1,3})</td>.{0,180}?href="/youtube/trending/video/([\w-]{11})\.html">([^<]{1,600})</a>',text):
            results.append(item(source,'https://www.youtube.com/watch?v='+m[2],m[3],when,rank=int(m[1])))
            if len(results)>=50:break
    elif source=='Instagram Reels · Buffer':
        # Only the date of the roundup is known. Avoid claiming a Reel posting date.
        for section in re.split(r'<h2\b',text)[1:5]:
            month=re.search(r'on Instagram in ([A-Za-z]+ [0-9]{4})',clean(section.split('</h2>')[0],250))
            if not month:continue
            try:when=datetime.strptime(month[1],'%B %Y').replace(tzinfo=timezone.utc).timestamp()
            except ValueError:continue
            for chunk in re.split(r'<h3\b',section)[1:25]:
                header,_,body=chunk[:16000].partition('</h3>')
                title=re.sub(r'^\d+\.\s*','',clean(header.partition('>')[2]))
                reel=re.search(r'instagram\.com/reel/([\w-]{8,18})/',body)
                if reel and title:
                    results.append(item(source,'https://www.instagram.com/reel/'+reel[1]+'/',title,when,
                                        clues=clean(body[:1400],480)))
    elif source=='Instagram Reels · Later':
        for block in re.split(r'<h3\b',text)[1:120]:
            h,sep,b=block[:10000].partition('</h3>')
            if not sep:continue
            m=re.search(r'Trend:\s*(.+?)\s*[—–-]\s*([A-Za-z]+ \d{1,2}, \d{4})',clean(h,260),re.I)
            reel=re.search(r'instagram\.com/reel/([\w-]{8,18})/',b)
            if not (m and reel):continue
            try:when=datetime.strptime(m[2],'%B %d, %Y').replace(tzinfo=timezone.utc).timestamp()
            except ValueError:continue
            plain=clean(b,1500)
            description,_,credit=plain.partition('Audio:')
            label=credit.split('Current #')[0].strip()
            results.append(item(source,'https://www.instagram.com/reel/'+reel[1]+'/',m[1],when,label,description))
    return list({r['id']:r for r in results if r['title'] and recent(r,now)}.values())

def config(db):
    return Config.model_validate(library.read(db,'creative',{}))

def cached(db,now):
    rows=[]
    feeds=[]
    for source in (*SOURCES,YT_SEARCH):
        state=library.read(db,'ideas:'+source,{})
        if not state and source==YT_SEARCH:continue
        valid=[r for r in state.get('items',[]) if recent(r,now)] if 0<=now-state.get('updated',0)<2*DAY else []
        rows.extend(valid)
        feeds.append(dict(source=source,updated=state.get('updated'),error=state.get('error',''),count=len(valid)))
    return rows,feeds

def update(force=False):
    if not guard.acquire(blocking=False):return
    try:
        for source,url in SOURCES.items():
            now=time.time()
            with library.connect() as db:
                if not force and (not config(db).auto or research.stop.is_set()):return
                old=library.read(db,'ideas:'+source,{})
            if 0<=now-old.get('checked',0)<(60 if force else 3600 if old.get('error') else REFRESH):continue
            try:
                rows=parse(source,research.get(url),now)
                if rows:state=dict(updated=now,items=rows)
                else:state=dict(old,error='No recent entries recognized. Check the source for changes.')
            except Exception as exc:
                code=getattr(exc,'code',None)
                issue='Source unavailable'+(f' (HTTP {code})' if isinstance(code,int) else '')
                state=dict(old,error=issue+'. Showing recent saved references when available.')
            with library.connect() as db:library.write(db,'ideas:'+source,dict(state,checked=now))
    finally:guard.release()

@router.get('')
def status():
    import scouting
    with library.connect() as db:
        rows,feeds=cached(db,time.time())
        settings=config(db)
        if settings.pin and not any(r['id']==settings.pin for r in rows):settings.pin=''
    with scouting.connect() as db:key=scouting.configured(db)
    return dict(items=rows,feeds=feeds,config=settings,configured=key,busy=guard.locked())

@router.post('/settings')
def save(settings:Config):
    with library.connect() as db:
        if settings.pin and not any(r['id']==settings.pin and r['style'] for r in cached(db,time.time())[0]):
            raise HTTPException(409,'That idea has expired. Refresh to choose another.')
        library.write(db,'creative',settings.model_dump())
    if settings.auto:research.wake.set()
    return status()

@router.post('/refresh')
def refresh():
    update(True)
    return status()

@router.post('/search')
def search(request:Search):
    import scouting,social_youtube
    query=' '.join(request.query.split())
    if not query:raise HTTPException(422,'Enter a public search phrase.')
    with scouting.connect() as db:
        if not scouting.configured(db):raise HTTPException(409,'Add your YouTube research key first.')
    now=datetime.now(timezone.utc)
    response=scouting.api(social_youtube.vault('public-research'),'search',part='snippet',type='video',
        q=query,videoDuration='short',order='viewCount',maxResults=20,
        publishedAfter=(now-timedelta(days=28)).strftime('%Y-%m-%dT%H:%M:%SZ'))
    rows=[]
    for video in response:
        key=video.get('id',{}).get('videoId','')
        snippet=video.get('snippet',{})
        if not re.fullmatch(r'[\w-]{11}',key):continue
        try:date=datetime.fromisoformat(snippet['publishedAt']).timestamp()
        except (KeyError,ValueError,TypeError):continue
        rows.append(item(YT_SEARCH,'https://www.youtube.com/watch?v='+key,snippet['title'],date,clues=snippet.get('description','')))
    with library.connect() as db:library.write(db,'ideas:'+YT_SEARCH,dict(items=rows,updated=now.timestamp()))
    return status()

def choose(db,scene,record):
    """Match against local semantic evidence. No video metadata is passed to a provider."""
    settings=config(db)
    if not settings.apply or not (record.get('settings') or {}).get('automatic_editing',True) or record.get('output_mode')=='highlights' or scene['avoid']:return None
    words=tokens(' '.join(str(x or '') for x in [record.get('title'),record.get('text'),
                 (record.get('detector') or {}).get('evidence'),(record.get('director') or {}).get('reason'),
                 (record.get('full_review') or {}).get('reason'),(record.get('editorial') or {}).get('reason')]))
    best=None
    now=time.time()
    for r in cached(db,now)[0]:
        key=r.get('style')
        shared=words & tokens(r['title']+' '+r['sound'])
        if key not in STYLES or scene['mood'] not in STYLES[key][0]:continue
        pinned=r['id']==settings.pin
        if not (pinned or shared or DEFAULTS.get(scene['category'])==key):continue
        score=(pinned,len(shared),r['published'],-(r['rank'] or 1000))
        if best is None or best[0]<score:best=score,r
    if not best:return None
    r=best[1]
    _,style,progression,idea=STYLES[r['style']]
    sound=r['sound'] or (r['title'] if r['rank'] or r['source'].endswith('Buffer') else '')
    return dict(id=r['id'],reference=r['url'],source=r['source'],style=r['style'],caption=style,sound=sound,
                progression=progression,genre=r['genre'],idea=idea)

def safe_choice(db,scene,record):
    try:return choose(db,scene,record)
    except Exception:
        logging.getLogger('clipforge').warning('Trend data unavailable. Keeping existing edit.')
        return None
