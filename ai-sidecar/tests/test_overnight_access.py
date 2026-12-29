"""No live account, network, recording or model is needed to test queue access."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import content_groups
import live_capture as live
import overnight as night
import server
import smart_capture as smart


class OvernightAccess(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.video = self.root / 'permitted.mp4'
        self.video.write_bytes(b'original')
        for stub in (
            patch.dict(os.environ, {'CLIPFORGE_DB': str(self.root/'library.db')}),
            patch.object(smart,'jobs',{}), patch.object(smart,'recover_jobs'),
            patch.object(server,'model',object()), patch.object(night.model_lab,'active',return_value=False),
            patch.object(night,'resources',return_value=''), patch.object(night,'inhibit'),
            patch.object(live,'_youtube_retry_at',0), patch.object(night.pipeline,'render_states',return_value={})
        ):
            stub.start()
            self.addCleanup(stub.stop)
        self.request = smart.Request(url='https://youtu.be/fake123',source_kind='auto',storage_root=str(self.root))
        self.local = smart.Request(url=str(self.video),source_kind='local',storage_root=str(self.root))

    def test_resume_until_empty_preserves_existing_entries_and_order(self):
        night.add(self.request,start_now=True)
        night.add(self.local)
        before=night.summary()
        self.assertTrue(before['until_empty'])
        night.pause()
        after=night.begin(night.Limit(until_empty=True))
        self.assertTrue(after['active'] and after['until_empty'])
        self.assertEqual([i['id'] for i in before['items']],[i['id'] for i in after['items']])
        night.pause()
        self.assertFalse(night.begin(night.Limit(hours=1))['until_empty'])

    def test_access_classification(self):
        for detail in ('Sign in to confirm you’re not a bot','Human verification required','CAPTCHA'):
            self.assertEqual(live.access_issue(detail),'verification')
        for detail in ('requires sign-in', 'login required', 'members-only', 'private video'):
            self.assertEqual(live.access_issue(detail),'restricted')
        self.assertEqual(live.access_issue('Temporary network failure'),'')
        self.assertEqual(live.access_issue('HTTP Error 429'),'rate_limit')

    def test_skip_and_continue_automatically_without_duplicate_or_retry(self):
        self.request.source_kind="video"
        first = night.add(self.request)['items'][0]['id']
        second = night.add(self.local)['items'][1]['id']
        night.begin(night.Limit())
        with patch.object(smart,'begin_source') as start,patch.object(smart,'resume_source') as retry:
            night.tick()
            self.assertEqual(start.call_args.args[1],first)
            smart.jobs[first]={'state':'error','phase':'Processing failed'}
            view=dict(status='failed',detail=str(live.access_error(Exception('Sign in to confirm you’re not a bot'))),
                      caption_errors=[],captioned=2,review_pending=1,rendering=0)
            with patch.object(smart,'view',return_value=view):
                night.tick()
            night.tick()
            self.assertEqual(start.call_args.args[1],second)
            retry.assert_not_called()
            night.update(second,state='completed',finished=time.time(),clips=3)
            night.tick()
        s=night.summary()
        self.assertEqual((s['active'],s['pending'],s['failed'],s['needs_access'],s['clips'],s['reviews']),(False,0,0,1,5,1))
        self.assertEqual(s['items'][0]['attempts'],0)
        smart.jobs.clear()
        night.add(self.local)
        self.assertEqual(night.summary()['needs_access'],1)
        with self.assertRaises(HTTPException):
            night.add(self.request)
        with patch.object(smart,'media_info',return_value=(42,[{'codec_type':'video'}])), self.assertRaises(HTTPException):
            night.use_recording(first,night.Recording(path=str(self.video)))

    def test_check_hold_and_recheck_without_starting_processing(self):
        key=night.add(self.request)['items'][0]['id']
        app=FastAPI()
        app.include_router(night.router)
        client=TestClient(app)
        path='/overnight/'+key+'/check'
        with patch.object(smart.yt_dlp,'YoutubeDL') as ydl:
            read=ydl.return_value.__enter__.return_value.extract_info
            read.side_effect=[Exception('Sign in to confirm you’re not a bot'),Exception('temporary failure'),{'duration':600}]
            for expected in ('needs_access','needs_access','queued'):
                response=client.post(path)
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.json()['items'][0]['state'],expected)
            self.assertFalse(ydl.call_args.args[0].get('cookiesfrombrowser'))
            self.assertTrue(all(c.kwargs['download'] is False for c in read.call_args_list))
            self.assertFalse(smart.jobs)
            self.assertFalse(night.summary()['active'])
            night.begin(night.Limit())
            self.assertEqual(client.post(path).status_code,409)
            self.assertEqual(read.call_count,3)

    def test_rate_limit_waits_without_tying_up_local_work(self):
        night.add(self.request)
        local=night.add(self.local)['items'][1]['id']
        night.begin(night.Limit())
        live._youtube_retry_at=time.monotonic()+550
        with patch.object(smart,'begin_source') as start:
            night.tick()
            start.assert_not_called()
            night.tick()
            self.assertEqual(start.call_args.args[1],local)
        row=night.summary()['items'][0]
        self.assertEqual((row['state'],row['attempts']),('waiting',0))
        self.assertGreater(row['next_try'],time.time()+540)

    def test_replacement_uses_new_identity_preserves_group_and_has_no_uploads(self):
        self.request.category='Podcast'
        self.request.group_id=content_groups.create(content_groups.Group(name='Podcast'))['id']
        sid=night.add(self.request)['items'][0]['id']
        night.hold(sid,'Sign-in required')
        with self.assertRaises(HTTPException):
            night.use_recording(sid,night.Recording(path='/does/not/exist'))
        self.assertEqual(night.summary()['needs_access'],1)
        with patch.object(smart,'media_info',return_value=(42,[{'codec_type':'video'}])):
            summary=night.use_recording(sid,night.Recording(path=str(self.video)))
        self.assertEqual((summary['needs_access'],summary['pending']),(0,1))
        self.assertNotEqual(summary['items'][0]['id'],sid)
        with night.connect() as db:
            data=json.loads(db.execute("SELECT request FROM night_sources WHERE state='queued'").fetchone()[0])
        self.assertEqual((data['source_kind'],data['group_id']),('local',self.request.group_id))
        self.assertEqual(data['category'],'Podcast')
        self.assertFalse(data['social_accounts'] or data['cleanup_uploaded'])
        self.assertEqual(self.video.read_bytes(),b'original')

    def test_check_does_not_race_a_start_or_removal(self):
        sid=night.add(self.request)['items'][0]['id']
        def during(_,automatic=False):
            with self.assertRaises(HTTPException):night.begin(night.Limit())
            with self.assertRaises(HTTPException):night.remove(sid)
            return dict(duration=90)
        with patch.object(smart,'recording_info',side_effect=during):
            night.check_link(sid)
        self.assertEqual(night.remove(sid)['items'],[])

    def test_held_link_can_rejoin_without_pausing_another_source(self):
        held=night.add(self.request)['added_id']
        night.hold(held,'Verification required')
        other=night.add(self.local,start_now=True)['added_id']
        night.update(other,state='running')
        with patch.object(smart,'recording_info',return_value=dict(duration=90)):
            status=night.check_link(held)
        self.assertTrue(status['active'])
        self.assertEqual({r['id']:r['state'] for r in status['items']},{held:'queued',other:'running'})
