"""No provider accounts, user videos or model downloads. Exercise the real export ledger."""
from functools import partial
import hashlib
import http.server
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import job_queue
import quality_store as store
import recording_cache as cache
import recorded_analysis
import smart_capture as smart
import source_index as ix


class RecordedLinks(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ,CLIPFORGE_DB=str(self.root/'db.sqlite')))
        self.enterContext(patch.dict(job_queue.handlers,render=lambda *a:None))
        self.scratch=self.root/'.smart-work'/'test'
        self.archive=self.root/'2026-01-01'/'creator'
        self.job=dict(id='test',group_id=None,source_kind='video',url='https://youtu.be/abcdefghijk',
            remote_identity=['Youtube','abcdefghijk',30.],video_info={'duration':30.},
            next_index=0,stop=threading.Event(),scratch=str(self.scratch),storage_root=str(self.root),
            archive={'folder':str(self.archive)},state='processing',output_mode='short',source_raw=True)
        self.original=self.root/'original.mp4'
        self.original.write_bytes(b'original')
        self.asset=self.archive/'.review'/'test'/'passage.mp4'
        self.asset.parent.mkdir(parents=True)
        self.asset.write_bytes(b'review')
        self.master=cache.folder(self.job)/'download.mp4'
        self.tracks=[dict(codec_type=t,duration=30) for t in ('audio','video')]

    def transfer(self,job,args,timeout,folder):
        self.assertNotIn('--download-sections',args)
        self.assertIn('--ignore-config',args)
        self.assertIn('--continue',args)
        self.assertNotIn('--cookies-from-browser',args)
        self.master.write_bytes(b'download')
        (folder/'finished.id').write_text('abcdefghijk\n')
        return 0,''

    def ready(self):
        with patch.object(smart,'_run_download',side_effect=self.transfer) as fetch, \
             patch.object(cache.media,'media_info',return_value=(30,self.tracks)):
            self.assertEqual(cache.prepare(self.job),self.master)
            fetch.assert_called_once()

    def test_resume_without_recontacting_source(self):
        self.ready()
        smart.checkpoint(self.job)
        job=smart._load_checkpoint(self.scratch/'progress.json')
        with patch.object(smart,'recording_info',side_effect=AssertionError), \
             patch.object(smart,'_run_download',side_effect=AssertionError):
            self.assertEqual(smart.prepare_video(job)['duration'],30)
            self.assertEqual(cache.prepare(job),self.master)
            self.assertEqual(cache.require(dict(job,scratch=str(self.scratch/'excerpt'))),self.master)
        with self.assertRaises(ValueError):
            cache.prepare(dict(job,group_id='another'))
        with self.assertRaises(ValueError):
            cache.prepare(dict(job,url='https://youtu.be/different'))
        self.master.write_bytes(b'replaced')
        with self.assertRaises(ValueError):
            cache.prepare(job)

    def test_incomplete_recording_not_committed(self):
        self.tracks[0]['duration']=14
        with patch.object(smart,'_run_download',side_effect=self.transfer), \
             patch.object(cache.media,'media_info',return_value=(30,self.tracks)):
            with self.assertRaisesRegex(ValueError,'Audio'):
                cache.prepare(self.job)
        self.assertFalse((self.master.parent/'ready.json').exists())
        self.assertTrue(list(self.master.parent.glob('incomplete-*.mp4')))
        self.tracks[0]['duration']=30
        self.ready()

    def test_access_denied_no_transfer_per_window(self):
        with patch.object(smart,'_run_download',return_value=(1,'Sign in to confirm you are not a bot')) as fetch:
            with self.assertRaisesRegex(smart.live.StreamAccessError,'human verification'):
                cache.prepare(self.job)
            self.job['deferred_access_error']='human verification'
            with self.assertRaisesRegex(smart.live.StreamAccessError,'human verification'):
                smart.download_part(self.job,0,20)
            fetch.assert_called_once()
        self.assertFalse(self.master.exists())

    def plan(self):
        self.ready()
        self.job.update(state='complete',analysis_complete=True,next_index=1)
        smart.checkpoint(self.job)
        self.selections=[dict(start=2,end=11),dict(start=16,end=28)]
        ix.save(ix.folder(self.job)/'reviewed.json',dict(session_id='test',mode='short',
            range=[0,1],group_id=None,selected=self.selections))

    def exported(self,n):
        choice=self.selections[n]
        key=store.add_candidate(dict(session_id='test',**choice),'validated',str(self.asset))
        output=self.archive/f'final-{n}.mp4'
        output.write_bytes(b'video')
        task=job_queue.enqueue('render',{'candidate_id':key,'preview':False})['id']
        store.stage_export(key,output,dict(files={},posts={},intervals=[[choice['start'],choice['end']]]))
        store.commit_export(key,output)
        job_queue.update(task,state='complete',result=dict(path=str(output),sha256=hashlib.sha256(b'video').hexdigest()))
        return key,output,task

    def test_keep_recording_when_a_passage_failed(self):
        self.plan()
        self.exported(0)
        self.exported(1)
        ix.save(ix.folder(self.job)/'reviewed.json',dict(session_id='test',mode='short',
            range=[0,1],group_id=None,selected=self.selections,unverified=1))
        self.assertFalse(cache.cleanup(self.job))
        self.assertTrue(self.master.exists())

    def test_cleanup_only_after_both_verified_and_committed(self):
        self.plan()
        self.assertFalse(cache.cleanup(self.job))
        _,first,_=self.exported(0)
        self.assertFalse(cache.cleanup(self.job))
        key,second,task=self.exported(1)
        for state in ('failed','running','queued','interrupted','cancelled'):
            job_queue.update(task,state=state)
            self.assertFalse(cache.cleanup(self.job))
        job_queue.update(task,state='complete')
        for fields in (dict(analysis_complete=False),dict(state='error'),dict(source_kind='local'),
                       dict(source_kind='live'),dict(group_id='different')):
            self.assertFalse(cache.cleanup(dict(self.job,**fields)))
        first.write_bytes(b'changed')
        self.assertFalse(cache.cleanup(self.job))
        first.unlink()
        self.assertFalse(cache.cleanup(self.job))
        first.write_bytes(b'video')
        self.assertTrue(self.master.exists())
        cache.after_render(key)
        self.assertFalse(self.master.exists())
        for path in (first,second,self.asset,self.original):
            self.assertTrue(path.is_file())
        self.assertFalse(cache.cleanup(self.job))

    def test_replacement_or_link_is_never_removed(self):
        self.plan()
        self.exported(0)
        self.exported(1)
        self.master.write_bytes(b'other')
        self.assertFalse(cache.cleanup(self.job))
        self.master.unlink()
        self.master.symlink_to(self.original)
        self.assertFalse(cache.cleanup(self.job))
        self.assertTrue(self.master.is_symlink())
        self.assertEqual(self.original.read_bytes(),b'original')

    @unittest.skipUnless(sys.platform=='darwin' and Path(smart.live.FFMPEG).is_file(),'Mac media runtime required')
    def test_real_local_transfer_two_seeks_and_retention_offline(self):
        # Test-only loopback source, no third party traffic. Production link checks stay unchanged.
        src=self.root/'fixture.mp4'
        smart.ffmpeg(['-f','lavfi','-i','testsrc2=size=320x180:rate=30:duration=16','-f','lavfi',
            '-i','sine=frequency=300:duration=16','-c:v','libx264','-c:a','aac',str(src)],self.root)
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),partial(http.server.SimpleHTTPRequestHandler,directory=str(self.root)))
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        self.job.update(url=f'http://127.0.0.1:{server.server_port}/fixture.mp4',
                        remote_identity=['Generic','fixture',16.],video_info={'duration':16.})
        try:
            cache.prepare(self.job)
        finally:
            server.shutdown()
            server.server_close()
            worker.join()
        self.assertEqual(self.master.read_bytes(),src.read_bytes())
        for n in range(2):
            part=smart.download_part(dict(self.job,next_index=n),8*n,8*n+8)
            smart.check_part(part,8)
        asset,start,end=recorded_analysis.retain(self.job,dict(start=5,end=10),[dict(start=0,end=16)])
        self.assertEqual((start,end),(2,13))
        smart.check_part(asset,11)
        from render_engine import render_input
        record=dict(source_raw=True,end=10,source=self.job['url'],recording_identity=self.job['cached_recording']['file'])
        self.assertEqual(render_input(record,asset,2,False),(self.master,['-ss','2.000000']))
        moved=self.root/'moved.mp4'
        self.master.rename(moved)
        self.assertEqual(render_input(record,asset,2,False),(asset,[]))
        moved.rename(self.master)
        # Renaming changes ctime. A previously pinned file must stay protected.
        self.assertEqual(render_input(record,asset,2,False),(asset,[]))

    @unittest.skipUnless(sys.platform=='darwin' and Path(smart.live.FFMPEG).is_file(),'Mac media runtime required')
    def test_real_render_worker_cleanup_after_restart(self):
        import editing
        import render_engine
        from quality import Quality
        src=self.root/'sample.mp4'
        smart.ffmpeg(['-f','lavfi','-i','testsrc2=size=640x360:rate=24:duration=14','-f','lavfi',
            '-i','sine=frequency=440:duration=14:sample_rate=48000','-c:v','libx264','-c:a','aac',str(src)],self.root)
        self.job.update(remote_identity=['Youtube','abcdefghijk',14.],video_info={'duration':14.})
        def copy_local(job,args,timeout,folder):
            self.transfer(job,args,timeout,folder)
            self.master.write_bytes(src.read_bytes())
            return 0,''
        with patch.object(smart,'_run_download',side_effect=copy_local):
            cache.prepare(self.job)
        segment=smart.download_part(self.job,1,13)
        segment.replace(self.asset)
        self.job.update(next_index=1,state='complete',analysis_complete=True)
        ix.save(ix.folder(self.job)/'reviewed.json',dict(session_id='test',mode='short',
            range=[0,1],group_id=None,selected=[dict(start=2,end=12)]))
        smart.checkpoint(self.job)
        record=dict(source_raw=True,source=self.job['url'],recording_identity=self.job['cached_recording']['file'],
            session_id='test',source_origin=1,available_start=1,available_end=13,start=2,end=12,
            settings=Quality(shape='landscape',export_preset='Fast').model_dump(),title='Example',
            transcript=[dict(start=2,end=3,text='Example')])
        key=store.add_candidate(record,'validated',str(self.asset))
        job_queue.handlers['render']=render_engine.render
        job_queue.enqueue('render',dict(record=record,candidate_id=key,start=2,end=12,asset=str(self.asset),
                          automatic=True,preview=False,edit=editing.default_edit(record).model_dump()))
        self.assertFalse(cache.cleanup(self.job))
        with patch.object(job_queue,'shutdown',threading.Event()),patch.object(job_queue,'worker',None):
            job_queue.start()
            try:
                deadline=time.monotonic()+30
                while time.monotonic()<deadline and self.master.exists():
                    if job_queue.jobs()[0]['state']=='failed':break
                    time.sleep(.1)
            finally:
                job_queue.stop()
        task=job_queue.jobs()[0]
        self.assertEqual(task['state'],'complete',task['error'])
        smart.check_part(Path(task['result']['path']),10)
        self.assertTrue(self.asset.is_file() and src.is_file())
        self.assertFalse(self.master.exists())
