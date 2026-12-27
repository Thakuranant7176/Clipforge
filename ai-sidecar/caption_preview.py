"""Short, muted, local libass preview. Does not enqueue, export or publish media."""
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Literal
from fastapi import HTTPException, Response
from pydantic import Field
from caption_track import prepare_fonts, subtitle_text
from editing import Captions, remap_words, validate_plan
from quality import Strict

_preview_lock = threading.Lock()
SAMPLE = ['Every','moment','tells','a','story.']

class CaptionSample(Strict):
    captions: Captions
    resolution: Literal['1080x1920','720x1280','1280x720','1920x1080','720x720','1080x1080']

def excerpt(intervals, position, limit=4.):
    """Return visible spans in source seconds and their offset in the edited file."""
    offset = 0.
    result = []
    remaining = limit
    for start, end in intervals:
        if position>=end:
            offset += end-start
            continue
        if position>start:
            offset += position-start
            start = position
        length = min(remaining,end-start)
        if length>0:
            result.append((start,start+length))
        remaining -= length
        if remaining<.0001:
            break
    if not result or limit-remaining<.1:
        raise ValueError('Move the playhead before the end of the clip to preview captions.')
    return result,offset

def _sample(request):
    width,height = map(int, request.resolution.split('x'))
    words = [dict(start=i*.70,end=(i+1)*.70,text=w) for i,w in enumerate(SAMPLE)]
    inputs = ['-f','lavfi','-i',f'color=c=0x17263c:s={width}x{height}:r=24:d=4']
    return inputs,'[0:v]ass=captions.ass:fontsdir=fonts,format=yuv420p[video]',subtitle_text(words,request.captions,width,height),4.

def _clip(request,row):
    from smart_capture import media_info
    from render_engine import output_dimensions,filter_graph,remap_layout,source_rate
    record = row['original']
    edit = request.edit
    intervals = validate_plan(edit,request.start,request.end,record)
    spans,offset = excerpt(intervals,request.position)
    length = sum(b-a for a,b in spans)
    origin = record['source_origin']
    raw = [w.model_dump() for w in request.words] if request.words is not None else record['transcript']
    words = remap_words(raw,origin,intervals)
    if not edit.captions.enabled or not any(w['end']>offset and w['start']<offset+length for w in words):
        raise ValueError('There are no captions here. Move the playhead to speech and enable captions.')
    path = Path(row['asset'])
    _,streams = media_info(path)
    video = next(v for v in streams if v['codec_type']=='video')
    if edit.fps=='source':
        edit.fps = round(source_rate(video),5)
    width,height = output_dimensions(edit,record,video)
    timeline = remap_layout(record,spans,edit.fps,edit.focus_overrides) if edit.layout=='follow' else None
    # Preserve the complete track's page breaks and the elapsed portion of
    # in-progress animations, even when seeking into the middle of a sentence.
    track = subtitle_text(words,edit.captions,width,height)
    seek = spans[0][0]
    graph = filter_graph(edit,spans,seek,width,height,False,words,timeline,
                        source_size=(video['width'],video['height']),caption_offset=offset)
    inputs = ['-ss',f'{seek-origin:.8f}','-t',f'{spans[-1][1]-seek:.8f}','-i',str(path.resolve())]
    return inputs,graph,track,length

def render_caption_preview(request,row=None):
    from live_capture import FFMPEG,ffmpeg_env
    if not _preview_lock.acquire(blocking=False):
        raise HTTPException(409,'Another caption preview is rendering. Try again in a moment.')
    try:
        inputs,graph,track,length = _sample(request) if row is None else _clip(request,row)
        with tempfile.TemporaryDirectory(prefix='clipforge-caption-') as folder:
            work = Path(folder)
            prepare_fonts(work)
            (work/'captions.ass').write_text(track,encoding='utf-8')
            # Cap both time and encoder concurrency. Full-resolution composition
            # precedes downsampling for playback in the small preview panel.
            graph += ";[video]scale=w='min(960,iw)':h='min(960,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2[check]"
            subprocess.run([FFMPEG,'-nostdin','-hide_banner','-loglevel','error','-threads','2',*inputs,
                            '-filter_complex_threads','2','-filter_complex',graph,'-map','[check]',
                            '-an','-t',f'{length:.8f}','-c:v','libx264','-pix_fmt','yuv420p',
                            '-preset','veryfast','-crf','17','-threads','2','-movflags','+faststart','check.mp4'],
                           cwd=work,env=ffmpeg_env(),capture_output=True,timeout=45,check=True)
            return Response((work/'check.mp4').read_bytes(),media_type='video/mp4',headers={'Cache-Control':'no-store'})
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    except (OSError,subprocess.SubprocessError,StopIteration):
        raise HTTPException(422,'The exact preview could not render. Check the source and try a different playhead position.') from None
    finally:
        _preview_lock.release()
