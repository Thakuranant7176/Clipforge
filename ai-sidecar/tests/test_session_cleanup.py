"""No real profile, media, Trash, network connection or model is used."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import creator_browser
import job_queue
import overnight
import quality_store as store
import session_cleanup as cleanup
import smart_capture as smart
import social


class SessionCleanup(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = root
        self.enterContext(patch.dict(os.environ,CLIPFORGE_DB=str(root/'sandbox.sqlite')))
        self.enterContext(patch.object(creator_browser,'SUPPORT',root/'support'))
        self.trash = self.enterContext(patch.object(cleanup,'trash',side_effect=lambda p:p.rename(root/'trash')))
        self.enterContext(patch.object(smart,'jobs',{}))
        self.enterContext(patch.object(smart,'_recovered_roots',set()))
        self.source = root/'source.mp4'
        self.source.write_bytes(b'original')
        request = smart.Request(url=str(self.source),storage_root=str(root),source_kind='local')
        self.sid = sid = overnight.add(request)['added_id']
        overnight.update(sid,state='completed')
        self.scratch = root/'.smart-work'/sid
        self.archive = root/'2026-01-01'/'Creator--0123456789'
        self.review = self.archive/'.review'/sid
        self.review.mkdir(parents=True)
        self.job = dict(id=sid,storage_root=str(root),url=str(self.source),source_kind='local',
                        state='complete',scratch=str(self.scratch),
                        archive=dict(sessionId=sid,folder=str(self.archive)))
        smart.jobs[sid]=self.job
        smart.checkpoint(self.job)
        (self.scratch/'part-00000.mp4').write_bytes(b'cache')
        with job_queue.connect(): pass
        with social.connect(): pass
        self.app = FastAPI()
        self.app.include_router(smart.router)
        self.client = TestClient(self.app)
        self.url = '/smart/'+sid+'/cleanup'

    def clip(self,n):
        asset = self.review/f'window-{n:05d}.mp4'
        asset.write_bytes(b'window')
        key = store.add_candidate(dict(session_id=self.sid,source=str(self.source),
                                  source_file=str(asset),start=n,end=n+10),'exported',str(asset))
        output = self.archive/f'{key}-0123456789abcdef_captioned.mp4'
        output.write_bytes(b'clip')
        output.with_suffix('.ass').write_bytes(b'subtitles')
        store.update_candidate(key,'exported',output=str(output))
        return key,output,asset

    def rate(self,key,path):
        with store.connect() as db:
            db.execute("INSERT INTO clip_ratings(clip,rating,note,export_path,evidence,created) VALUES(?,8.3,'good',?,'{}',1)",(key,str(path)))

    def preview(self):
        res = self.client.get(self.url)
        self.assertEqual(res.status_code,200,res.text)
        return res.json()

    def confirm(self,info):
        return self.client.post(self.url,json=dict(confirm=True,revision=info['revision']))

    def test_combined_warning_preserves_uploads_ratings_history_and_other_sessions(self):
        chosen,path,footage = self.clip(1)
        unrated,out,asset = self.clip(2)
        rated,second,_ = self.clip(3)
        self.rate(chosen,path)
        self.rate(rated,second)
        other = self.archive/('a'*24+'-0123456789abcdef_captioned.mp4')
        other.write_bytes(b'another session')
        with social.connect() as db:
            for channel,state in [('a','verified'),('b','ig_ready')]:
                db.execute("INSERT INTO social_deliveries(clip,account,state,remote) VALUES(?,?,?,'receipt')",(chosen,channel,state))
            db.execute("INSERT INTO social_samples(clip,account,source,values_json,created) VALUES(?,'a','test','{}',0)",(chosen,))
        preview = self.preview()
        self.assertEqual((preview['clips'],preview['ungraded'],preview['unselected'],preview['protected']),(3,1,2,1))
        self.assertTrue(out.exists())
        self.assertEqual(self.client.post(self.url,json={'confirm':False,'revision':preview['revision']}).status_code,422)
        self.assertEqual(self.confirm(preview).status_code,200)
        self.assertEqual(self.confirm(preview).status_code,404)
        self.trash.assert_called_once()
        self.assertFalse(any(p.exists() for p in (out,second,asset,out.with_suffix('.ass'),self.scratch)))
        self.assertTrue(all(p.exists() for p in (self.source,path,footage,path.with_suffix('.ass'),other)))
        with store.connect() as db:
            self.assertEqual([r[0] for r in db.execute('SELECT rating FROM clip_ratings')],[8.3,8.3])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM social_samples').fetchone()[0],1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM social_deliveries WHERE remote='receipt'").fetchone()[0],2)
        self.assertEqual([r['id'] for r in store.candidates()],[chosen])
        self.assertEqual(overnight.summary()['items'],[])
        smart._recovered_roots.add(str(Path.home()/'Clips'))
        smart.recover_jobs(str(self.root))
        self.assertNotIn(self.sid,smart.jobs)

    def test_stale_after_grade_selection_and_file_change(self):
        key,out,_ = self.clip(1)
        before = self.preview()
        self.rate(key,out)
        self.assertEqual(self.confirm(before).status_code,409)
        before = self.preview()
        out.write_bytes(b'replacement')
        self.assertEqual(self.confirm(before).status_code,409)
        before = self.preview()
        with store.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS library_approvals(clip TEXT,account TEXT,
                        group_id TEXT,target TEXT,source TEXT,file_hash TEXT,copy_hash TEXT,
                        scheduled REAL,created REAL,PRIMARY KEY(clip,account))""")
            db.execute("INSERT INTO library_approvals VALUES(?,'dest','group','channel','src','hash','copy',1,1)",(key,))
        self.assertEqual(self.confirm(before).status_code,409)
        self.assertEqual(self.preview()['protected'],1)
        self.trash.assert_not_called()

    def test_shared_source_symlink_and_busy_job_refused(self):
        key,out,_ = self.clip(2)
        self.job['state']='processing'
        self.assertEqual(self.client.get(self.url).status_code,409)
        self.job['state']='complete'
        overnight.update(self.sid,state='queued')
        self.assertEqual(self.client.get(self.url).status_code,409)
        overnight.update(self.sid,state='completed')
        with job_queue.connect() as db:
            db.execute("""INSERT INTO pipeline_jobs(id,state,kind,payload,fingerprint,created,updated)
                          VALUES('job','running','render',?,'fp',1,1)""",(json.dumps(dict(candidate_id=key)),))
        self.assertEqual(self.client.get(self.url).status_code,409)
        job_queue.update('job',state='complete')
        symlink = self.scratch/'link'
        symlink.symlink_to(self.source)
        self.assertEqual(self.client.get(self.url).status_code,409)
        symlink.unlink()
        store.add_candidate(dict(session_id='another',source=str(out)),'validated')
        self.assertEqual(self.client.get(self.url).status_code,409)
        self.assertTrue(out.exists())
        self.trash.assert_not_called()

    def test_transfer_and_legacy_receipt_protection(self):
        key,out,_ = self.clip(1)
        folder=creator_browser.SUPPORT/'ClipForge/private-upload-tests'
        folder.mkdir(parents=True)
        (folder/(key+'-old.json')).write_text('{}')
        self.assertEqual(self.preview()['protected'],1)
        with social.connect() as db:
            db.execute("INSERT INTO social_deliveries(clip,account,state) VALUES(?,'a','ig_sending')",(key,))
        self.assertEqual(self.client.get(self.url).status_code,409)
        self.assertTrue(out.exists())

    def test_rollback_and_crash_recovery(self):
        key,out,_ = self.clip(1)
        preview = self.preview()
        rename=Path.rename
        def interrupt(path,dest):
            if path==out: raise PermissionError('injected')
            return rename(path,dest)
        with patch.object(Path,'rename',interrupt),self.assertLogs('clipforge-cleanup'):
            self.assertEqual(self.confirm(preview).status_code,409)
        self.assertTrue(out.exists() and self.scratch.exists() and out.with_suffix('.ass').exists())
        self.assertEqual(store.candidate(key)['state'],'exported')
        stage = self.root/('ClipForge cleanup '+'a'*32)
        stage.mkdir()
        with store.connect() as db:
            db.execute('INSERT INTO cleanup_in_progress VALUES(?,?,?)',
                       (self.sid,str(stage),json.dumps([str(self.scratch.relative_to(self.root))])))
        (stage/'.smart-work').mkdir()
        self.scratch.rename(stage/'.smart-work'/self.sid)
        cleanup.recover()
        self.assertTrue((self.scratch/'progress.json').exists())
        self.assertFalse(stage.exists())

    def test_trash_unavailable_keeps_files_recoverable(self):
        _,out,_ = self.clip(1)
        self.trash.side_effect=OSError('Trash unavailable')
        result=self.confirm(self.preview()).json()
        self.assertTrue((Path(result['recovery_folder'])/out.relative_to(self.root)).exists())
        self.assertTrue(self.source.exists())

    def test_live_recording_is_scoped_to_the_session_and_original_import_is_safe(self):
        path=self.archive/'.sessions'/self.sid/'Recordings'
        path.parent.mkdir(parents=True)
        self.scratch.rename(path)
        self.job.update(scratch=str(path),source_kind='live',state='stopped')
        smart.checkpoint(self.job)
        other=path.parent.parent/'other'
        other.mkdir()
        (other/'part.mp4').write_bytes(b'other recording')
        preview=self.preview()
        self.assertTrue(preview['resumable'] and preview['live'])
        self.assertEqual(self.confirm(preview).status_code,200)
        self.assertFalse(path.exists())
        self.assertTrue((other/'part.mp4').exists() and self.source.exists())
