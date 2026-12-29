"""Clocks for normalized excerpts. Track timestamps are relative to the first media PTS.

An excerpt's source origin is supplied by the capture ledger or the requested
recording range. Neither container padding nor AAC priming advances that clock.
"""
from __future__ import annotations
import json
import math
from pathlib import Path
import subprocess
import tempfile
import live_capture as live


class MediaTimingError(ValueError):
    """Invalid or incomplete media. Keep the inputs and the last valid checkpoint."""


def media_info(path):
    result = subprocess.run([str(live.SUPPORT/'runtime/bin/ffprobe'), '-v','error','-show_streams',
        '-show_format','-of','json',str(path)], capture_output=True, check=True, timeout=30)
    info = json.loads(result.stdout)
    try:
        duration = float(info['format']['duration'])
        streams = info['streams']
    except (TypeError, ValueError, KeyError) as exc:
        raise MediaTimingError('Cannot read the recording clock. Retry with a complete recording.') from exc
    if not math.isfinite(duration) or duration <= 0:
        raise MediaTimingError('The recording has no usable duration.')
    return duration, streams


def _track(streams, kind):
    return next((s for s in streams if s.get('codec_type') == kind and
                 not s.get('disposition', {}).get('attached_pic')), None)


def track_span(streams, duration, kind, *, require_track_clock=False):
    """Start and end of the selected track on the common local A/V clock."""
    tracks = [s for k in ('video', 'audio') if (s := _track(streams, k))]
    stream = _track(streams, kind)
    if not stream:
        return None
    try:
        starts = [float(s.get('start_time', 0)) for s in tracks]
        start = float(stream.get('start_time', 0)) - min(starts)
        if stream.get('duration') not in (None, 'N/A'):
            length = float(stream['duration'])
        elif tag := (stream.get('tags') or {}).get('DURATION'):
            # FFmpeg Matroska muxers write the last packet end on the PTS
            # clock. Do not count the track's start offset a second time.
            hours, minutes, seconds = str(tag).split(':')
            if not (int(hours) >= 0 and 0 <= int(minutes) < 60 and 0 <= float(seconds) < 60):
                raise ValueError('Invalid Matroska duration')
            length = int(hours)*3600 + int(minutes)*60 + float(seconds) - min(starts) - start
        elif require_track_clock:
            return None
        else:
            length = duration - start
    except (TypeError, ValueError, OverflowError) as exc:
        raise MediaTimingError(f'Invalid {kind} timestamp metadata. Retry with a complete recording.') from exc
    if not all(math.isfinite(t) for t in [*starts, start, length]) or length <= 0:
        raise MediaTimingError(f'Invalid {kind} track duration. Retry with a complete recording.')
    return start, start + length


def video_span(streams, duration):
    span = track_span(streams, duration, 'video')
    if span is None:
        raise MediaTimingError('The segment has no video track. Retry the missing range or import a complete recording.')
    return span


def check_part(path, expected=None, *, allow_partial_video=False):
    """Reject short tracks even if container duration happens to be correct.

    The first pass may still transcribe a range with partial visual coverage.
    Never use that exception to authorize a trim, join, or rendered clip.
    """
    try:
        duration, streams = media_info(path)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        raise MediaTimingError('Segment unreadable. Retry the missing range or import a complete recording.') from exc
    expected = duration if expected is None else expected
    if not math.isfinite(expected) or expected <= 0 or abs(duration - expected) > .15:
        raise MediaTimingError(f'Segment duration mismatch ({duration:.3f}s, expected {expected:.3f}s). Retry this range.')
    video = video_span(streams, duration)
    audio = track_span(streams, duration, 'audio')
    if audio and (audio[0] > .12 or abs(audio[1] - expected) > .15):
        raise MediaTimingError('Audio does not cover this segment. Retry this range or import a complete recording.')
    if (video[0] > .12 or abs(video[1] - expected) > .15) and not (audio and allow_partial_video):
        raise MediaTimingError(f'Incomplete picture, video covers {video[0]:.2f}–{video[1]:.2f}s of {expected:.2f}s. '
                               'Retry this range or import a complete recording.')
    return duration, streams


def _signature(streams):
    return tuple(tuple(s.get(k) for k in ('codec_type','codec_name','width','height','pix_fmt',
                 'time_base','sample_rate','channels')) for s in streams if s.get('codec_type') in ('video','audio'))


def join_parts(paths, target, expected_durations):
    """Join only contiguous, pre-validated parts from one capture generation.

    A caller must check source continuity before invoking this function. Relative
    aliases keep user paths out of the concat script. Only install the validated
    result. Flash cuts in wall-clock time must never be used to hide a gap.
    """
    from smart_capture import ffmpeg
    paths = [Path(p).resolve() for p in paths]
    target = Path(target).resolve()
    durations = list(expected_durations)
    if not paths or len(paths) != len(durations) or target in paths:
        raise MediaTimingError('Invalid segment list for this excerpt. Check source coverage.')
    streams = [check_part(p, length)[1] for p, length in zip(paths, durations)]
    audio = [bool(_track(s,'audio')) for s in streams]
    if any(audio) and not all(audio):
        raise MediaTimingError('Audio is missing in part of this passage. Retry from a complete recording.')
    with tempfile.TemporaryDirectory(dir=target.parent, prefix='join-') as temp:
        folder = Path(temp)
        entries = []
        for i, (p, length) in enumerate(zip(paths, durations)):
            alias = folder / f'{i}.mp4'
            alias.symlink_to(p)
            entries.append(f'file {alias.name}\nduration {length:.9f}\n')
        (folder/'list.txt').write_text(''.join(entries))
        total = math.fsum(durations)
        output = folder/'joined.mp4'
        def finish():
            _, tracks = check_part(output, total)
            if audio[0] and not _track(tracks,'audio'):
                raise MediaTimingError('The joined passage lost its audio track. Retry the retained media.')
            output.replace(target)
            return target

        if all(_signature(s) == _signature(streams[0]) for s in streams):
            try:
                ffmpeg(['-f','concat','-safe','1','-i','list.txt','-map','0:v:0','-map','0:a:0?',
                        '-c','copy','-avoid_negative_ts','disabled','-t',f'{total:.9f}',output.name], temp)
                return finish()
            except (MediaTimingError,subprocess.CalledProcessError):
                pass

        # Different video time bases cannot be stream-copied through the
        # concat demuxer. Decode each input on its own clock before joining.
        video = _track(streams[0], 'video')
        size = video['width'], video['height']
        if any((_track(s,'video')['width'],_track(s,'video')['height']) != size for s in streams):
            raise MediaTimingError('The video resolution changed mid-passage. Choose one continuous recording format.')
        args, filters, labels = [], [], []
        for i, length in enumerate(durations):
            args += ['-threads','1','-i',f'{i}.mp4']
            filters.append(f'[{i}:v:0]trim=duration={length:.9f},settb=AVTB,setsar=1[v{i}]')
            labels.append(f'[v{i}]')
            if audio[0]:
                filters.append(f'[{i}:a:0]aresample=48000:first_pts=0,atrim=duration={length:.9f}[a{i}]')
                labels.append(f'[a{i}]')
        filters.append(''.join(labels)+f'concat=n={len(paths)}:v=1:a={int(audio[0])}[v]'+('[a]' if audio[0] else ''))
        args += ['-filter_complex',';'.join(filters),'-map','[v]','-fps_mode','vfr',
                 '-c:v','h264_videotoolbox','-b:v','22M']
        if audio[0]:
            args += ['-map','[a]','-c:a','aac','-b:a','192k']
        ffmpeg(args+['-t',f'{total:.9f}',output.name],temp)
        return finish()
