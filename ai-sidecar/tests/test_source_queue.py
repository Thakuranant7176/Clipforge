"""Exercise the real SQLite source queue with a virtual clock and controlled workers."""
import os
from pathlib import Path
import tempfile
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import HTTPException

import live_capture as live
import overnight as night
import server
import smart_capture as smart


class SourceQueue(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {'CLIPFORGE_DB': str(self.root/'test.db')}))
        self.now = 1_800_000_000
        self.probes = []
        self.started = []
        clock = SimpleNamespace(time=lambda: self.now, monotonic=lambda: self.now)
        for module, key, value in (
            (night, 'time', clock), (night, 'threading', SimpleNamespace(Thread=self.thread)),
            (night, 'wake', Event()), (night, 'stop', Event()), (night, 'checking', set()),
            (night, 'probing', {}), (smart, 'probed', {}), (smart, 'jobs', {}),
            (live, '_youtube_retry_at', 0), (server, 'model', object()),
        ):
            self.enterContext(patch.object(module, key, value))
        mock = lambda mod, key, **kw: self.enterContext(patch.object(mod, key, **kw))
        mock(night, 'resources', return_value='')
        mock(night, 'inhibit')
        mock(night.model_lab, 'active', return_value=False)
        mock(night.logger, 'warning')
        mock(smart, 'begin_source', side_effect=self.start_source)
        mock(smart, 'view', side_effect=self.view)
        self.resume = mock(smart, 'resume_source', side_effect=self.resume_source)
        self.reconnect = mock(smart, 'reconnect')
        self.recover = mock(smart, 'recover_jobs')
        self.metadata = mock(smart, 'recording_info')
        self.playback = mock(live, 'live_playback', return_value={'url': 'signed-playback'})
        self.renders = mock(night.pipeline, 'render_states', return_value={})
        self.retry_export = mock(night.job_queue, 'retry')

    def thread(self, *, target, args, **kwargs):
        # Keep metadata probes pending until the test explicitly finishes them.
        return SimpleNamespace(start=lambda: self.probes.append(lambda: target(*args)))

    def add(self, name, kind='local'):
        if kind == 'local':
            path = self.root / (name + '.mp4')
            path.write_bytes(b'fixture')
            url = str(path)
        else:
            url = 'https://youtu.be/' + name
        request = smart.Request(url=url, source_kind=kind, storage_root=str(self.root))
        return night.add(request, start_now=True)['added_id']

    def start_source(self, request, key):
        self.started.append(key)
        smart.jobs[key] = dict(id=key, batch_id=key, state='processing', phase='Analyzing',
                               source_kind=request.source_kind, storage_root=str(self.root),
                               next_index=0, yield_event=Event())

    def resume_source(self, key, night):
        self.assertTrue(night)
        job = smart.jobs[key]
        self.assertFalse(job.get('pause_requested'))
        job.pop('paused_at_checkpoint', None)
        job['yield_event'].clear()
        job.update(state='processing', phase='Analyzing')

    @staticmethod
    def view(job):
        status = {'processing': 'analyzing', 'error': 'failed', 'complete': 'completed', 'stopped': 'stopped'}
        return dict(status=status[job['state']], detail=job.get('detail', ''), caption_errors=[],
                    captioned=job.get('clips', 0), review_pending=job.get('reviews', 0),
                    rendering=job.get('rendering', 0), connection=job.get('connection', {}))

    @staticmethod
    def item(key):
        return next(r for r in night.summary()['items'] if r['id'] == key)

    def test_auto_probes_new_live_link_while_recording_runs_then_resumes_checkpoint(self):
        first = self.add('first', 'video')
        second = self.add('second')
        night.tick()
        recording = smart.jobs[first]
        recording.update(state='error', detail='Network is unreachable', next_index=5)
        night.tick()
        self.now += 30
        night.tick()
        self.resume.assert_called_once_with(first, night=True)
        self.resume.reset_mock()
        recording['next_index'] = 6
        stream = self.add('liveOnWatch', 'auto')
        self.metadata.return_value = dict(live_status='is_live', title='Live', url='signed-video')
        night.tick()
        self.assertEqual(self.started, [first])
        self.assertFalse(recording['yield_event'].is_set())
        self.probes.pop()()
        self.assertTrue(self.metadata.call_args.kwargs['automatic'])
        self.assertEqual(self.item(stream)['kind'], 'live')
        with night.connect() as db:
            self.assertNotIn('signed-', str(tuple(db.execute(
                'SELECT * FROM night_sources WHERE id=?', (stream,)).fetchone())))
        night.tick()
        self.assertEqual(self.started, [first, stream])
        self.assertEqual(smart.jobs[stream]['source_kind'], 'live')
        self.assertTrue(recording['yield_event'].is_set())
        self.assertTrue(night.checkpoint_pause(recording))
        recording.update(state='stopped', paused_at_checkpoint=True)
        night.tick()
        # Preemption can last much longer than the original, resolved outage.
        self.now += 900
        night.tick()
        self.assertEqual(self.item(first)['state'], 'queued')
        smart.jobs[stream].update(state='complete', rendering=1)
        night.tick()
        self.resume.assert_not_called()
        smart.jobs[stream].update(rendering=0, clips=1)
        night.tick()
        night.tick()
        self.resume.assert_called_once_with(first, night=True)
        self.assertEqual(recording['next_index'], 6)
        self.assertEqual(self.item(second)['state'], 'queued')
        self.assertEqual(self.item(stream)['clips'], 1)

    def test_ended_stream_is_recorded_and_deleted_probes_cannot_resurrect_sources(self):
        stale = self.add('remove', 'auto')
        kept = self.add('ended', 'auto')
        self.metadata.return_value = dict(live_status='was_live', duration=600, url='signed-video')
        night.tick()
        night.remove(stale)
        self.probes.pop()()
        self.assertNotIn(stale, smart.probed)
        night.tick()
        self.probes.pop()()
        self.assertNotIn('url', smart.probed[kept][2])
        night.tick()
        self.assertEqual(self.started, [kept])
        self.assertEqual(smart.jobs[kept]['source_kind'], 'video')
        self.playback.assert_not_called()

    def test_reordering_survives_restart_and_next_recording_waits_for_exports(self):
        first, second, third = (self.add(name) for name in ('first', 'second', 'third'))
        night.move(third, night.Move(before=first))
        night.move(first, night.Move(before=None))
        self.assertEqual([r['id'] for r in night.summary()['items']], [third, second, first])
        night.tick()
        with self.assertRaises(HTTPException):
            night.move(third, night.Move(before=second))
        saved = smart.jobs.pop(third)
        saved.update(state='error', phase='Interrupted', next_index=13)
        self.recover.side_effect = lambda root: smart.jobs.setdefault(third, saved)
        night.tick()
        night.tick()
        self.resume.assert_called_once_with(third, night=True)
        self.assertEqual(smart.jobs[third]['next_index'], 13)
        saved.update(state='complete', rendering=2)
        night.tick()
        self.assertEqual(self.started, [third])
        saved.update(rendering=0, clips=2)
        night.tick()
        night.tick()
        self.assertEqual(self.started, [third, second])
        self.assertEqual(self.item(third)['clips'], 2)
        self.assertEqual(self.item(first)['state'], 'queued')

    def test_reloaded_stopped_checkpoint_differs_from_explicit_stop(self):
        key = self.add('reloaded')
        night.tick()
        job = smart.jobs[key]
        job.update(state='stopped',stop=Event(),next_index=12)
        night.tick()
        self.assertEqual(self.item(key)['state'],'queued')
        night.tick()
        self.resume.assert_called_once_with(key,night=True)
        job['stop'].set()
        job['state']='stopped'
        night.tick()
        self.assertEqual(self.item(key)['state'],'stopped')

    def test_live_stop_while_queue_paused_does_not_reconnect(self):
        key=self.add('liveOnWatch','live')
        night.tick()
        night.pause()
        stopped=Event()
        stopped.set()
        smart.jobs[key].update(state='stopped',stop=stopped)
        night.tick()
        self.assertEqual(self.item(key)['state'],'stopped')

    def test_interrupted_export_retries_only_unfinished_render(self):
        key = self.add('source')
        night.tick()
        smart.jobs[key].update(state='complete', clips=1, phase='Finished analysis')
        self.renders.return_value = {
            'saved': dict(state='completed', job_id='good'),
            'unfinished': dict(state='interrupted', job_id='left'),
        }
        night.tick()
        self.retry_export.side_effect = lambda job_id: smart.jobs[key].update(rendering=1)
        night.tick()
        self.retry_export.assert_called_once_with('left')
        self.resume.assert_not_called()
        self.assertEqual(self.started, [key])
        self.assertEqual(self.item(key)['state'], 'running')

    def test_priority_lanes_and_pause_do_not_stop_live_capture(self):
        file = self.add('first')
        stream = self.add('stream', 'live')
        with self.assertRaises(HTTPException):
            night.move(file, night.Move(before=stream))
        night.tick()
        self.assertEqual(self.started, [stream])
        night.pause()
        night.tick()
        self.assertFalse(smart.jobs[stream]['yield_event'].is_set())
        self.assertEqual(self.item(file)['state'], 'queued')
        self.assertFalse(night.summary()['active'])

    def test_network_retries_through_five_minutes_and_moves_on_at_eight(self):
        key = self.add('video', 'video')
        fallback = self.add('next')
        night.tick()
        started = self.now
        job = smart.jobs[key]
        for elapsed in range(0, 480, 30):
            self.assertEqual(job['state'], 'processing')
            job.update(state='error', detail='Connection reset by peer', next_index=4)
            night.tick()
            row = self.item(key)
            self.assertEqual(row['retry_until'], started + 480)
            self.assertEqual(row['next_try'], started + elapsed + 30)
            self.now += 29
            night.tick()
            self.assertEqual(self.item(key)['state'], 'waiting')
            self.assertEqual(self.started, [key])
            self.now += 1
            night.tick()
        self.assertEqual(self.item(key)['state'], 'failed')
        self.assertEqual(self.resume.call_count, 15)
        night.tick()
        self.assertEqual(self.started, [key, fallback])

    def test_network_returns_on_sixth_minute_and_later_outage_has_own_budget(self):
        key = self.add('video', 'video')
        night.tick()
        job = smart.jobs[key]
        job.update(state='error', detail='Network is unreachable', next_index=3)
        night.tick()
        self.now += 360
        night.tick()
        self.resume.assert_called_once_with(key, night=True)
        job.update(state='error', detail='Network is unreachable', next_index=4)
        night.tick()
        self.assertEqual(self.item(key)['retry_until'], self.now + 480)
        self.now += 30
        night.tick()
        job.update(state='complete', clips=2)
        night.tick()
        self.assertEqual(self.item(key)['state'], 'completed')
        self.assertEqual(self.item(key)['retry_until'], 0)
        self.assertEqual(self.started, [key])

    def test_successful_link_recheck_while_busy_cancels_stale_network_deadline(self):
        first = self.add('long')
        night.tick()
        second = self.add('watch', 'auto')
        self.metadata.side_effect = [ConnectionError('Network is unreachable'), dict(duration=1200)]
        night.tick()
        self.probes.pop()()
        self.assertEqual(self.item(second)['state'], 'waiting')
        self.now += 30
        night.tick()
        self.probes.pop()()
        self.now += 500
        night.tick()
        row = self.item(second)
        self.assertEqual((row['state'], row['kind'], row['retry_until']), ('queued', 'video', 0))
        smart.jobs[first].update(state='complete')
        night.tick()
        night.tick()
        self.assertEqual(self.started, [first, second])

    def test_non_network_failures_skip_after_two_retries_and_allow_manual_retry(self):
        key = self.add('broken')
        fallback = self.add('next')
        night.tick()
        job = smart.jobs[key]
        for delay in (30, 60):
            job.update(state='error', detail='Invalid transcript', clips=2, reviews=1)
            night.tick()
            self.assertEqual(self.item(key)['next_try'], self.now + delay)
            self.now += delay
            night.tick()
            self.assertEqual(job['state'], 'processing')
        job.update(state='error')
        night.tick()
        night.tick()
        row = self.item(key)
        self.assertEqual((row['state'], row['clips'], row['reviews']), ('failed', 2, 1))
        self.assertEqual(self.started, [key, fallback])
        smart.jobs[fallback].update(state='complete')
        night.tick()
        night.tick()
        self.assertFalse(night.summary()['active'])
        night.retry(key)
        with self.assertRaises(HTTPException):
            night.retry(key)
        self.assertEqual(self.item(key)['attempts'], 0)
        night.tick()
        self.assertEqual(self.resume.call_count, 3)
        self.assertEqual(self.started, [key, fallback])
        self.assertEqual(self.item(key)['state'], 'running')

    def test_live_worker_exhaustion_does_not_start_a_second_recovery_window(self):
        key = self.add('live', 'live')
        night.tick()
        smart.jobs[key].update(state='error', detail='Network is unreachable',
                               connection={'status': 'Recovery failed'})
        night.tick()
        self.assertEqual(self.item(key)['state'], 'failed')
        self.reconnect.assert_not_called()
