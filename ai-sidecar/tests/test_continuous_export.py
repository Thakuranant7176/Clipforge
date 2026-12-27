"""End-to-end landscape export with a synthetic clock and an isolated library."""
from fractions import Fraction
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import editing
import live_capture as live
from media_timeline import media_info
from quality import Quality
import quality_store
import quality_api
import render_engine
import smart_capture


class ContinuousExport(unittest.TestCase):
    def test_continuous_source_clock_with_optional_captions(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(
                os.environ, CLIPFORGE_DB=str(Path(temp)/'fixture.db')):
            asset = Path(temp)/'Clips/.review/fixture/passage.mp4'
            asset.parent.mkdir(parents=True)
            # Color changes at known source seconds make skipped, repeated or
            # reordered footage visible, especially at the 120-second boundary.
            pattern = ("color=c=black:s=320x180:r=12:d=132,"
                       "drawbox=c=blue:t=fill:enable='gte(t,5)*lt(t,64)',"
                       "drawbox=c=lime:t=fill:enable='gte(t,64)*lt(t,120)',"
                       "drawbox=c=red:t=fill:enable='gte(t,120)*lt(t,131)'")
            smart_capture.ffmpeg([
                '-f', 'lavfi', '-i', pattern, '-f', 'lavfi', '-i', 'sine=f=440:d=132:r=48000',
                '-c:v', 'libx264', '-threads', '2', '-preset', 'ultrafast', '-c:a', 'aac',
                str(asset)], temp)
            # This retained excerpt starts 1,000 seconds into the original.
            record = dict(source_origin=1000, available_start=1000, available_end=1132,
                          start=1005, end=1131, source_raw=True, title='One conversation',
                          output_mode='highlights', content_type='podcast',
                          settings=Quality().model_dump(),
                          transcript=[dict(start=119, end=121, text='Conclusion')])
            for enabled in (False, True):
                with self.subTest(captions=enabled):
                    clip = dict(record, session_id=f'fixture-{enabled}', captions_enabled=enabled, start=1004, end=1132)
                    key = quality_store.add_candidate(clip, 'validated', str(asset))
                    edit = editing.default_edit(clip)
                    self.assertEqual(edit.posting.hashtags,'')
                    self.assertEqual(edit.captions.enabled, enabled)
                    self.assertEqual(edit.captions.style, 'podcast')
                    self.assertEqual((edit.layout, edit.fps), ('fit', 'source'))
                    payload = dict(candidate_id=key, asset=str(asset), record=clip, automatic=True,
                                   start=record['start'], end=record['end'], edit=edit.model_dump())
                    result = render_engine.render(payload, threading.Event(), lambda _: None)
                    path = Path(result['path'])
                    self.assertEqual(quality_store.candidate(key)['output'], str(path))
                    shown=next(c['original'] for c in quality_api.gallery() if c['id']==key)
                    self.assertEqual((shown['start'],shown['end']),(1005,1131))
                    self.check_export(path, enabled)
                    self.assertTrue(asset.is_file())

    def check_export(self, path, enabled):
        plan = json.loads(path.with_suffix('.edit.json').read_text())
        self.assertEqual(plan['output_mode'], 'highlights')
        self.assertEqual(plan['intervals'], [[1005, 1131]])
        self.assertEqual(plan['edit']['cuts'], [])
        self.assertIsNone(plan['framing'])
        self.assertEqual(plan['words'], [dict(start=114, end=116, text='Conclusion')])
        self.assertNotIn('#shorts', plan['edit']['posting']['hashtags'].lower())
        captions = path.with_suffix('.ass')
        self.assertEqual(captions.exists(), enabled)
        if enabled:
            self.assertIn('Conclusion', captions.read_text())

        duration, streams = media_info(path)
        video = next(s for s in streams if s['codec_type']=='video')
        audio = next(s for s in streams if s['codec_type']=='audio')
        self.assertEqual((video['width'], video['height']), (320, 180))
        self.assertEqual(Fraction(video['avg_frame_rate']), 12)
        self.assertAlmostEqual(duration, 126, delta=.05)
        for key in ('start_time', 'duration'):
            self.assertAlmostEqual(float(video[key]), float(audio[key]), delta=.05)

        # Decode every frame and inspect an upper corner outside the captions.
        pixels = subprocess.run([
            live.FFMPEG, '-v', 'error', '-xerror', '-i', str(path), '-an',
            '-vf', 'crop=32:32:16:16,scale=1:1', '-fps_mode', 'passthrough',
            '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'], check=True, capture_output=True).stdout
        self.assertEqual(len(pixels), 126*12*3)
        colors = []
        for i in range(0, len(pixels), 3):
            rgb = pixels[i:i+3]
            self.assertGreater(max(rgb), 180, f'Unexpected dark frame at {i//3}')
            colors.append(rgb.index(max(rgb)))
        self.assertEqual(colors, [2]*(59*12) + [1]*(56*12) + [0]*(11*12))

        # Only the caption adds contrast to the solid green picture at 114.5s.
        picture = subprocess.run([
            live.FFMPEG, '-v', 'error', '-ss', '114.5', '-i', str(path), '-an',
            '-frames:v', '1', '-pix_fmt', 'gray', '-f', 'rawvideo', '-'],
            check=True, capture_output=True).stdout
        self.assertEqual(max(picture)-min(picture) > 30, enabled)
