import unittest
from pathlib import Path
from typing import get_args
from unittest.mock import patch

from subject_framing import Frame, portrait, shot_plan, speaker_turns, follow
from quality import FramingPolicy, ContentType, Quality, Boundary
from context_ai import STRATEGIES, align, fallback
from editing import Crop,default_edit
from render_engine import remap_layout
from auto_framing import frame_candidate,video_regions

policy = FramingPolicy()


def conversation(speakers, count=3):
    words = []
    frames = []
    for i,key in enumerate(speakers):
        words.append((i*.5,i*.5+.35,1))
        for j in range(3):
            faces = {k:(.05+k*(.82/(count-1)),.28,.07,.13,10 if k==key else .2)
                     for k in range(count)}
            frames.append(Frame(i*.5+j/6,faces))
    return frames,words


class SpeakerTests(unittest.TestCase):
    def test_full_content_path(self):
        import feedback,smart_capture
        self.assertEqual(set(STRATEGIES),set(get_args(ContentType)))
        for k in STRATEGIES:
            self.assertEqual(Quality(content_type=k).content_type,k)
            request=smart_capture.Request(storage_root=str(Path(__file__).parent),source_kind='live',url='https://www.twitch.tv/fixture',content_type=k)
            self.assertEqual(request.content_type,k)
            saved=feedback.Feedback(status='approved',start=0,end=20,corrected_content=k)
            self.assertEqual(saved.corrected_content,k)
        for text,expected in [('our judges','standup'),('penalty kick','sports'),('behind the scenes','vlog'),
                              ('movie clip','movie'),('next slide','education'),('keynote','speech'),('encore','music')]:
            self.assertEqual(fallback(text),expected)

    def test_questions_and_applause(self):
        words=[dict(text=text,start=i,end=i+.9) for i,text in enumerate(['Previous.','What','happened?','I','fell!'])]
        b=Boundary(start=3,end=5,climax=4,payoff_end=4.9,complete=True,context_score=90,reason='fixture')
        refined=align(b,words,15,Quality(),'standup',[dict(time=5.5,event='laughter'),dict(time=12,event='applause')])
        self.assertLess(refined.start,1)
        self.assertEqual(refined.end,7)
        self.assertEqual(refined.reaction_end,7)
        unfinished=b.model_copy(update={'complete':False})
        self.assertEqual(align(unfinished,words,15,Quality(),'standup'),unfinished)

    def test_preserve_slides_and_context(self):
        for kind in ('education','speech','general'):
            scene={'type':kind,'boxes':{'shared_screen':{'x':.15}}}
            self.assertEqual(video_regions(Path(__file__),0,4,scene)['mode'],'fit')
        frames,words=conversation([1]*5)
        for kind in ('movie','music','vlog','general','speech'):
            self.assertIsNone(shot_plan(frames,words,kind,16/9,policy,[])[0]['crop'])
        frames=[Frame(i/6,{},(.12,.21) if i<6 else (.78,.9)) for i in range(12)]
        parts=shot_plan(frames,[],'sports',16/9,policy,[])
        self.assertGreater(parts[-1]['crop']['x'],parts[0]['crop']['x'])
        self.assertGreaterEqual(parts[0]['crop']['width'],.68)

    def test_rebased_and_edited_tracks(self):
        frames,times=conversation([0]*4+[1]*4)
        words=[dict(start=a+18,end=b+18,text='word') for a,b,_ in times]
        with patch('subject_framing.sample_shots',return_value=([frames],16/9)):
            result=follow('test',18,22,{'type':'podcast'},words)
        self.assertEqual([r['start'] for r in result['timeline']],[0.,2.])
        record=dict(start=118,auto_framing=result,source_raw=True,content_type='podcast',settings=Quality().model_dump())
        self.assertEqual(default_edit(record).captions.y,62)
        self.assertEqual(default_edit(record).layout,'follow')
        record['settings']['caption_y']=37
        self.assertEqual(default_edit(record).captions.y,37)
        layout=remap_layout(record,[(118.5,119),(119.5,122)],30,{1:None})
        self.assertEqual([(r['start_frame'],r['end_frame']) for r in layout],[(0,15),(15,30),(30,90)])
        self.assertIsNone(layout[-1]['crop'])
        self.assertIsNotNone(result['timeline'][-1]['crop'])
        custom=Crop(x=.4,width=.35)
        self.assertEqual(remap_layout(record,[(118,121)],30,{1:custom})[-1]['crop'],custom.model_dump())

    def test_held_candidate_uses_its_original_category(self):
        b=Boundary(start=12,end=25,climax=20,payoff_end=22,reaction_end=24,complete=True,context_score=95,reason='fixture')
        record=dict(content_type='standup',scene={},transcript=[],source_file='window.mp4')
        with patch('auto_framing.video_regions',return_value={'regions':None}) as call:
            frame_candidate(record,b,Quality())
        self.assertEqual(call.call_args.args[3]['type'],'standup')
        self.assertEqual(call.call_args.kwargs['reactions'],[(10,12)])

    def test_no_switch_for_interjections(self):
        for n in (1,2):
            frames,words = conversation([0]*5+[1]*n+[0]*5+[2]*4)
            self.assertEqual(speaker_turns(frames,words,policy),[(0,0),((10+n)/2,2)])
            plan = shot_plan(frames,words,'podcast',16/9,policy,[])
            self.assertEqual([r['subject'] for r in plan],[0,2])

    def test_first_speaker_pauses_before_their_first_full_sentence(self):
        frames,words = conversation([0,None,None,None,0,0,0,0,1,1,1,1])
        self.assertEqual(speaker_turns(frames,words,policy),[(0,0),(4,1)])
        frames,words = conversation([1,None,None,None,0,0,0,0,1,1,1,1])
        self.assertEqual(speaker_turns(frames,words,policy),[(2,0),(4,1)])

    def test_listener_motion_while_main_speaker_continues(self):
        frames,words = conversation([0]*4+[1]*3+[0]*4+[1]*3)
        for frame in frames[12:21]:
            frame.faces[0] = (*frame.faces[0][:4],6.5)
        self.assertEqual(speaker_turns(frames,words,policy),[(0,0),(5.5,1)])

    def test_short_mid_phrase_motion_vs_complete_reply(self):
        frames,times = conversation([0]*5+[1]*3+[0]*5)
        for frame in frames:
            frame.time *= .7
        words = [dict(start=a*.7,end=b*.7,text='word') for a,b,_ in times]
        with patch('subject_framing.sample_shots',return_value=([frames],16/9)):
            plan = follow('test',0,4.55,{'type':'podcast'},words)
            self.assertEqual([r['subject'] for r in plan['timeline']],[0])
            words[4]['text']='word?'
            plan = follow('test',0,4.55,{'type':'podcast'},words)
            self.assertEqual([r['subject'] for r in plan['timeline']],[0,1,0])

    def test_portrait_closeup_fills_frame(self):
        box = portrait((.3,.15,.19,.38),[],16/9)
        self.assertAlmostEqual(box['width']*16/9/box['height'],9/16)
        self.assertAlmostEqual(box['x']+box['width']/2,.395)

    def test_many_turns_and_neighbours(self):
        frames,words = conversation([k for k in [0,1,2,3,1,0,2] for _ in range(4)],4)
        plan = shot_plan(frames,words,'podcast',16/9,policy,[])
        self.assertEqual([r['subject'] for r in plan],[0,1,2,3,1,0,2])
        for run in plan:
            crop = run['crop']
            left,right = crop['x'],crop['x']+crop['width']
            for key,(x,_,w,_,_) in frames[0].faces.items():
                if key==run['subject']:
                    self.assertTrue(left<=x and right>=x+w)
                else:
                    self.assertTrue(left>=x+w or right<=x)

    def test_blind_motion_does_not_switch(self):
        frames,words = conversation([0]*6)
        self.assertFalse(speaker_turns(frames,[],policy))
        for f in frames:
            f.faces[1] = (*f.faces[1][:4],10)
        self.assertFalse(speaker_turns(frames,words,policy))
        self.assertIsNone(shot_plan(frames,words,'podcast',16/9,policy,[])[0]['crop'])

    def test_closeup_and_ambiguous_neighbours(self):
        for x in (0,.45,.84):
            box = portrait((x,.15,.16,.35),[],16/9)
            self.assertLess(box['width'],1)
            self.assertGreaterEqual(box['height'],.8)
            self.assertLessEqual(box['x'],x)
            self.assertGreaterEqual(box['x']+box['width'],x+.16)
        self.assertIsNone(portrait((.2,.1,.2,.3),[(.3,.2,.2,.3)],16/9))

    def test_performer_judge_response_and_wide_reaction(self):
        frames,words = conversation([0]*4+[1]*4+[0]*6,5)
        plan = shot_plan(frames,words,'standup',16/9,policy,[(5.5,7)])
        self.assertEqual([r['subject'] for r in plan],[0,1,0,'wide'])
        self.assertIsNone(plan[-1]['crop'])
        self.assertEqual(plan[1]['crop']['height'],1)
