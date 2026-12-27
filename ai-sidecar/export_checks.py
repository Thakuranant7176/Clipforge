"""Media validation before publishing FFmpeg output."""
from fractions import Fraction
import re,subprocess
import live_capture as live

class EncodingError(ValueError):pass

def source_rate(stream):
    for key in ('avg_frame_rate','r_frame_rate'):
        try:
            rate=float(Fraction(stream.get(key,'0')))
            if 1<=rate<=240:return min(rate,60)
        except (TypeError,ValueError,ZeroDivisionError):pass
    return 30

def overlap(a,b):
    return min(a.x+a.width,b.x+b.width)>max(a.x,b.x)+1e-6 and min(a.y+a.height,b.y+b.height)>max(a.y,b.y)+1e-6

def inspect(path,video,length,edit,words,expected,has_audio,*,silent_source=False,no_audio=False):
    if video.get('codec_name')!='h264' or video.get('pix_fmt') not in ('yuv420p','yuvj420p'):
        raise EncodingError('Unexpected video format.')
    if abs(source_rate(video)-float(edit.fps))>max(1,edit.fps*.03):
        raise EncodingError('Frame rate does not match the export setting.')
    if not has_audio and not no_audio:raise ValueError('Source has no audio. Check the original recording.')
    if edit.captions.enabled:
        if not words:raise ValueError('No timed speech in this selection. Review the trim or turn captions off.')
        if any(not 0<=w['start']<w['end']<=expected+.05 or not w['text'].strip() for w in words):
            raise ValueError('Review caption text and timing before exporting.')
    # Decode all packets. Scale before measuring black/silent intervals.
    check=subprocess.run([live.FFMPEG,'-nostdin','-hide_banner','-xerror','-i',str(path),
        '-vf','scale=160:-2,blackdetect=d=1:pix_th=0.05','-af','silencedetect=n=-52dB:d=1',
        '-f','null','-'],capture_output=True,timeout=max(60,length*3))
    if check.returncode:raise EncodingError('The encoded clip could not be fully decoded.')
    log=check.stderr.decode(errors='replace')
    for tag,limit,reason in [('black_duration:',.45,'black frames'),('silence_duration:',.8,'silence')]:
        seconds=sum(map(float,re.findall(tag+r'\s*([0-9.]+)',log)))
        if reason=='silence' and silent_source:continue
        if seconds>length*limit:raise ValueError(f'Check the source or trim. Detected {seconds:.1f}s of {reason}.')

