"""Scene policy v1. Scores are relative fits, never estimates of popularity."""
import json,re,time
from music_library import MOODS,connect,options,read,write,tracks

# Preferred tempo, energy and adjacent mood. See CHECKLIST/43_MUSIC.md.
STYLE={'playful':(112,.55,'groove'),'driving':(138,.85,'epic'),'tender':(68,.18,'calm'),
       'triumphant':(116,.73,'epic'),'tense':(90,.55,'curious'),'epic':(122,.84,'driving'),
       'calm':(76,.22,'tender'),'curious':(93,.4,'calm'),'warm':(94,.4,'calm'),'groove':(108,.6,'playful')}
BY_TYPE={'gaming':'driving','sports':'driving','standup':'playful','vlog':'groove','reaction':'playful',
         'entertainment':'groove','movie':'epic','education':'curious','podcast':'calm','speech':'calm','talking_head':'calm'}
KEYS={'tender':'heartbreak|farewell|tearful|heartbroken|mourning|sadness|goodbye|दुख',
      'tense':'mystery|scared|horror|terrifying|tension|suspense|haunted|डर',
      'playful':'punchline|hilarious|sarcasm|irony|joke|laughs?|funny|prank|मज़ाक',
      'warm':'wholesome|reunited|reunion|heartwarming|kindness|adorable',
      'triumphant':'triumph|comeback|motivation|inspiring|victory|champion|जीत',
      'epic':'battle|historic|cinematic|chase|explosion|इतिहास','curious':'discovery|experiment|mystery|psychology|reveals?',
      'driving':'speedrun|race|clutch|overtime|goal|knockout','groove':'fashion|lifestyle|outfit|dance'}
def local_time(t,origin,intervals):
    elapsed=0
    if isinstance(t,(int,float)):
        for a,b in intervals:
            if a<=origin+t<b:return round(elapsed+origin+t-a,4)
            elapsed+=b-a
    return None

def scene(record,edit,intervals,words):
    origin=record['source_origin']
    duration=sum(b-a for a,b in intervals)
    f=record.get('features') or {}
    def mapped(t):return local_time(t,origin,intervals)
    def rows(field):return [r for r in f.get(field,[]) if mapped(r.get('time')) is not None]
    def detail(key,field):return (record.get(key) or {}).get(field,'')
    cat=record.get('content_type') or 'general'
    speech=' '.join(w['text'] for w in words)
    semantic=' '.join(map(str,[record.get('title',''),detail('director','reason'),detail('detector','evidence'),
                        detail('full_review','reason'),detail('editorial','reason'),*rows('observations'),speech])).casefold()
    events=rows('events')
    audio=rows('audio')
    visual=rows('visual')
    panns=rows('panns')
    def confidence(name):
        return max([x['scores'].get(name,0) for x in panns]+[x.get('confidence',0) for x in events if x.get('event')==name]+[0])
    def matches(pattern):return bool(re.search(r'(?<!\w)(?:'+pattern+r')(?!\w)',semantic))
    pace=min(1,len(speech.split())/(duration*3.8))
    density=min(1,sum(w['end']-w['start'] for w in words)/duration)
    movement=min(1,sum(x.get('mean_pixel_change',0) for x in visual)/max(1,len(visual))/32)
    reaction=max(confidence('shout'),confidence('cheering'),confidence('impact'))
    quiet=sum(bool(x.get('silent')) for x in audio)/max(1,len(audio))
    mood=next((m for m,k in KEYS.items() if matches(k)),None)
    if confidence('laughter')>.48 and mood not in ('tender','tense'):mood='playful'
    known=mood or BY_TYPE.get(cat)
    mood=known or ('driving' if movement>.55 else 'calm')
    humor='dry' if matches('sarcastic|sarcasm|deadpan|irony') else 'reaction' if confidence('laughter')>.4 else 'verbal' if mood=='playful' else None
    bpm,energy,_=STYLE[mood]
    energy=min(1,.74*energy+.12*movement+.14*reaction+.08*pace)
    cue=mapped(detail('director','climax'))
    anchor='director' if cue is not None else None
    for field in ('events','largest_visual_changes','loudest_seconds'):
        candidates=rows(field)
        if cue is None and candidates:
            cue=mapped(max(candidates,key=lambda x:x.get('confidence',x.get('mean_pixel_change',x.get('rms',0))))['time'])
            anchor=field
    line=min(words,key=lambda w:abs(w['start']-cue)) if words and cue is not None else None
    avoid=None
    if cat=='music' or confidence('music')>.55:avoid='Existing music is likely. Keep the original mix.'
    elif matches('bereavement|funeral|tragic death|mourning|obituary'):avoid='Sensitive subject. Leave space for the speaker.'
    elif humor=='dry' or (cat=='standup' and density>.52):avoid='Preserve the pause and comic timing.'
    elif (pace>.87 or density>.87) and mood in ('calm','curious','tender'):avoid='Dense speech. Prioritize the original voice.'
    elif not known and movement<.25 and reaction<.35:avoid='Too little evidence to choose a mood.'
    context=edit.music.context.strip().casefold()
    if not context:
        context=next((tag for tag in ('diwali','holi','eid','lunar new year','carnival','christmas','halloween') if matches(tag)),'')
    return dict(mood=mood,category=cat,humor=humor,energy=round(energy,3),pace=pace,density=density,
        context=context,tempo=round(bpm+10*(movement+reaction)-7*quiet),motion=movement,quiet=quiet,
        intensity=max(pace,confidence('shout')),cue=cue,anchor=anchor,important_word_at=line and line['start'],
        duration=duration,avoid=avoid,audio_events=bool(panns),speech=bool(words),
        progression='build' if mood in ('tense','triumphant','epic') else 'pause' if mood=='playful' else 'steady')

def scope(record):
    return json.dumps([record.get('group_id'),record.get('category'),record.get('content_type')])

def embedding(s,t):
    f=t.get('features',{})
    bpm=t.get('bpm') or f.get('tempo')
    return [1.,float(not t),s['pace'],s['density'],s['motion'],s['energy'],s['quiet'],s['intensity'],
        float(s['cue'] is not None),float(t.get('vocals',False)),float(s['mood']==t.get('mood')),
        float(bool(s['context']) and s['context']==t.get('context','').casefold()),
        abs(s['tempo']-bpm)/100 if bpm else .5,f.get('pulse',0),f.get('brightness',0),
        min(f.get('dynamics',0),3)/3,*(float(t.get('mood')==m) for m in MOODS),
        *(float(s['mood']==m) for m in MOODS)]

def rank(s,t,settings,model):
    mood=s['mood']
    if not t:
        fit=.99 if s['avoid'] else .48+.15*s['density']
        reason=s['avoid'] or 'Keep the source sound and natural pauses.'
    else:
        same=t['mood']==mood
        bpm=t.get('bpm') or t['features']['tempo']
        match=1-min(1,abs(bpm-s['tempo'])/65) if bpm else .4
        energy=1-abs(STYLE[t['mood']][1]-s['energy'])
        context=t.get('context','').strip().casefold()
        cultural=(.11 if context==s['context'] else -.44) if context else 0
        speech=t['vocals'] and s['speech']
        fit=(.38 if same else .23 if t['mood']==STYLE[mood][2] or (mood=='driving' and t['genre'] in ('Funk','Phonk')) else .02)+.21*match+.18*energy+.08
        fit+=cultural+(.06 if t['genre'] in settings.genres else 0)-(.37 if speech else 0)
        if s['cue'] and t['features']['pulse']>.2:fit+=.04
        if s['progression']=='build':fit+=.05*min(1,t['features']['dynamics'])
        reason=f"{t['mood'].capitalize()} for a {mood} scene · "+(f"{bpm} BPM, target {s['tempo']}" if bpm else 'uncertain tempo')
        idea=s.get('inspiration')
        if idea:
            genres={'Beat cut':('Brazilian Funk','Phonk'),'Groove':('Funk','Brazilian Funk'),
                    'Spoken insight':('Podcast','Ambient','Electronic'),'Quiet tension':('Suspense','Minimal','Electronic'),
                    'Slow build':('Cinematic','Felt piano','Ambient'),
                    'Reveal':('Funk','Comedy','Jazz'),'Warm story':('Piano','Felt piano','Acoustic'),'Comeback':('Sport','Cinematic','Phonk')}
            # A matching title is an extra fit cue only. The allowed library remains the sole input.
            title=' '.join(t['title'].casefold().split())
            if len(title)>=6 and title in [part.strip() for part in re.split(r' [–—-] | \(',idea['sound'].casefold())]:
                fit+=.10
                reason+=' · matching title in library'
            if t['genre'] in genres.get(idea['style'],()) or t['genre']==idea['genre']:
                fit+=.08 if idea['genre']!=t['genre'] else .15
                reason+=' · '+idea['style']+' reference'
        if speech:reason+=' · vocals may mask speech'
        if cultural:reason+=' · matching context' if cultural>0 else ' · different cultural context'
    vector=embedding(s,t)
    delta=sum(a*b for a,b in zip(vector,model['weights'])) if model else 0.
    confidence=round(100*max(0,min(1,fit+max(-.22,min(.22,delta)))))
    return dict(id=t.get('id'),title=t.get('title','No music'),confidence=confidence,reason=reason,
                baseline=max(0,min(1,fit)),vector=vector)

def recommend(record,edit,intervals,words):
    s=scene(record,edit,intervals,words)
    with connect() as db:
        config=options(db)
        model=read(db,'rank:'+scope(record)) if config.learning else None
        library=tracks(db,True)
        from creative import safe_choice
        idea=safe_choice(db,s,record) if edit.music.mode in ('inherit','auto') else None
        if idea:
            s['progression']=idea['progression']
            s['inspiration']=idea
    choices=sorted([rank(s,t,config,model) for t in library],key=lambda x:-x['confidence'])
    dry=rank(s,{},config,model)
    preferred=choices[0] if choices and not s['avoid'] and choices[0]['confidence']>max(59,dry['confidence']) else dry
    opt=edit.music
    selected=preferred['id']
    intensity=opt.intensity if opt.intensity is not None else config.intensity
    reason=preferred['reason'] if library else 'No allowed tracks. Import audio in Music settings.'
    if opt.mode=='manual':
        selected=opt.track
        reason='Manual selection'
    if opt.mode=='off' or (opt.mode=='inherit' and not config.enabled) or intensity==0:
        selected=None
        reason='Music is off.'
    track=next((t for t in library if t['id']==selected),None)
    if opt.mode=='manual' and not track:reason='Track unavailable or disabled. Using source audio.'
    return dict(scene=s,choices=choices[:3],recommended=preferred,selected=track,reason=reason,intensity=intensity,
                model=model and model['version'],examples=choices+[dry],library=library)

def train(db,group):
    """Ridge on residuals. Latest judgment per pair, whole sources held out by stable hash."""
    import numpy as np
    rows=db.execute('SELECT * FROM music_feedback WHERE scope=? ORDER BY id',(group,))
    pairs={}
    for r in rows:
        data=json.loads(r['data'])
        if data['rating'] is not None:pairs[r['clip'],r['track']]=(r['source'],data)
    sources=sorted({x for x,_ in pairs.values()})
    if len(sources)<5 or len(pairs)<20:return 'Need 20 rated pairs from at least five different sources.'
    # Stable partition even as further examples arrive.
    import hashlib
    test={x for x in sources if hashlib.sha256(x.encode()).digest()[0]<64}
    if not test or len(test)==len(sources):return 'Need additional independent sources for validation.'
    def arrays(check):
        subset=[d for x,d in pairs.values() if (x in test)==check]
        return (np.array([d['vector'] for d in subset]),np.array([d['baseline'] for d in subset]),
                np.array([d['rating'] for d in subset]))
    x,b,y=arrays(False)
    v,base,target=arrays(True)
    if len(v)<4 or len(x)<12 or any(min(t)>.4 or max(t)<.6 for t in (y,target)):
        return 'Need both positive and negative ratings in training and held-out sources.'
    weights=np.linalg.solve(x.T@x+5*np.eye(x.shape[1]),x.T@(y-b))
    def error(w):return float(np.mean((np.clip(base+np.clip(v@w,-.22,.22),0,1)-target)**2))
    old=read(db,'rank:'+group)
    baseline=error(np.zeros(len(weights)))
    result=error(weights)
    improved=result+.002<min(baseline,error(old['weights']) if old else baseline)
    if improved:write(db,'rank:'+group,dict(version=time.time_ns(),weights=weights.tolist(),mse=result,baseline=baseline))
    return f"{len(x)} training, {len(v)} held out. Mean squared error {baseline:.4f} → {result:.4f}. "+('Applied locally.' if improved else 'No change.')
