"""Media clock regressions. Only generated fixtures and temporary cache files."""
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import context_ai
import inference
import live_capture
from media_timeline import check_part,join_parts,media_info,video_span,MediaTimingError
from quality import Quality,excerpt_words,validate_words
import smart_capture as smart


def word(a,b):
    return {'start':a,'end':b,'text':'speech'}


class TimingChecks(unittest.TestCase):
    def test_fresh_mlx_and_cached_json_words_use_the_same_numeric_clock(self):
        import numpy as np
        import server
        raw={'segments':[{'words':[{'word':'Hello','start':np.float64(.02),
            'end':np.float32(.92),'probability':np.float32(.94)}]}]}
        with patch.object(server,'model_source',return_value='local'), \
                patch.object(server.mlx_whisper,'transcribe',return_value=raw):
            words=server._transcribe_audio(server.TranscribeRequest(audio_path=__file__))['words']
        self.assertIs(type(words[0]['start']),float)
        self.assertIs(type(words[0]['end']),float)
        self.assertEqual(excerpt_words(words,1),excerpt_words(json.loads(json.dumps(words)),1))
        for bad in [None, '1', True, float('nan'), np.float32('inf')]:
            with self.assertRaises(ValueError):server._asr_number(bad,3)

    def test_picture_model_load_failure_keeps_the_verified_transcript(self):
        job={'models':{'vision':'unavailable'}}
        cues={}
        words=[word(.2,1)]
        with patch.object(inference,'stage',side_effect=RuntimeError('fixture')):
            scene=context_ai.visual_evidence(None,words,cues,10,job,Quality(content_type='education'),[2])
        self.assertEqual(words,[word(.2,1)])
        self.assertEqual(scene['type'],'education')
        self.assertTrue(job['fallbacks'][0].startswith('Reduced visual coverage'))
        self.assertEqual(cues['observations'],[])

    def test_excerpt_offset_once_and_strict_user_timing(self):
        # ASR uses the decoded audio track, then maps to the excerpt. Map
        # to source only when generating source-relative candidate bounds.
        words=excerpt_words([word(.1,.4),word(.35,.6),word(.9,1.3),word(1.3,1.4)],1.1,.1,1.1)
        self.assertAlmostEqual(words[0]['start'],.2)
        self.assertAlmostEqual(words[-1]['end'],1.1)
        self.assertEqual(len(words),3)
        self.assertAlmostEqual(3480+words[0]['start'],3480.2)
        for invalid in ([word(3480,3481)], [word(.7,.9),word(.2,.3)], [word(.4,.1)],
                        [word(float('nan'),1)], [word(0,float('inf'))], [{'start':None}]):
            with self.assertRaises(ValueError):excerpt_words(invalid,1)
        with self.assertRaises(ValueError):validate_words([word(0,1.5)],1)

    def test_event_schema(self):
        self.assertIsNone(context_ai.parse_event('{"event":null}'))
        self.assertEqual(context_ai.parse_event('```json\n{"event":"jump"}\n```'),'jump')
        for reply in ('', '[]','{"event":"jump"', '{"event":1}', '{"event":""}',
                      '{"event":null,"event":"jump"}','{"event":"ok","time":100}',
                      '{"event":"jump"} junk','{"event":{"event":"nested"}}'):
            with self.assertRaises(context_ai.ObservationError):context_ai.parse_event(reply)

    def test_observation_retry_limit(self):
        with patch.object(context_ai,'_event_reply',side_effect=['bad','{"event":"jump"}']) as reply:
            self.assertEqual(context_ai.compare_frames(None),'jump')
            self.assertEqual(reply.call_count,2)
        with patch.object(context_ai,'_event_reply',return_value='{"event":') as reply:
            with self.assertRaises(context_ai.ObservationError):context_ai.compare_frames(None)
            self.assertEqual(reply.call_count,2)


@unittest.skipUnless(Path(live_capture.FFMPEG).is_file(),'requires the ClipForge FFmpeg runtime')
class FixtureChecks(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.job=dict(id='test',scratch=temp.name,stop=threading.Event(),models={'vision':'test'},next_index=29)
        self.clip=self.create('video.mp4',2,2)

    def create(self,name,picture,sound,clock=15360):
        path=self.folder/name
        args=[]
        if picture:
            args+=['-f','lavfi','-i',f'testsrc2=size=160x90:rate=24:duration={picture}']
        if sound:
            args+=['-f','lavfi','-i',f'sine=frequency=440:sample_rate=48000:duration={sound}']
        args+=['-c:v','libx264','-threads','1','-video_track_timescale',str(clock),'-c:a','aac']
        subprocess.run([live_capture.FFMPEG,'-nostdin','-v','error',*args,str(path)],check=True)
        return path

    def test_bad_carry_cannot_consume_new_footage(self):
        carry=self.create('carry.mp4',0,1)
        self.job.update(carry_duration=1,carry_start=3479,carry_file=carry.name,intervals=[[1,2]]*7)
        old=(self.folder/'window.mp4')
        old.write_bytes(b'previous')
        with self.assertRaisesRegex(MediaTimingError,'no video'):
            smart._analyze(self.job,self.clip,3480,False)
        self.assertTrue(carry.exists())
        self.assertTrue(self.clip.exists())
        self.assertEqual(old.read_bytes(),b'previous')
        self.assertEqual(self.job['next_index'],29)
        self.assertEqual(len(self.job['intervals']),7)

    def test_partial_picture_never_becomes_a_carry(self):
        part=self.create('picture-cut.mp4',.5,2)
        duration,streams=check_part(part,2,allow_partial_video=True)
        self.assertAlmostEqual(video_span(streams,duration)[1],.5,places=2)
        with self.assertRaisesRegex(MediaTimingError,'Incomplete picture'):check_part(part,2)
        target=self.folder/'outside.mp4'
        with self.assertRaisesRegex(MediaTimingError,'continuous video'):smart.trim(part,target,1,1)
        self.assertFalse(target.exists())

    def test_contiguous_join_and_final_partial(self):
        tail=self.create('last segment.mp4',.75,.75)
        path=join_parts([self.clip,tail],self.folder/'window.mp4',[2,.75])
        length,tracks=check_part(path,2.75)
        self.assertAlmostEqual(length,2.75,delta=.05)
        self.assertAlmostEqual(video_span(tracks,length)[1],2.75,delta=.05)
        self.assertEqual(len(tracks),2)
        other=self.create('silent.mp4',.75,0)
        with self.assertRaises(MediaTimingError):join_parts([self.clip,other],path,[2,.75])
        self.assertAlmostEqual(media_info(path)[0],length)

    def test_bad_asr_and_cache_recovery(self):
        q=Quality()
        with patch.object(inference,'transcribe',side_effect=[[word(3480,3481)],[word(.5,1)]]) as transcribe:
            result=inference.evidence(self.job,self.clip,q)
            self.assertEqual(result['words'],[word(.5,1)])
            self.assertEqual(transcribe.call_count,2)
            self.assertEqual(transcribe.call_args.args[1].suffix,'.wav')
            self.assertEqual(inference.evidence(self.job,self.clip,q)['words'],result['words'])
            self.assertEqual(transcribe.call_count,2)
        speech=next((self.folder/'evidence-cache').glob('speech-*.json'))
        speech.write_text(json.dumps([word(.5,.7),word(.1,.2)]))
        with patch.object(inference,'transcribe',return_value=[word(.1,.2)]) as retry:
            result=inference.evidence(self.job,self.clip,q)
            self.assertEqual(retry.call_count,1)
            self.assertEqual(result['words'],[word(.1,.2)])
            self.assertEqual(json.loads(speech.read_text()),result['words'])

    def test_unrecoverable_asr_does_not_poison_cache(self):
        with patch.object(inference,'transcribe',return_value=[word(70,71)]) as retry:
            with self.assertRaisesRegex(ValueError,'saved segment'):
                inference.evidence(self.job,self.clip,Quality())
            self.assertEqual(retry.call_count,2)
        self.assertFalse(list((self.folder/'evidence-cache').glob('speech-*')))

    def test_missing_frames_and_bad_json_preserve_good_event(self):
        with patch.object(context_ai,'_event_reply',side_effect=['bad','bad','{"event":"jump"}']) as reply:
            results=context_ai.observe(self.clip,[.25,1,3,-2,float('nan')],2,self.job)
            self.assertEqual(results,[{'time':1,'event':'jump'}])
            self.assertEqual(reply.call_count,3)
            self.assertEqual(self.job['event_coverage']['compared'],1)
            self.assertTrue(self.job['fallbacks'][0].startswith('Reduced visual coverage:'))
            self.assertEqual(context_ai.observe(self.clip,[1],2,self.job),results)
            self.assertEqual(reply.call_count,3)
        with patch.object(context_ai,'_sheet',side_effect=context_ai.ObservationError('missing frame')):
            self.assertEqual(context_ai.observe(self.clip,[.6],2,self.job),[])
            self.assertEqual(self.job['event_coverage']['failed'],['missing frame'])


class ReplayEndClock(unittest.TestCase):
    def test_floor_needs_verified_whole_file_and_two_measured_tracks(self):
        job=dict(source_kind='video',video_info={'duration':914})
        tracks=[dict(codec_type=k,tags={'DURATION':'00:15:14.'+fraction},start_time='0.0')
                for k,fraction in [('video','346000000'),('audio','355000000')]]
        self.assertEqual(smart.recording_end(job,0,914,914.355,tracks,whole_file=True),914.355)
        self.assertEqual(smart.recording_end(job,0,914,914.355,tracks),914)
        for bad in [tracks[:1], [tracks[0],dict(codec_type='audio')],
                    [dict(tracks[0],duration=913),tracks[1]]]:
            self.assertEqual(smart.recording_end(job,0,914,914.355,bad,whole_file=True),914)
        for actual in [912,915,float('nan'),float('inf')]:
            self.assertEqual(smart.recording_end(job,0,914,actual,tracks,whole_file=True),914)

    def test_only_complete_final_tracks_can_correct_integer_metadata(self):
        job=dict(source_kind='video',video_info={'duration':3960})
        tracks=[dict(codec_type='video',duration=119.75),dict(codec_type='audio',duration=119.745312)]
        self.assertEqual(smart.recording_end(job,3840,3960,119.75,tracks),3959.75)
        self.assertEqual(smart.recording_end(job,3720,3840,119.75,tracks),3840)
        self.assertEqual(smart.recording_end(job,3840,3960,119.75,tracks[:1]),3960)
        self.assertEqual(smart.recording_end(job,3840,3960,119.75,[tracks[0],dict(tracks[1],duration=118)]),3960)
        self.assertEqual(smart.recording_end(job,3840,3960,118,[dict(t,duration=118) for t in tracks]),3960)
        self.assertEqual(smart.recording_end(dict(job,source_kind='local'),3840,3960,119.75,tracks),3960)
