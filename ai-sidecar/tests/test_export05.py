"""Local FFmpeg integration checks. Generated fixtures only, isolated paths."""
import json,os,subprocess,threading,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import editing,quality_store,render_engine,smart_capture,auto_framing,export_checks
from quality import Quality
from evidence_cache import source_identity
import live_capture as live

class OriginalExports(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        env=patch.dict(os.environ,{'CLIPFORGE_DB':str(self.root/'qa.db')})
        env.start()
        self.addCleanup(env.stop)
        self.source=self.root/'recording.mp4'
        self.asset=self.root/'Clips/.review/test/window.mp4'
        self.asset.parent.mkdir(parents=True)
    def make(self,audio):
        args=['-f','lavfi','-i','testsrc2=size=640x360:duration=6:rate=24']
        if audio:args+=['-f','lavfi','-i','sine=f=440:duration=6:sample_rate=48000','-c:a','aac']
        smart_capture.ffmpeg(args+['-c:v','libx264','-crf','16',str(self.source)],self.root)
        smart_capture.ffmpeg(['-ss','1','-i',str(self.source),'-t','4','-c:v','libx264','-crf','36','-c:a','aac',str(self.asset)],self.root)
        words=[dict(start=0.4,end=1.1,text='Check'),dict(start=1.3,end=2.5,text='timing')] if audio else []
        self.record=dict(start=1.25,end=4.75,source_origin=1,available_start=1,available_end=5,source_raw=True,
            original_identity=source_identity(self.source),source=str(self.source),session_id='test',title='Fixture',
            settings=Quality(shape='landscape').model_dump(),transcript=words,no_audio=not audio,nonverbal=not audio,
            silent_source=not audio)
        self.key=quality_store.add_candidate(self.record,'validated',str(self.asset))
    def export(self):
        edit=editing.default_edit(self.record)
        payload=dict(record=self.record,candidate_id=self.key,start=1.25,end=4.75,asset=str(self.asset),automatic=True,edit=edit.model_dump())
        result=render_engine.render(payload,threading.Event(),lambda _:None)
        path=Path(result['path'])
        self.assertEqual(quality_store.candidate(self.key)['output'],str(path))
        report=json.loads(next(self.asset.parent.glob('edit-*/quality.json')).read_text())
        self.assertTrue(report['full_decode_checked'])
        self.assertEqual(report['source'],'original')
        self.assertAlmostEqual(report['fps'],24,delta=.1)
        self.assertAlmostEqual(result['duration'],3.5,delta=.1)
        return path,report
    def test_speaker_changes_survive_real_export(self):
        self.make(True)
        runs=[dict(start=i/2,end=(i+1)/2,subject=i//2,shot=0,
                   crop=dict(x=(i%3)*.25,width=.32,y=0.,height=1.)) for i in range(7)]
        self.record.update(content_type='podcast',settings=Quality(export_preset='Fast').model_dump(),
                           auto_framing={'mode':'follow','timeline':runs})
        self.key=quality_store.add_candidate(self.record,'validated',str(self.asset))
        path,report=self.export()
        plan=json.loads(path.with_suffix('.edit.json').read_text())
        self.assertEqual(len(plan['framing']),7)
        self.assertEqual(plan['framing'][-1]['end_frame'],84)
        self.assertAlmostEqual(report['audio_end_delta'],0,delta=.05)
        self.assertIn('pos(360,794)',path.with_suffix('.ass').read_text())

    def test_original_and_timed_audio(self):
        self.make(True)
        path,report=self.export()
        self.assertTrue(path.with_suffix('.ass').is_file())
        self.assertEqual(report['caption_words'],2)
        self.assertLess(abs(report['audio_start_delta']),.1)
        self.assertLess(abs(report['audio_end_delta']),.15)
        self.source.write_bytes(b'replacement')
        self.assertEqual(render_engine.render_input(self.record,self.asset,1,False),(self.asset,[]))
    def test_silent_action_needs_no_fake_audio_or_captions(self):
        self.make(False)
        path,report=self.export()
        self.assertFalse(path.with_suffix('.ass').exists())
        self.assertFalse(report['audio_present'])
        self.assertEqual(report['caption_words'],0)
        self.assertFalse(any(s['codec_type']=='audio' for s in smart_capture.media_info(path)[1]))
    def test_camera_track_keeps_moving_face_and_excludes_inset(self):
        faces=[(.04,.28+i*.02,.03,.045) for i in range(6)]
        areas=auto_framing.choose([[f] for f in faces])['regions']
        box=areas['facecam']
        self.assertGreaterEqual(box['y']+box['height'],.425)
        self.assertFalse(export_checks.overlap(editing.Crop(**box),editing.Crop(**areas['gameplay'])))

    def test_social_export_from_original_and_confirmed_cleanup(self):
        import social, creator_browser, job_queue
        self.make(True)
        with job_queue.connect():pass
        with patch.object(creator_browser,'PREFERENCE',self.root/'preferences.json'):
            account=social.add(social.Account(provider='instagram',name='Fixture',folder='system'))['id']
        req=smart_capture.Request(source_kind='local',url=str(self.source),storage_root=str(self.root),
                                  social_accounts=[account],cleanup_uploaded=True)
        social.plan_source(req,'test')
        path,report=self.export()
        self.assertEqual(social.overview()[0]['state'],'manual')
        post=path.with_suffix('.social.txt').read_text()
        for label in ['YouTube','Instagram','Twitch','Check timing']:self.assertIn(label,post)
        self.assertTrue(path.with_suffix('.posting.json').exists())
        import performance,preferences
        with patch.object(social,'confirm'):
            social.manual(self.key,account)
            performance.posted(self.key,account)
        social.tick()
        self.assertTrue(path.exists())
        preferences.review(self.key,preferences.Review(rating=10,rendition=str(path)))
        social.tick()
        self.assertFalse(path.exists())
        self.assertFalse(path.with_suffix('.social.txt').exists())
        self.assertTrue(self.source.is_file() and self.asset.is_file())

    def test_grouped_ffmpeg_export(self):
        import social,content_groups as groups,creator_browser,job_queue
        self.make(True)
        with job_queue.connect():pass
        (self.root/'safari-work.json').write_text('["talk"]')
        with patch.object(creator_browser,'PREFERENCE',self.root/'browser.json'), \
             patch.object(creator_browser,'_launch') as launch:
            gid=groups.create(groups.Group(name='Talk',style='editorial',tags='#AudioTech'))['id']
            groups.bind(gid,groups.Profile(folder='Safari:talk',identity='Safari:talk'))
            account=social.add(social.Account(group_id=gid,provider='twitch',name='Show',username='example',verified=True))['id']
            req=smart_capture.Request(group_id=gid,source_kind='local',url=str(self.source),storage_root=str(self.root),
                                     social_accounts=[account],cleanup_uploaded=False)
            brand=social.plan_source(req,'group-test')
            dest=groups.root_for(self.root,brand)/'2026-12-17'/'host--a1'/'.review'/'group-test'/'window.mp4'
            dest.parent.mkdir(parents=True)
            self.asset.rename(dest)
            self.asset=dest
            self.record.update(session_id='group-test',group_id=gid,brand=brand)
            self.key=quality_store.add_candidate(self.record,'validated',str(dest))
            path,_=self.export()
            self.assertEqual(path.parent,dest.parents[2])
            for ext in ('.ass','.social.txt','.posting.json','.edit.json'):
                self.assertIn(gid,path.with_suffix(ext).read_text())
            self.assertIn('Talk | Fixture',path.with_suffix('.social.txt').read_text())
            self.assertIn('#AudioTech',path.with_suffix('.social.txt').read_text())
            social.tick()
            self.assertEqual(launch.call_args.args[0],'https://dashboard.twitch.tv/u/example/content/video-producer')
            self.assertEqual(launch.call_args.kwargs['route']['selected'],'Safari:talk')
            self.assertEqual(social.overview()[0]['group_id'],gid)
            self.assertTrue(self.source.is_file() and self.asset.is_file())
