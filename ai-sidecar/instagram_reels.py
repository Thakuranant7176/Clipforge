"""Create a bounded, private upload copy. Never modify an approved MP4."""
from contextlib import contextmanager
from fractions import Fraction
import json
from pathlib import Path
import re
import subprocess
import tempfile

from fastapi import HTTPException
import live_capture


def caption(text):
    if not isinstance(text,str) or len(text)>2200 or len(re.findall(r'#\w+',text))>30 or len(re.findall(r'@\w+',text))>20:
        raise HTTPException(422,'Review the Instagram caption. Limit it to 2,200 characters, 30 hashtags and 20 mentions.')
    return text


def probe(path):
    try:
        data=subprocess.run([str(Path(live_capture.FFMPEG).with_name('ffprobe')),'-v','error',
            '-protocol_whitelist','file,pipe','-show_streams','-show_format','-of','json',str(path)],
            check=True,capture_output=True,timeout=60)
        info=json.loads(data.stdout)
        v,=[s for s in info['streams'] if s['codec_type']=='video']
        a,=[s for s in info['streams'] if s['codec_type']=='audio']
        duration=float(info['format']['duration'])
        if not 3<=duration<=900 or not 3<=float(v['duration'])<=900:
            raise HTTPException(422,'A Reel needs 3 seconds to 15 minutes of video. Adjust the trim and export again.')
        if not .01<=int(v['width'])/int(v['height'])<=10:
            raise HTTPException(422,'Reframe this Reel before uploading.')
        rate=Fraction(v['avg_frame_rate'])
        if abs(float(a['duration'])-float(v['duration']))>.35:
            raise HTTPException(422,'The audio and video lengths differ. Check the local export.')
        return v,a,rate,duration
    except (ValueError,TypeError,KeyError,ZeroDivisionError,OSError,subprocess.SubprocessError):
        raise HTTPException(422,'Cannot read the Reel. Re-export an MP4 with one video and one audio track.') from None


def validate(path):
    v,a,rate,duration=probe(path)
    if (path.stat().st_size>300_000_000 or v['codec_name'] not in ('h264','hevc') or
        v.get('pix_fmt') not in ('yuv420p','yuvj420p') or v.get('field_order')!='progressive' or
        not 23<=rate<=60 or v['width']>1920 or int(v.get('bit_rate',0)) not in range(1,25_000_001)
        or a['codec_name']!='aac' or int(a['sample_rate'])>48000 or a['channels'] not in (1,2)
        or not 0<int(a.get('bit_rate',0))<=132000):
        raise HTTPException(422,'This copy exceeds Instagram’s Reel limits. Export a smaller H.264 MP4 with AAC audio.')
    with path.open('rb') as video:
        header=video.read(8*1024*1024)
    moov,mdat=header.find(b'moov'),header.find(b'mdat')
    if b'ftyp' not in header[:64] or moov<0 or mdat<moov or b'elst' in header[:mdat]:
        raise HTTPException(422,'The Reel needs a fast-start MP4 without edit lists.')
    return duration


@contextmanager
def prepare(path,expected_hash):
    import social
    if social.file_hash(path)!=expected_hash:
        raise HTTPException(409,'Export changed. Review the local file first.')
    v,_,rate,duration=probe(path)
    # Rebuild only the disposable transfer file. Set closed GOP explicitly since
    # stream metadata alone cannot reliably establish GOP or peak buffer limits.
    cap=min(21500,int(283_000_000*8/duration/1000)-160)
    fps=rate if 23<=rate<=60 else (30 if rate<23 else 60)
    with tempfile.TemporaryDirectory(prefix='clipforge-reel-') as folder:
        out=Path(folder)/'upload.mp4'
        args=[live_capture.FFMPEG,'-nostdin','-v','error','-xerror','-protocol_whitelist','file,pipe',
              '-i',str(path),'-map','0:v:0','-map','0:a:0','-map_metadata','-1','-map_chapters','-1',
              '-vf',f"scale=w='min(1920,iw)':h=-2:force_divisible_by=2,setsar=1,fps={fps}",
              '-c:v','libx264','-threads','3','-preset','veryfast','-pix_fmt','yuv420p','-crf','17',
              '-maxrate',f'{cap}k','-bufsize',f'{cap}k','-flags','+cgop','-x264-params','open-gop=0',
              '-g',str(round(2*fps)),'-bf','0','-c:a','aac','-ar','48000','-ac','2','-b:a','128k',
              '-use_editlist','0','-movflags','+faststart',str(out)]
        try:
            subprocess.run(args,check=True,capture_output=True,timeout=max(120,duration*6))
        except (OSError,subprocess.SubprocessError):
            raise HTTPException(422,'Could not prepare an Instagram copy. Check disk space and the exported MP4.') from None
        if abs(validate(out)-duration)>.25 or social.file_hash(path)!=expected_hash:
            raise HTTPException(409,'Reel changed during preparation. Check the original export.')
        with out.open('rb') as stream:
            yield stream

def hosted_copy(path,expected_hash):
    """Only for Instagram Login. An operator supplies an already public copy;
    no local listener, hosting provider or browser automation is involved."""
    import hashlib
    import http.client
    import ipaddress
    import socket
    import ssl
    from urllib.parse import urlsplit
    import certifi
    validate(path)
    script='''set answer to display dialog "Instagram Login requires an already public HTTPS URL of this exact MP4. Use Unified Login for direct file uploads. No passwords, keys or temporary links." default answer "" buttons {"Cancel","Check copy"} default button "Check copy" cancel button "Cancel" with title "ClipForge · Instagram Login"
return text returned of answer'''
    try:
        prompt=subprocess.run(['/usr/bin/osascript','-e',script],capture_output=True,timeout=180,check=True)
        url=prompt.stdout.decode('ascii').strip()
        parsed=urlsplit(url)
        if (parsed.scheme!='https' or not parsed.hostname or parsed.netloc!=parsed.hostname
            or parsed.query or parsed.fragment or not re.fullmatch(r'/[a-zA-Z0-9_.~%/-]+',parsed.path)):
            raise ValueError
        # Pin a public address before opening the TLS socket. No redirects.
        ip=ipaddress.ip_address(socket.getaddrinfo(parsed.hostname,443,type=socket.SOCK_STREAM)[0][4][0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise ValueError
        ctx=ssl.create_default_context(cafile=certifi.where())
        conn=http.client.HTTPSConnection(parsed.hostname,timeout=20,context=ctx)
        try:
            with socket.create_connection((str(ip),443),timeout=20) as raw:
                conn.sock=ctx.wrap_socket(raw,server_hostname=parsed.hostname)
                conn.request('GET',parsed.path)
                response=conn.getresponse()
                if response.status!=200 or int(response.getheader('Content-Length','0'))!=path.stat().st_size:
                    raise ValueError
                digest=hashlib.sha256()
                remaining=path.stat().st_size
                while remaining:
                    chunk=response.read(min(remaining,1024*1024))
                    if not chunk:
                        raise ValueError
                    digest.update(chunk)
                    remaining-=len(chunk)
                if digest.hexdigest()!=expected_hash:
                    raise ValueError
        finally:
            conn.close()
        return url
    except (OSError,ValueError,http.client.HTTPException,subprocess.SubprocessError):
        raise HTTPException(409,'No identical public HTTPS copy verified. Use Unified Login for direct uploads.') from None
