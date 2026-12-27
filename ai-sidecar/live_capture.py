from model_lab import capture_guard
"""Local live capture. Only closed segments are exposed to the clipping pipeline."""
import base64
import tempfile
from caption_track import CaptionStyle,prepare_fonts,subtitle_text
import csv
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
import re
from datetime import datetime
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
import ssl
from urllib.request import Request, urlopen
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse, urljoin

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, model_validator
import certifi
import yt_dlp
import streamlink

router = APIRouter(prefix="/live")
_sessions = {}
_lock = threading.Lock()
SUPPORT = Path(os.environ.get("CLIPFORGE_ENGINE", Path.home() / "Library/Application Support/ClipForge"))
FFMPEG = str(SUPPORT / "runtime/bin/ffmpeg")

def ffmpeg_env():
    # HLS child HTTPS requests do not inherit every input AVOption. OpenSSL
    # reads this bundle for the manifest AND nested video/audio segments.
    return {**os.environ, "SSL_CERT_FILE": certifi.where()}
_resolution_lock = threading.Lock()
_resolution_cache = {}
_youtube_retry_at = 0.0
_previews = {}
_preview_lock = threading.Lock()
_caption_pool = ThreadPoolExecutor(max_workers=1)
_caption_jobs = {}
_caption_lock = threading.Lock()


class StreamAccessError(ValueError):
    """An actionable message safe for display in the app."""


class QuietDownloaderLog:
    def debug(self, message): pass
    def warning(self, message): pass
    def error(self, message): pass


def access_issue(detail):
    # Handle provider wording and already-sanitized errors from saved checkpoints.
    text = re.sub(r'[-_\s]+', ' ', str(detail).lower())
    if any(key in text for key in ('rate limit', 'too many requests', 'http error 429', 'requests are paused')):
        return 'rate_limit'
    if any(key in text for key in ('not a bot', 'human verification', 'verify you are human',
                                   'confirm you are human', 'captcha')):
        return 'verification'
    if any(key in text for key in ('sign in', 'login required', 'private video', 'video is private', 'members only',
                                   'restricted', 'restricts this link', 'protected recording', 'confirm your age', 'verify your age',
                                   'age verification', 'members-only', 'join this channel', 'private recording', 'not available in your country')):
        return 'restricted'
    return ''


def network_error(detail):
    text=str(detail).lower()
    return isinstance(detail,(ConnectionError,TimeoutError)) or any(term in text for term in (
        'network is unreachable','network failure','network problem','network connection','network error',
        'no route to host','not connected to the internet','internet connection','connection refused',
        'connection reset','connection timed out','connection timeout','connection failure','download timed out',
        'unable to resolve','could not resolve','temporary failure','failed to resolve','name resolution',
        'nodename nor servname','name or service not known','getaddrinfo failed','read timed out',
        'remote end closed connection','connection aborted','operation timed out','broken pipe',
        'http error 502','http error 503','http error 504'))

def access_error(exc):
    message = str(exc).lower()
    issue = access_issue(message)
    if issue == 'rate_limit' or message.strip() == '429':
        global _youtube_retry_at
        _youtube_retry_at = time.monotonic() + 600
        return StreamAccessError("YouTube has rate-limited this connection. ClipForge will wait 10 minutes before another request. Retry after the pause.")
    if issue == 'verification':
        return StreamAccessError('YouTube requested a human verification check for this link. A browser sign-in cannot authorize the direct downloader.')
    if any(key in message for key in ('confirm your age','verify your age','age-restricted','age restricted','age verification')):
        return StreamAccessError('YouTube requires age verification for this video. Safari sign-in does not transfer to background clipping. Choose a permitted local recording.')
    if 'private video' in message or 'video is private' in message:
        return StreamAccessError('This YouTube video is private. Import a recording you are authorized to use.')
    if any(key in message for key in ('members-only','members only','join this channel')):
        return StreamAccessError('This YouTube video is restricted to channel members. Choose a permitted local recording.')
    if 'not available in your country' in message:
        return StreamAccessError('YouTube says this video is not available in your country.')
    if 'video unavailable' in message or 'video has been removed' in message:
        return StreamAccessError('YouTube reports that this video is unavailable. Check the link or choose a permitted recording.')
    if issue == 'restricted':
        return StreamAccessError('YouTube requires sign-in or restricted access. No more specific reason was returned. Choose an authorized recording from your Mac.')
    if 'timed out' in message or network_error(exc):
        return StreamAccessError('Temporary connection failure. Check your internet connection.')
    if "requested format is not available" in message:
        return StreamAccessError("YouTube did not offer a compatible video format. Check that the link plays in your browser and retry.")
    return StreamAccessError("YouTube did not provide playable media. Check the link and connection or choose a permitted recording.")



class Region(BaseModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    width: float = Field(gt=0.01, le=1)
    height: float = Field(gt=0.01, le=1)

    @model_validator(mode="after")
    def bounds(self):
        if self.x + self.width > 1.001 or self.y + self.height > 1.001:
            raise ValueError("The selected area must stay inside the video.")
        return self


class Regions(BaseModel):
    facecam: Region
    gameplay: Region


class PreviewRequest(BaseModel):
    recorded: bool = False
    automatic: bool = False
    local: bool = False
    url: str
    use_brave_session: bool | None = None
    brave_profile: str | None = None


class CaptionOptions(BaseModel):
    style: CaptionStyle = 'highlight'
    x: float = Field(default=50, ge=10, le=90)
    y: float = Field(default=76, ge=10, le=90)


class StartRequest(BaseModel):
    section_seconds: Literal[30, 60, 90] = 60
    captions: CaptionOptions = Field(default_factory=CaptionOptions)
    url: str
    storage_root: str
    regions: Regions | None = None
    creator_name: str = ""
    use_brave_session: bool | None = None
    brave_profile: str | None = None


LIVE_FORMAT = "best[height<=1080][protocol^=m3u8]/best[height<=1080][protocol=https]/bestvideo[height<=1080][protocol^=m3u8]+bestaudio[protocol^=m3u8]"

def resolve_stream(url, use_brave_session=False, brave_profile=None, *, refresh=False):
    # Reuse a fresh preview resolution when Start is clicked, and serialize
    # requests so several captures cannot multiply account requests.
    with _resolution_lock:
        key = (url, use_brave_session, brave_profile)
        for stale in [k for k, (ts, _) in _resolution_cache.items() if time.monotonic()-ts >= 90]:
            del _resolution_cache[stale]
        if refresh:
            _resolution_cache.pop(key, None)
        cached = _resolution_cache.get(key)
        if cached:
            return cached[1]
        result = _resolve_stream(url, use_brave_session, brave_profile)
        _resolution_cache[key] = (time.monotonic(), result)
        return result


def _resolve_stream(url, use_brave_session, brave_profile):
    host = (urlparse(url).hostname or "").lower()
    if urlparse(url).scheme != "https" or host not in {
        "youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be",
        "twitch.tv", "www.twitch.tv",
    }:
        raise ValueError("Use an HTTPS YouTube or Twitch live link.")
    if "twitch.tv" in host:
        streams = streamlink.Streamlink().streams(url)
        stream = next((streams[k] for k in ("1080p60", "1080p", "720p60", "720p", "best") if k in streams), None)
        if stream is None:
            raise ValueError("This Twitch channel has no accessible live stream.")
        return [stream.to_url()], url, {}, {"name": urlparse(url).path.strip("/").split("/")[0], "id": "twitch:" + urlparse(url).path.strip("/").split("/")[0].lower()}
    if time.monotonic() < _youtube_retry_at:
        remaining = int(_youtube_retry_at - time.monotonic()) + 1
        raise StreamAccessError(f"YouTube requests are paused after a rate limit. Retry in {remaining // 60 + 1} minutes.")
    options = {
        "quiet": True, "no_warnings": True, "noplaylist": True,
        "socket_timeout": 20, "retries": 0, "extractor_retries": 0,
        "logger": QuietDownloaderLog(),
        "js_runtimes": {"node": {"path": str(SUPPORT / "runtime/node/bin/node")}},
        # FFmpeg needs a playable manifest/direct URL, not yt-dlp fragment recipes.
        "format": LIVE_FORMAT,
    }
    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(url, download=False)
    except Exception as exc:
        raise access_error(exc) from None
    if not info or info.get("live_status") is None:
        raise ValueError("Stream metadata is unavailable.")
    if info.get("live_status") != "is_live":
        raise ValueError("This video is not live right now. Import its recording or use an active live stream.")
    if info.get("has_drm"):
        raise ValueError("This stream is protected and cannot be recorded.")
    return live_playback(info)


def live_playback(info):
    formats = info.get("requested_formats", [info])
    playback = [f["url"] for f in formats]
    if len(formats) > 1:
        master_url = formats[0].get("manifest_url")
        if not master_url:
            raise StreamAccessError("This stream has no shared audio/video playlist for synchronized capture.")
        with urlopen(Request(master_url, headers=info.get("http_headers", {})), context=ssl.create_default_context(cafile=certifi.where()), timeout=20) as response:
            lines = response.read().decode().splitlines()
        variants = []
        for index, line in enumerate(lines[:-1]):
            if line.startswith("#EXT-X-STREAM-INF:"):
                resolution = re.search(r"RESOLUTION=(\d+)x(\d+)", line)
                if resolution and int(resolution[2]) <= 1080:
                    variants.append((int(resolution[2]), line, urljoin(master_url, lines[index+1])))
        if not variants:
            raise StreamAccessError("No supported synchronized video playlist was available.")
        _, variant, video_url = max(variants, key=lambda item: item[0])
        group = re.search(r'AUDIO="([^"]+)"', variant)
        audio = [line for line in lines if line.startswith("#EXT-X-MEDIA:") and "TYPE=AUDIO" in line and group and f'GROUP-ID="{group[1]}"' in line]
        if not audio:
            raise StreamAccessError("The live playlist does not identify matching audio.")
        audio = [re.sub(r'URI="([^"]+)"', lambda m: 'URI="'+urljoin(master_url,m[1])+'"', line) for line in audio]
        playlist = "\n".join(["#EXTM3U", "#EXT-X-VERSION:6", *audio, variant, video_url, ""])
        # Keep temporary signed media URLs in memory, never in session files.
        playback = ["data:application/vnd.apple.mpegurl;base64," + base64.b64encode(playlist.encode()).decode()]
    return playback, info.get("title", "Live stream"), info.get("http_headers", {}), {"name": info.get("channel") or info.get("uploader") or "Unknown channel", "id": "youtube:" + str(info.get("channel_id") or info.get("uploader_id") or info.get("id"))}


def stop_process(session):
    process = session.get("process")
    if process and process.poll() is None:
        process.send_signal(signal.SIGINT)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def resolve_bounded(session):
    initial=session.pop('initial_playback',None)
    if initial and not session.get('attempt_generation') and not session.get('refresh_stream'):
        return initial
    timeout=max(.1,float(session.get('resolve_timeout',30)))
    script="import sys,json,live_capture as l; q=json.load(sys.stdin);\ntry: print(json.dumps({'result':l.resolve_stream(q['url'])}))\nexcept Exception as e: print(json.dumps({'error':str(e)}))"
    process=subprocess.Popen([sys.executable,'-c',script],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,cwd=str(Path(__file__).parent),start_new_session=True)
    try:
        raw,_=process.communicate(json.dumps({'url':session['url']}).encode(),timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid,signal.SIGKILL);process.wait();raise ValueError('Temporary connection timeout') from None
    result=json.loads(raw)
    if 'error' in result:raise StreamAccessError(result['error'])
    return result['result']


def record(session):
    if session.get('quality_capture'):
        from recovery import supervise
        session['recorder_active']=True
        try:supervise(session,record_once)
        except Exception as exc:
            from pipeline import error_text
            session.update(state='error',detail='Recording interrupted. '+error_text(exc),connection={'status':'Capture failed'})
            session['stop'].set()
            stop_process(session)
        finally:session['recorder_active']=False
    else:record_once(session)


def record_once(session):
    try:
        playback, title, headers, creator = resolve_bounded(session) if session.get("quality_capture") else resolve_stream(session["url"], session.get("use_brave_session", False), session.get("brave_profile"))
        session["title"] = title
        name = session.get("creator_override") or creator["name"]
        channel = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '-', name).strip(' .')[:80] or "Unknown channel"
        channel = channel.encode("utf-8")[:160].decode("utf-8", errors="ignore")
        identity = hashlib.sha256(creator["id"].encode()).hexdigest()[:10]
        archive = Path(session["storage_root"]) / session["start_date"] / (channel + "--" + identity)
        if session.get('fixed_archive'):
            archive=Path(session['fixed_archive']['folder'])
            name=session['fixed_archive']['creator']
        session["archive"] = {"folder": str(archive), "creator": name, "startedAt": session["started_at"], "sessionId": session["id"]}
        session["folder"] = str(archive / ".sessions" / session["id"] / "Recordings")
        if session["stop"].is_set():
            return
        folder = Path(session["folder"])
        if session.get("attempt_generation",0):
            folder = folder / ("reconnect-"+str(session["attempt_generation"]))
            session["folder"]=str(folder)
        folder.mkdir(parents=True, exist_ok=True)
        (folder.parent / "session.json").write_text(json.dumps({"group_id":session.get("group_id"),"url": session["url"], "title": title, "captions": session.get('captions', {}), **session["archive"]}, indent=2))
        args = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin",
                "-rw_timeout", "20000000"]
        safe_headers = {k: v for k, v in headers.items()
                        if k.lower() in ("user-agent", "referer", "origin")
                        and "\r" not in v and "\n" not in v}
        for input_index, media_url in enumerate(playback):
            args += ["-rw_timeout", "20000000"]
            if media_url.startswith("data:"):
                args += ["-f", "hls", "-protocol_whitelist", "data,http,https,tcp,tls,crypto"]
            if safe_headers:
                args += ["-headers", "".join(f"{k}: {v}\r\n" for k, v in safe_headers.items())]
            if media_url.startswith("https://"):
                args += ["-tls_verify", "1", "-ca_file", certifi.where()]
            args += ["-i", media_url]
        regions = session.get("regions")
        if regions:
            parts = []
            for name, height in (("facecam", 672), ("gameplay", 1248)):
                r = regions[name]
                parts.append(f"[{name}]crop=iw*{r['width']}:ih*{r['height']}:iw*{r['x']}:ih*{r['y']},scale=1080:{height}:force_original_aspect_ratio=decrease:flags=lanczos,pad=1080:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1[{name}out]")
            graph = "[0:v]split=2[facecam][gameplay];" + ";".join(parts) + ";[facecamout][gameplayout]vstack=inputs=2[v]"
            args += ["-filter_complex", graph, "-map", "[v]"]
        else:
            args += ["-map", "0:v:0"]
        args += ["-map", "1:a:0" if len(playback) > 1 else "0:a:0?",
                 "-c:v", "h264_videotoolbox", "-b:v", "22M", "-g", "60", "-force_key_frames", "expr:gte(t,n_forced*"+str(session.get("section_seconds",120))+")",
                 "-af", "aresample=async=1", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                 "-f", "segment",
                 *(["-segment_format_options","movflags=+frag_keyframe+empty_moov+default_base_moof"] if session.get('quality_capture') else []),
                 "-segment_time", str(session.get('section_seconds', 60)), "-reset_timestamps", "1",
                 "-segment_list", str(folder / "segments.csv"),
                 "-segment_list_type", "csv", str(folder / "part-%05d.mp4")]
        # Stream URLs can contain temporary tokens. Keep them out of saved logs.
        process = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=ffmpeg_env())
        session["process"] = process
        session["state"] = "recording"
        while process.poll() is None:
            if session["stop"].wait(1):
                break
            # The supervisor clears this deadline when bytes arrive. FFmpeg may
            # create an empty index before the first frame has ever been received.
            deadline=session.get('recovery_deadline')
            if deadline and time.monotonic()>=deadline:
                session['detail']='Recovery attempt timed out';break
            if shutil.disk_usage(folder).free < 2 * 1024**3:
                session["detail"] = "Capture stopped because disk space is low."
                break
        stop_process(session)
        if process.returncode and not session["stop"].is_set() and not session["detail"]:
            session["state"] = "error"
            session["detail"] = "The stream connection ended unexpectedly. Saved sections remain available. Start again to reconnect."
        else:
            session["state"] = "stopped"
            if not session['stop'].is_set() and not session.get('detail'):session['failure_kind']='ended'
    except Exception as exc:
        session["state"] = "error"
        message = str(exc)
        if 'not live' in message or 'no accessible live stream' in message:
            session['failure_kind']='ended'
        elif access_issue(message) or any(marker in message.lower() for marker in (
            'sign-in','sign in','restricts this link',
            'restricted','protected','rate-limit','requests are paused','https youtube','compatible video format',
        )):
            session['failure_kind']='permanent'
        else:
            session['failure_kind']='transient'
        if network_error(exc) and not access_issue(message):
            session['detail']='Temporary connection failure. Check your internet connection.'
        elif isinstance(exc, StreamAccessError) or "not live" in message or "no accessible" in message or "HTTPS YouTube" in message:
            session["detail"] = message
        else:
            session["detail"] = "Could not access this live stream. It may be offline, restricted, or require platform sign-in. Try another permitted public live link."
    finally:
        if session["state"] == "starting":
            session["state"] = "stopped"


def caption_section(job_id, source, destination, options=None, transcript_words=None):
    """Serialize local ASR/encoding; never expose a half-written final video."""
    try:
        from server import transcribe_audio, TranscribeRequest
        words = transcript_words if transcript_words is not None else transcribe_audio(TranscribeRequest(audio_path=str(source))).get("words", [])
        if not words:
            raise ValueError("No speech detected; recording remains available without captions.")
        probe = subprocess.run([str(SUPPORT / "runtime/bin/ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(source)], capture_output=True, check=True)
        stream = json.loads(probe.stdout)["streams"][0]
        width, height = stream["width"], stream["height"]
        from editing import Captions
        config = CaptionOptions.model_validate(options or {})
        track = Captions(style=config.style,x=config.x,y=min(config.y,85))
        script = subtitle_text(words,track,width,height)
        source.with_suffix('.ass').write_text(script,encoding='utf-8')
        temporary = source.parent / (source.stem + "-captioned.tmp.mp4")
        with tempfile.TemporaryDirectory(prefix='caption-',dir=source.parent) as work:
            prepare_fonts(work)
            (Path(work)/'captions.ass').write_text(script,encoding='utf-8')
            subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(source.resolve()), "-vf", "ass=captions.ass:fontsdir=fonts",
                            "-c:v", "h264_videotoolbox", "-b:v", "12M", "-c:a", "copy", "-movflags", "+faststart", str(temporary.resolve())],
                           cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True, timeout=300)
        temporary.replace(destination)
        with _caption_lock:
            _caption_jobs[job_id] = "ready"
    except Exception as exc:
        with _caption_lock:
            _caption_jobs[job_id] = str(exc) if isinstance(exc, ValueError) else "Caption processing failed; original recording preserved."


def view(session):
    chunks = []
    index = Path(session["folder"]) / "segments.csv"
    if index.exists():
        with index.open() as file:
            for row in csv.reader(file):
                if len(row) != 3:
                    continue
                try:
                    start, end = float(row[1]), float(row[2])
                    name = Path(row[0]).name
                    path = Path(session["folder"]) / name
                    archive = session.get("archive") or {}
                    root = Path(archive.get("folder", ""))
                    job_id = session["id"] + "-" + Path(name).stem
                    # Recover already-published inputs from the previous version.
                    if not path.exists() and root.is_absolute():
                        legacy = root / f"{session['id']}-{name}"
                        if legacy.is_file():
                            path = legacy
                    if path.is_file() and end > start:
                        if root.is_absolute():
                            recordings = root / "Recordings" / session["id"]
                            recordings.mkdir(parents=True, exist_ok=True)
                            visible = recordings / name
                            if not visible.exists():
                                os.link(path, visible)
                            final = root / (job_id + "_captioned.mp4")
                            with _caption_lock:
                                if job_id not in _caption_jobs:
                                    _caption_jobs[job_id] = "ready" if final.exists() else "processing"
                                    if not final.exists():
                                        _caption_pool.submit(caption_section, job_id, path, final, session.get('captions'))
                        chunks.append({"id": job_id,
                                       "path": str(path), "start": start, "end": end, "composed": bool(session.get("regions")), "archive": session.get("archive")})
                except ValueError:
                    continue
    with _caption_lock:
        statuses = [_caption_jobs.get(chunk["id"], "processing") for chunk in chunks]
    ready_files = []
    for chunk, status in zip(chunks, statuses):
        if status == 'ready' and session.get('archive'):
            output = Path(session['archive']['folder']) / (chunk['id'] + '_captioned.mp4')
            if output.is_file():
                ready_files.append({'name': output.name, 'path': str(output), 'seconds': round(chunk['end']-chunk['start'], 1)})
    try:
        free_gb = round(shutil.disk_usage(session['storage_root']).free / 1024**3, 1)
    except OSError:
        free_gb = None
    return {k: session[k] for k in ("id", "url", "title", "state", "detail")} | {"chunks": chunks, "archive": session.get("archive"),
        "ready_files": ready_files, "free_gb": free_gb, "recorded_seconds": round(sum(c['end']-c['start'] for c in chunks)),
        "captioned": statuses.count("ready"), "caption_pending": statuses.count("processing"),
        "caption_errors": list(set(s for s in statuses if s not in ("ready", "processing")))}


@router.post("/start")
@capture_guard
def start(request: StartRequest):
    root = Path(request.storage_root).expanduser()
    if not root.is_absolute():
        raise HTTPException(400, "Choose an absolute local storage folder.")
    with _lock:
        if sum(s["state"] in ("starting", "recording") for s in _sessions.values()) >= 3:
            raise HTTPException(409, "Stop a capture before starting another. Up to three are supported.")
        sid = uuid.uuid4().hex
        started = datetime.now().astimezone()
        session = {"id": sid, "url": request.url, "title": "Connecting to stream",
                   "state": "starting", "detail": "", "stop": threading.Event(),
                   "folder": str(root / "Live" / sid),
                   "storage_root": str(root.resolve()), "start_date": started.date().isoformat(), "started_at": started.isoformat(),
                   "creator_override": request.creator_name.strip(),
                   "captions": request.captions.model_dump(),
                   "section_seconds": request.section_seconds,
                   "regions": request.regions.model_dump() if request.regions else None,
                   "use_brave_session": request.use_brave_session, "brave_profile": request.brave_profile}
        _sessions[sid] = session
        threading.Thread(target=record, args=(session,), daemon=True).start()
        return view(session)


@router.get("/sessions")
def sessions():
    with _lock:
        return [view(s) for s in _sessions.values()]


@router.post('/{sid}/retry-captions')
@capture_guard
def retry_captions(sid: str):
    with _lock:
        session = _sessions.get(sid)
        if not session:
            raise HTTPException(404, 'Capture session not found.')
        current = view(session)
        with _caption_lock:
            for chunk in current['chunks']:
                status = _caption_jobs.get(chunk['id'])
                if status and status not in ('ready', 'processing'):
                    del _caption_jobs[chunk['id']]
        return view(session)


@router.post("/{sid}/stop")
def stop(sid: str):
    with _lock:
        session = _sessions.get(sid)
        if not session:
            raise HTTPException(404, "Capture session not found.")
        session["stop"].set()
    return view(session)


def stop_all():
    with _preview_lock:
        previews = list(_previews.values())
        _previews.clear()
    for preview in previews:
        stop_process(preview)
    with _lock:
        sessions = list(_sessions.values())
    for session in sessions:
        session["stop"].set()
        stop_process(session)


@router.post("/stop-all")
def shutdown_captures():
    from smart_capture import stop_all as stop_smart
    stop_smart()
    stop_all()
    return {"stopped": True}


def preview_args(playback, headers):
    if Path(playback[0]).is_absolute():return [FFMPEG,'-hide_banner','-loglevel','error','-nostdin','-i',playback[0]]
    args = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-rw_timeout", "15000000"]
    safe = {k: v for k, v in headers.items() if k.lower() in ("user-agent", "referer", "origin") and "\r" not in v and "\n" not in v}
    if safe:
        args += ["-headers", "".join(f"{k}: {v}\r\n" for k, v in safe.items())]
    if playback[0].startswith("data:"):
        args += ["-f", "hls", "-protocol_whitelist", "data,http,https,tcp,tls,crypto"]
    elif playback[0].startswith("https://"):
        args += ["-tls_verify", "1", "-ca_file", certifi.where()]
    # The bundled TLS protocol verifies by default. For in-memory HLS masters,
    # nested HTTPS requests use SSL_CERT_FILE from ffmpeg_env(). TLS options
    # cannot be supplied to the outer data protocol.
    return args + ["-i", playback[0]]


def preview_error(stderr):
    # Inspect failure categories without exposing signed URLs or browser secrets.
    message = stderr.decode(errors="replace").lower()
    if "certificate verify failed" in message:
        return "The live video TLS certificate could not be verified. Update the app certificate bundle and check the Mac date/time."
    if "403" in message or "401" in message:
        return "The platform refused the video connection. Confirm this stream plays in your browser, or import an authorized recording."
    if "429" in message:
        return str(access_error(Exception("429")))
    if "timed out" in message:
        return "The live video connection timed out. Check your connection and retry Preview."
    return "The stream link resolved, but its video could not be decoded. Try Preview again or use a downloaded recording."


@router.post("/preview")
def preview(request: PreviewRequest):
    from browser_session import apply
    apply(request)
    try:
        if request.local:
            path=Path(request.url).expanduser()
            if not path.is_absolute() or not path.is_file():raise ValueError('Choose an existing video file')
            playback,title,headers,creator=[str(path.resolve())],path.stem,{},{}
        elif request.automatic:
            from smart_capture import video_preview, stream_address
            if stream_address(request.url):
                playback,title,headers,creator=resolve_stream(request.url,request.use_brave_session,request.brave_profile)
            else:
                playback,title,headers,creator=video_preview(request)
        elif request.recorded:
            from smart_capture import video_preview
            playback, title, headers, creator = video_preview(request)
        else:
            playback, title, headers, creator = resolve_stream(request.url, request.use_brave_session, request.brave_profile)
        args = preview_args(playback, headers)
        args += ["-frames:v", "1", "-vf", "scale=960:-2", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"]
        result = subprocess.run(args, capture_output=True, timeout=45, env=ffmpeg_env())
        if result.returncode or not result.stdout:
            raise StreamAccessError(preview_error(result.stderr))
        with _preview_lock:
            # Unopened previews expire, and active feeds are time-bounded below.
            for key, item in list(_previews.items()):
                if item["expires"] < time.monotonic():
                    stop_process(item)
                    del _previews[key]
            if len(_previews) >= 3:
                raise StreamAccessError("Close another live preview before opening a new one.")
            pid = uuid.uuid4().hex
            _previews[pid] = {"playback": playback, "headers": headers, "expires": time.monotonic() + 600, "process": None}
        from auto_framing import image_regions
        try:framing=image_regions(result.stdout)
        except Exception as exc:
            import logging
            logging.getLogger('clipforge-framing').warning('Preview detection unavailable: %s',exc)
            framing={'mode':'gameplay','regions':None,'reason':'Automatic framing unavailable; choose areas manually.'}
        return {"framing":framing,"id": pid, "title": title, "image": "data:image/jpeg;base64," + base64.b64encode(result.stdout).decode()}
    except (StreamAccessError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from None
    except subprocess.TimeoutExpired:
        raise HTTPException(408, "Preview timed out while waiting for live video. Confirm the stream plays in your browser, then retry.") from None
    except Exception:
        raise HTTPException(400, "Could not open the live preview. Check your connection and browser session.") from None


@router.get("/preview/{pid}/feed")
def preview_feed(pid: str):
    with _preview_lock:
        item = _previews.get(pid)
        if not item or item["expires"] < time.monotonic():
            raise HTTPException(404, "Preview expired. Click Preview areas to reconnect.")
        if item.get("process") is not None:
            raise HTTPException(409, "This preview is already open.")
        args = preview_args(item["playback"], item["headers"])
        args += ["-an", "-t", "600", "-vf", "fps=5,scale=960:-2", "-c:v", "mjpeg", "-q:v", "5", "-f", "mpjpeg", "pipe:1"]
        process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=ffmpeg_env())
        item["process"] = process
    def frames():
        try:
            while True:
                chunk = process.stdout.read1(65536)
                if not chunk:
                    break
                yield chunk
        finally:
            stop_process(item)
            process.stdout.close()
            with _preview_lock:
                _previews.pop(pid, None)
    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=ffmpeg", headers={"Cache-Control": "no-store"})


@router.delete("/preview/{pid}")
def close_preview(pid: str):
    with _preview_lock:
        item = _previews.pop(pid, None)
    if item:
        stop_process(item)
    return {"closed": True}
