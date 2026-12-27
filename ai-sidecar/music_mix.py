"""Optional bed in the same graph for previews and final exports."""
import logging,subprocess
from pathlib import Path

def plan(record,edit,intervals,words):
    try:
        from music_library import connect,options,resolve,FORMATS
        from music_match import recommend
        if edit.music.mode=='off':return {},[]
        if edit.music.mode=='inherit':
            with connect() as db:
                if not options(db).enabled:return {},[]
        result=recommend(record,edit,intervals,words)
        track=result['selected']
        summary={k:result[k] for k in ('scene','reason','intensity','model')}
        summary.update(policy=1,track=track)
        if not track:
            if edit.music.mode=='manual' and result['intensity']:summary['warning']=result['reason']
            return summary,[]
        path=resolve(track)
        fmt=FORMATS[path.suffix.lower()]
        import live_capture
        probe=Path(live_capture.FFMPEG).with_name('ffprobe')
        length=float(subprocess.check_output([str(probe),'-v','error','-protocol_whitelist','file,pipe','-f',fmt,
            '-show_entries','format=duration','-of','default=nk=1:nw=1',str(path)],timeout=10,stderr=subprocess.DEVNULL))
        if not 3.9<=length<86400:raise ValueError('Invalid audio duration')
        summary.update(length=length,credit=track['credit'])
        return summary,['-stream_loop','-1','-protocol_whitelist','file,pipe','-f',fmt,'-i',str(path)]
    except Exception:
        logging.getLogger('clipforge-music').exception('Using the original sound')
        return {'warning':'Music unavailable. Check the allowed file and reimport if it changed.'},[]

def graph(mix,edit,has_audio):
    s=mix['scene']
    track=mix['track']
    f=track['features']
    duration=s['duration']
    cue=s['cue']
    tempo=track['bpm'] or f['tempo']
    # Move only the bed. A positive adjustment puts its transient later.
    phase=(f['first_peak']-cue)%(60/tempo) if tempo and cue is not None and f['pulse']>.12 else 0
    position=phase-edit.music.offset
    if -position>=duration-.15:raise ValueError('The track starts after this clip ends')
    delay=max(0,-position)
    start=max(0,position)
    mix.update(trim=start,delay=delay,beat_aligned=bool(tempo and cue is not None and f['pulse']>.12))
    # Conservative RMS target and absolute ceiling even for very dynamic imports.
    gain=min(3,10**((-43+21*mix['intensity']/100)/20)/f['rms'])
    envelope='1'
    if cue and cue>.65:
        if s['progression']=='build':
            envelope=f'0.35+0.65*min(1,t/{cue})'
        if s['progression'] in ('pause','build'):
            # Ramp down before the reveal, keep a gap, then return on the accent.
            envelope=f"({envelope})*clip(max(({cue}-0.38-t)/0.22,(t-{cue}+.055)/.055),0,1)"
    length=mix['length']
    # Smooth both sides of each decoded loop boundary.
    seam=f'mod(t+{position},{length})'
    if duration+position>=length:
        envelope=f'({envelope})*min(1,min({seam},{length}-{seam})/0.09)'
    fade=min(duration/4,.6)
    bed=(f'[1:a:0]aresample=48000,aformat=channel_layouts=stereo,atrim=start={start}:duration={duration},'
         f'asetpts=N/SR/TB,adelay={round(delay*1000)}:all=1,atrim=duration={duration},asetnsamples=n=480:p=0,'
         f"volume='{gain}*({envelope})':eval=frame,afade=t=in:st={delay}:d={fade},"
         f'afade=t=out:st={duration-fade}:d={fade},alimiter=limit=0.22:level=false:latency=true')
    limiter=f'alimiter=limit={10**(edit.audio.peak_limit/20)}:level=false:latency=true,aresample=48000,asetpts=N/SR/TB[mixed]'
    if not has_audio:return bed+','+limiter
    return (bed+'[bed];[aout]aformat=channel_layouts=stereo,asplit=2[original][key];'
            '[bed][key]sidechaincompress=threshold=0.025:ratio=5:attack=12:release=320:link=maximum[duck];'
            '[original][duck]amix=inputs=2:duration=first:normalize=0,'+limiter)
