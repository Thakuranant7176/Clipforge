"""Library uploads use temporary files, isolated SQLite and simulated providers."""
import json
import time
from unittest import TestCase
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import content_groups as groups
import creator_browser
import editorial
import library_uploads as uploads
import quality_store as store
import social
import social_youtube as yt
import test_groups as fixtures
import test_instagram as meta


class LibraryUploads(TestCase):
    profile = fixtures.Groups.profile
    channel = fixtures.Groups.channel
    manual = fixtures.Groups.manual
    grant = meta.Reels.grant
    request = fixtures.Groups.request

    def setUp(self):
        fixtures.Groups.setUp(self)
        self.enterContext(patch.object(editorial.research, 'status', return_value={'feeds': []}))
        self.gamer = self.channel(self.a, 'x')
        self.host = self.channel(self.b, 'y')

    def export(self, name, category='Gaming', group=None):
        brand = social.plan_source(self.request(group, []), name) if group else None
        record = dict(session_id=name, group_id=group, brand=brand, source=str(self.path),
                      title='Final round of ' + name, text='A last second victory in the final round.',
                      category=category, start=3, end=27, content_type='gaming')
        key = store.add_candidate(record, 'validated', str(self.path))
        folder = groups.root_for(self.root, brand) / '2026-12-17' / 'Creator'
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (key + '-0123456789abcdef_captioned.mp4')
        path.write_bytes(('fixture ' + name).encode())
        store.stage_export(key, path, dict(group_id=group, intervals=[[3, 27]]))
        store.commit_export(key, path)
        return key, path

    @staticmethod
    def preview(group, key):
        tab = next(g for g in uploads.board()['groups'] if g['id'] == group)
        return next(c for c in tab['clips'] if c['id'] == key)

    def pick(self, group, key):
        clip = self.preview(group, key)
        return uploads.Pick(id=key, revision=clip['revision'])

    def batch(self, *clips, **options):
        return uploads.Batch(group=self.a, accounts=[self.gamer], clips=list(clips), **options)

    def test_explicit_owner_precedes_category_and_unmatched_clips_stay_unassigned(self):
        legacy, _ = self.export('legacy')
        owned, _ = self.export('owned', group=self.b)
        unmatched, _ = self.export('other', category='Anonymous')
        board = uploads.board()
        tabs = {g['id']: {c['id'] for c in g['clips']} for g in board['groups']}
        self.assertEqual(tabs, {self.a: {legacy}, self.b: {owned}})
        self.assertIn(unmatched, {c['id'] for c in board['unassigned']})
        self.assertIsNone(store.candidate(legacy)['group_id'])
        self.assertEqual(social.overview(), [])

    def test_only_selected_clip_and_account_with_frozen_metadata_and_originals(self):
        key, path = self.export('selected', group=self.a)
        self.export('not selected')
        self.channel(self.a, 'z')
        before = store.candidate(key)
        with social.connect() as db:
            plan = dict(db.execute('SELECT * FROM social_plans WHERE session=?', ('selected',)).fetchone())
        preview = self.preview(self.a, key)
        uploads.enqueue(self.batch(uploads.Pick(id=key, revision=preview['revision'])))
        self.assertTrue(social.confirm.called)
        rows = social.overview()
        self.assertEqual([(r['id'], r['account'], r['state'], r['cleanup']) for r in rows],
                         [(key, self.gamer, 'queued', 0)])
        copy = rows[0]['posts']
        self.assertTrue(copy['title'] and copy['description'])
        self.assertEqual(copy, preview['posts']['youtube'])
        with patch.object(editorial, 'refresh_delivery') as refresh:
            social.tick()
            refresh.assert_not_called()
        yt.send.assert_called_once()
        self.assertEqual(yt.send.call_args.args[1], copy)
        self.assertEqual(social.overview()[0]['state'], 'verified')
        with social.connect() as db:
            self.assertEqual(dict(db.execute('SELECT * FROM social_plans WHERE session=?', ('selected',)).fetchone()), plan)
        self.assertEqual(store.candidate(key), before)
        self.assertEqual(path.read_bytes(), b'fixture selected')
        self.assertEqual(self.path.read_bytes(), b'original')

    def test_instagram_approved_for_review_only(self):
        destination = meta.Reels.connect(self)
        key, path = self.export('reel')
        preview = self.preview(self.a, key)
        uploads.enqueue(uploads.Batch(group=self.a, accounts=[destination],
                                      clips=[uploads.Pick(id=key, revision=preview['revision'])]))
        self.handle='renamed_after_approval'
        social.tick()
        self.assertEqual(social.overview()[0]['username'],self.handle)
        self.assertEqual(self.uploads, [path.read_bytes()])
        self.assertEqual(self.creations[0]['caption'], preview['posts']['instagram']['caption'])
        meta.Reels.due(self)
        self.assertEqual(social.overview()[0]['state'], 'ig_ready')
        self.assertFalse(self.published)
        yt.send.assert_not_called()

    def test_schedule_spacing_cancel_and_no_early_dispatch(self):
        first, _ = self.export('first')
        second, _ = self.export('second')
        start = int(time.time()) + 3600
        uploads.enqueue(self.batch(self.pick(self.a, first), self.pick(self.a, second),
                                   start_at=start, spacing_minutes=5))
        with social.connect() as db:
            self.assertEqual(dict(db.execute('SELECT clip,due FROM social_deliveries')),
                             {first: start, second: start + 300})
        self.assertFalse(social.tick())
        uploads.cancel(first, self.gamer)
        with patch.object(social.time, 'time', return_value=start+301):
            social.tick()
            social.tick()
        yt.send.assert_called_once()
        self.assertEqual(yt.send.call_args.args[0].name, store.candidate(second)['output'])
        self.assertIsNone(store.candidate(second)['group_id'])
        with self.assertRaises(HTTPException):
            uploads.cancel(second, self.gamer)

    def test_cross_group_clips_or_destinations_abort_entire_batch(self):
        game, _ = self.export('game')
        talk, _ = self.export('talk', group=self.b)
        first = self.pick(self.a, game)
        second = self.pick(self.b, talk)
        for request in [self.batch(first, second),
                        uploads.Batch(group=self.a, accounts=[self.gamer, self.host], clips=[first])]:
            with self.assertRaises(HTTPException):
                uploads.enqueue(request)
        self.assertEqual(social.overview(), [])
        yt.send.assert_not_called()

    def test_replaced_export_rejected_before_queue_and_before_transfer(self):
        key, path = self.export('replaced')
        pick = self.pick(self.a, key)
        path.write_bytes(b'a completely different version')
        with self.assertRaises(HTTPException):
            uploads.enqueue(self.batch(pick))
        self.assertEqual(social.overview(), [])
        uploads.enqueue(self.batch(self.pick(self.a, key)))
        path.write_bytes(b'another change after approval')
        social.tick()
        yt.send.assert_not_called()

    def test_cancellation_duplicate_and_channel_identity_change(self):
        key, _ = self.export('single')
        batch = self.batch(self.pick(self.a, key))
        with patch.object(social, 'confirm', side_effect=HTTPException(409, 'Cancelled')):
            with self.assertRaises(HTTPException):
                uploads.enqueue(batch)
        self.assertEqual(social.overview(), [])
        uploads.enqueue(batch)
        with self.assertRaises(HTTPException):
            uploads.enqueue(batch)
        self.assertEqual(len(social.overview()), 1)
        with social.connect() as db:
            db.execute('UPDATE social_accounts SET channel=? WHERE id=?', ('UC' + 'z'*22, self.gamer))
        social.tick()
        yt.send.assert_not_called()

    def test_category_change_invalidates_legacy_group_selection(self):
        key, _ = self.export('moved')
        batch = self.batch(self.pick(self.a, key))
        with social.connect() as db:
            db.execute('INSERT INTO clip_labels VALUES(?,?)', (key, 'Podcast'))
        with self.assertRaises(HTTPException):
            uploads.enqueue(batch)
        self.assertEqual(social.overview(), [])

    def test_api_assignment_and_schedule_survive_restart(self):
        key,path=self.export('untagged',category='Anonymous')
        app=FastAPI()
        app.include_router(social.router)
        with TestClient(app) as client:
            pick=client.get('/social/library').json()['unassigned'][0]
            result=client.post('/social/library/assign',json=dict(group=self.a,id=key,revision=pick['revision']))
            self.assertEqual(result.status_code,200,result.text)
            self.assertIsNone(store.candidate(key)['group_id'])
            start=int(time.time())+120
            item=self.batch(self.pick(self.a,key),start_at=start)
            result=client.post('/social/library/enqueue',json=item.model_dump())
            self.assertEqual(result.status_code,200,result.text)
            with patch.object(social.threading,'Thread'),patch.object(social,'worker',None):
                social.start()
            self.assertEqual(client.get('/social').json()[0]['scheduled'],start)
            social.process(key,self.gamer)
            yt.send.assert_not_called()
            result=client.post(f'/social/library/{key}/{self.gamer}/cancel')
            self.assertEqual(result.status_code,200,result.text)
            self.assertEqual(client.get('/social').json(),[])
            self.assertTrue(path.exists())

    def test_existing_private_receipt_and_unknown_transfer_block_resending(self):
        key,_=self.export('test-copy')
        with patch.object(creator_browser,'SUPPORT',self.root):
            folder=self.root/'ClipForge'/'private-upload-tests'
            folder.mkdir(parents=True)
            channel='UC'+'x'*22
            path=folder/(key+'-'+channel+'.json')
            for state in ('sending','verified'):
                path.write_text(json.dumps(dict(candidate=key,channel=channel,state=state,remote='demo_receip')))
                self.assertIn(self.gamer,self.preview(self.a,key)['tests'])
                with self.assertRaises(HTTPException):
                    uploads.enqueue(self.batch(self.pick(self.a,key)))
        self.assertFalse(social.tick())
        yt.send.assert_not_called()

    def test_manual_destinations_and_changed_posts_cannot_send(self):
        key,_=self.export('review')
        manual=self.manual(self.a,'manual')
        pick=self.pick(self.a,key)
        with self.assertRaises(HTTPException):
            uploads.enqueue(uploads.Batch(group=self.a,accounts=[manual],clips=[pick]))
        uploads.enqueue(self.batch(pick))
        with social.connect() as db:
            db.execute("UPDATE social_exports SET posts='{}' WHERE id=?",(key,))
        social.tick()
        yt.send.assert_not_called()
        with social.connect() as db:
            self.assertEqual(social.delivery(db,key,self.gamer)['state'],'paused')

    def test_second_account_can_receive_same_frozen_clip(self):
        key,_=self.export('second-channel')
        second=self.channel(self.a,'z')
        uploads.enqueue(self.batch(self.pick(self.a,key)))
        social.tick()
        uploads.enqueue(uploads.Batch(group=self.a,accounts=[second],clips=[self.pick(self.a,key)]))
        social.tick()
        self.assertEqual(yt.send.call_count,2)
        self.assertEqual(yt.send.call_args_list[0].args[1],yt.send.call_args_list[1].args[1])
        self.assertEqual({r['account'] for r in social.overview()},{second,self.gamer})
