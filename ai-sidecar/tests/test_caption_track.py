import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import get_args

from caption_track import CaptionStyle,prepare_fonts
from caption_preview import CaptionSample,excerpt,render_caption_preview
from editing import Captions,default_edit,remap_words,subtitle_text
from live_capture import FFMPEG
from quality import Quality


def page(words,style='highlight',**settings):
    track = [{'start':j*.5,'end':j*.5+.48,'text':text} for j,text in enumerate(words)]
    return subtitle_text(track,Captions(style=style,**settings),720,1280)


class CaptionTrack(unittest.TestCase):
    def test_styles_and_animation(self):
        self.assertEqual(len(get_args(CaptionStyle)),8)
        self.assertIn(r'\kf50',page(['Keep','talking'],'karaoke'))
        self.assertIn(r'\t(0,110',page(['Keep'],'pop'))
        self.assertIn(r'\fad(140,70)',page(['Keep'],'entrance'))
        self.assertIn('&H60101010',page(['Keep'],'boxed'))
        self.assertIn('Keep',page(['Keep'],'bold'))
        self.assertEqual(page(['Keep','talking'],'highlight').count('Dialogue:'),2)

    def test_position_and_unbroken_words(self):
        self.assertIn(r'\pos(360,384)',page(['hello'],y=30))
        # An extreme anchor must move inwards for a long unbroken word.
        text=page(['W'*32],x=90,y=10,size=120)
        self.assertNotIn(r'\pos(648,',text)
        self.assertIn('W'*32,text)
        self.assertNotIn(r'{\pos(1,2)}',page([r'{\pos(1,2)}']))

    def test_highlights(self):
        row={'settings':Quality().model_dump(),'output_mode':'highlights'}
        self.assertFalse(default_edit(row).captions.enabled)
        captions=default_edit(row|{'captions_enabled':True}).captions
        self.assertTrue(captions.enabled)
        self.assertEqual((captions.style,captions.y),('podcast',80))

    def test_timeline_after_cut(self):
        intervals=[(103,108),(112,125)]
        spans,offset=excerpt(intervals,106)
        self.assertEqual((spans,offset),([(106,108),(112,114)],3))
        spans,offset=excerpt(intervals,110)
        self.assertEqual((spans,offset),([(112,116)],5))
        self.assertEqual(remap_words([dict(start=12,end=13,text='yes')],100,intervals)[0]['start'],offset)
        with self.assertRaises(ValueError):excerpt(intervals,125)

    def test_invalid_unicode_not_replaced(self):
        with self.assertRaisesRegex(ValueError,'U\\+FFFD'):page(['bad\ufffd'])
        with self.assertRaisesRegex(ValueError,'U\\+10FFFF'):page(['\U0010FFFF'])

    @unittest.skipUnless(sys.platform=='darwin' and Path(FFMPEG).exists(),'Mac OS fonts and local FFmpeg required')
    def test_unicode_and_emoji_in_libass(self):
        text=page(['Cool...','Quran俺方','🔥','😂'])
        self.assertIn('俺方',text)
        self.assertIn(r'\fnNoto Emoji',text)
        with tempfile.TemporaryDirectory() as folder:
            prepare_fonts(folder)
            (Path(folder)/'track.ass').write_text(text,encoding='utf-8')
            check=subprocess.run([FFMPEG,'-hide_banner','-loglevel','verbose','-f','lavfi','-i','color=s=720x1280:d=0.2',
                                  '-vf','ass=track.ass:fontsdir=fonts','-f','null','-'],cwd=folder,capture_output=True,check=True)
            logs=check.stderr.decode(errors='replace')
            self.assertIn('NotoEmoji',logs)
            self.assertNotIn('failed to find any fallback',logs)
            self.assertNotIn('Error opening font',logs)

    @unittest.skipUnless(Path(FFMPEG).exists(),'Local FFmpeg required')
    def test_all_styles_render_visibly(self):
        # Hash decoded raster frames so an empty file or identical no-op styles fail.
        frames=set()
        for style in get_args(CaptionStyle):
            result=render_caption_preview(CaptionSample(captions=Captions(style=style),resolution='720x720'))
            self.assertEqual(result.media_type,'video/mp4')
            frame=subprocess.run([FFMPEG,'-loglevel','error','-i','pipe:0','-ss','0.041',
                                  '-frames:v','1','-f','md5','-'],input=result.body,capture_output=True,check=True)
            frames.add(frame.stdout)
        self.assertEqual(len(frames),8)

    @unittest.skipUnless(Path(FFMPEG).exists(),'Local FFmpeg required')
    def test_short_preview_and_export_share_animated_track(self):
        from editor_api import CaptionCheck
        from editing import EditDecision
        from caption_preview import _clip
        from render_engine import filter_graph
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'source.mp4'
            subprocess.run([FFMPEG,'-loglevel','error','-f','lavfi','-i','color=size=640x360:duration=5:rate=24',
                            '-c:v','libx264','-threads','2',str(path)],check=True)
            source={'asset':str(path),'original':dict(start=20,end=25,available_start=20,available_end=25,source_origin=20)}
            words=[dict(start=0,end=1,text='Try'),dict(start=1,end=2,text='this')]
            edit=EditDecision(layout='source',resolution='source',fps=24,captions=Captions(style='karaoke',x=35,y=26))
            request=CaptionCheck(start=20,end=25,position=20.5,edit=edit,words=words)
            inputs,preview,track,_=_clip(request,source)
            export=filter_graph(edit,[(20,25)],20,640,360,False,words,source_size=(640,360))
            self.assertEqual(track,subtitle_text(words,edit.captions,640,360))
            prepare_fonts(tmp)
            (Path(tmp)/'captions.ass').write_text(track)
            def raster(args,graph,time):
                result=subprocess.run([FFMPEG,'-loglevel','error',*args,'-filter_complex',graph,'-map','[video]',
                                       '-ss',str(time),'-frames:v','1','-f','md5','-'],cwd=tmp,capture_output=True,check=True)
                return result.stdout
            final=raster(['-i',str(path)],export,.75)
            self.assertEqual(raster(inputs,preview,.25),final)
            self.assertNotEqual(raster(inputs,preview,.75),final)
