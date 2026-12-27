"""Synthetic live ledgers and replay metadata. No network, MLX, or user library."""
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import inference
import passage_review as review
from quality import Quality
import quality_store
import recorded_analysis as analysis
import smart_capture as smart
import source_index as ix


class LiveHighlights(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.q = Quality(overlap=30)
        self.job = dict(id='live-fixture', source_kind='live', output_mode='highlights',
                        storage_root=temp.name, scratch=temp.name, title='Fixture',
                        archive={'folder': temp.name}, captured_segments=[], gaps=[],
                        next_index=0, intervals=[], stop=threading.Event(), state='processing',
                        reclaimed_bytes=0, models={'context': 4096})
        self.enterContext(patch.dict(os.environ, CLIPFORGE_DB=str(self.root/'test.db')))
        self.enterContext(patch.object(inference, 'stage'))
        self.enterContext(patch.object(inference, 'configure'))
        self.enterContext(patch.object(ix, 'versions', return_value={'models': {}}))
        self.index = self.enterContext(patch.object(ix, 'index', side_effect=self.index_fixture))
        self.publish = self.enterContext(patch.object(analysis, 'publish_plan'))

    @staticmethod
    def index_fixture(job, part, start, end, q, generation):
        # Write genuine timeline rows with no proposed events. Only media analysis
        # is simulated. Review, rolling ranges, checkpoints and retirement are real.
        ix.store(job, job['next_index'], start, end, [], {'visual': []}, [], {}, q,
                 generation=generation)

    def segment(self, start, end, generation=0):
        rows = self.job['captured_segments']
        path = self.root/f'part-{len(rows):05d}.mp4'
        path.write_bytes(b'closed segment')
        rows.append([str(path), start, end, generation])
        return rows[-1]

    def feed(self, start, end, generation=0, finished=False):
        row = self.segment(start, end, generation)
        analysis.live_highlights(self.job, Path(row[0]), row, self.q, finished)

    def reload(self):
        self.job = smart._load_checkpoint(self.root/'progress.json')
        self.assertIsNotNone(self.job)

    def test_wait_for_one_minute_and_overlap_while_recording(self):
        self.feed(0, 60)
        self.feed(60, 89.5)
        self.publish.assert_not_called()
        self.assertIn('Waiting', self.job['selection_reason'])
        self.feed(89.5, 90)
        self.publish.assert_called_once()
        plan = self.publish.call_args.args[1]
        self.assertEqual(plan['range'], [0, 3])
        self.assertEqual(plan['quality']['shape'], 'landscape')
        self.assertEqual(plan['quality']['layout'], 'full_frame')
        self.assertFalse(self.job['finalized_tail'])

    def test_cross_window_payoff_waits_for_context_and_is_not_selected_twice(self):
        def index_story(job, part, start, end, q, generation):
            timeline = [(1, 2, 'Question?'), (118, 119, 'Answer.'),
                        (228, 230, 'Conclusion.'), (300, 302, 'New topic.')]
            words = [dict(start=a, end=b, text=text) for a, b, text in timeline if start <= a < end]
            proposal = dict(start=110, end=120, supported=True, content_type='podcast',
                            evidence='A question and response', title='Discussion', score=90,
                            detector={'event_key': 'discussion'})
            ix.store(job, job['next_index'], start, end, words, {'visual': []},
                     [proposal] if start == 0 else [], {}, q, generation=generation)

        self.index.side_effect = index_story
        answer = review.Review(keep=True, complete=True, coherent=True, setup=0, core=1,
                               payoff=2, context_score=92, audience_value=90,
                               title='Discussion', reason='Complete answer')
        with patch.object(ix, 'query', return_value=answer):
            self.feed(0, 120)
            self.feed(120, 240)
            self.assertEqual(self.publish.call_args.args[1]['selected'], [])
            self.feed(240, 360)
            chosen, = self.publish.call_args.args[1]['selected']
            self.assertLessEqual(chosen['start'], 1)
            self.assertGreaterEqual(chosen['end'], 230)
            self.assertLess(chosen['end'], 300)
            self.job['intervals'].append([chosen['start'], chosen['end']])
            analysis.finish_live(self.job, self.q)
            self.assertEqual(self.publish.call_args.args[1]['selected'], [])

    def test_finish_after_restart_releases_tail_once_without_extra_context(self):
        self.feed(0, 60)
        self.reload()
        self.assertEqual(self.job['continuous_seconds'], 60)
        self.job['stop'].set()
        analysis.finish_live(self.job, self.q)
        self.reload()
        self.assertTrue(self.job['finalized_tail'])
        analysis.finish_live(self.job, self.q)
        self.publish.assert_called_once()
        self.assertEqual(self.publish.call_args.args[1]['range'], [0, 1])
        self.index.assert_called_once()

    def test_end_before_minimum_does_not_pad(self):
        self.feed(0, 59.97, finished=True)
        analysis.finish_live(self.job, self.q)
        self.publish.assert_not_called()
        self.assertTrue(self.job['finalized_tail'])
        self.assertIn('Less than one', self.job['selection_reason'])

    def test_gap_resets_wait_even_if_generation_number_is_unchanged(self):
        self.feed(0, 50)
        self.feed(100, 180)
        self.publish.assert_not_called()
        self.assertEqual(self.job['continuous_seconds'], 80)
        self.feed(180, 210)
        self.assertEqual(self.publish.call_args.args[1]['range'], [1, 3])

    def test_worker_finishes_previous_generation_before_restart(self):
        self.segment(0, 60)
        self.segment(140, 200, generation=1)
        self.job['gaps'] = [[60, 140]]
        with patch.object(quality_store, 'settings', return_value=self.q), \
                patch.object(smart.scheduler, 'ahead', return_value=None), \
                patch.object(smart.live, 'record', side_effect=AssertionError('No live connection')):
            smart.work(self.job)
        self.assertEqual(self.job['state'], 'complete', self.job['detail'])
        self.assertEqual([c.args[1]['range'] for c in self.publish.call_args_list],
                         [[0, 1], [1, 2]])
        self.assertEqual(self.job['continuous_seconds'], 60)
        self.assertTrue(self.job['finalized_tail'])

    def test_rolling_buffer_preserves_only_required_footage_after_restart(self):
        for i in range(13):
            self.feed(120*i, 120*(i+1))
            if i == 9:
                self.reload()
            if i < 8:
                continue
            first = self.job['continuous_start']
            self.assertEqual(self.publish.call_args.args[1]['range'], [first, i+1])
            coverage = self.job['continuous_seconds']
            self.assertGreaterEqual(coverage, 900+self.q.overlap)
            self.assertLess(coverage, 900+self.q.overlap+120)
            for index, row in enumerate(self.job['captured_segments']):
                self.assertEqual(Path(row[0]).exists(), index >= first)
                self.assertTrue(ix.file(self.job, index).exists())
        self.assertGreater(self.job['reclaimed_bytes'], 0)

    def test_retry_after_review_failure_reuses_index_and_keeps_source(self):
        self.feed(0, 120)
        self.publish.reset_mock()
        with patch.object(review, 'plan', side_effect=ValueError('interrupted')):
            with self.assertRaisesRegex(ValueError, 'interrupted'):
                self.feed(120, 240)
        self.assertEqual(self.job['next_index'], 1)
        row = self.job['captured_segments'][1]
        self.assertTrue(Path(row[0]).is_file())
        self.assertTrue(ix.file(self.job, 1).exists())
        analysis.live_highlights(self.job, Path(row[0]), row, self.q, False)
        self.assertEqual(self.index.call_count, 2)
        self.assertEqual(self.job['next_index'], 2)
        self.publish.assert_called_once()

    def test_stale_generation_or_wrong_clock_is_reindexed(self):
        ix.store(self.job, 0, 0, 120, [], {'visual': []}, [], {}, self.q, generation=0)
        self.feed(0,120,generation=2)
        self.assertEqual(ix.read(self.job,0)['generation'],2)
        ix.store(self.job, 1, 121, 241, [], {'visual': []}, [], {}, self.q, generation=2)
        self.feed(120,240,generation=2)
        self.assertEqual(ix.read(self.job,1)['start'],120)
        self.assertEqual(self.index.call_count,2)

    def test_live_passage_cannot_join_across_an_outage(self):
        self.segment(0, 120)
        self.segment(140, 260, generation=1)
        parts = [dict(index=i, start=r[1], end=r[2])
                 for i, r in enumerate(self.job['captured_segments'])]
        with patch.object(smart, 'join_parts') as join, \
                patch.object(analysis.shutil, 'disk_usage') as disk:
            disk.return_value.free = 10 * 1024**3
            with self.assertRaisesRegex(ValueError, 'interrupted'):
                analysis.retain(self.job, {'start': 30, 'end': 230}, parts)
            join.assert_not_called()


class ReplayAvailability(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.job = dict(id='replay-fixture', source_kind='auto', output_mode='highlights',
                        url='https://www.youtube.com/watch?v=fixture', scratch=temp.name,
                        storage_root=temp.name, start_date='2026-01-01', started_at='2026-01-01')
        self.info = self.enterContext(patch.object(smart, 'recording_info'))

    def test_processing_replay_even_with_duration_must_wait_then_can_retry(self):
        self.info.side_effect = [dict(live_status='post_live', duration=360),
                                 dict(live_status='was_live', duration=720)]
        with self.assertRaisesRegex(ValueError, 'complete replay.*processing'):
            smart.prepare_video(self.job)
        self.assertNotIn('video_info', self.job)
        self.assertNotIn('archive', self.job)
        self.assertEqual(smart.prepare_video(self.job)['duration'], 720)
        self.assertEqual(self.job['source_kind'], 'video')
        self.assertEqual(self.info.call_count, 2)

    def test_ended_without_duration_and_upcoming_are_not_recordings(self):
        for status in ('was_live', 'is_upcoming'):
            with self.subTest(status=status):
                self.info.return_value = dict(live_status=status)
                with self.assertRaisesRegex(ValueError, 'complete replay'):
                    smart.prepare_video(dict(self.job))

    def test_replay_identity_cannot_change_on_resume(self):
        self.job['remote_identity'] = ['Youtube', 'fixture', 720]
        self.info.return_value = dict(live_status='was_live', duration=360,
                                      extractor_key='Youtube', id='fixture')
        with self.assertRaisesRegex(ValueError, 'recording changed'):
            smart.prepare_video(self.job)
        self.assertNotIn('archive', self.job)
