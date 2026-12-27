import unittest,tempfile,os
from unittest.mock import patch
from quality import *
import directors
import quality_store as store

class DirectorIntegration(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=os.environ.get('CLIPFORGE_DB');os.environ['CLIPFORGE_DB']=self.tmp.name+'/db'
 def tearDown(self):
  if self.old:os.environ['CLIPFORGE_DB']=self.old
  else:os.environ.pop('CLIPFORGE_DB',None)
  self.tmp.cleanup()
 def test_held_podcast_rebases_speech_and_reuses_content(self):
  import held_moments
  q=Quality()
  job=dict(id='held',url='local',scratch=self.tmp.name,framing_mode='auto')
  old=dict(session_id='held',source='local',source_group='same',streamer='test',source_raw=True,
           model='test',prompt_version='test',schema_version=2,event_key='event',score=95,title='Talk',
           settings=q.model_dump(),held_for_overlap=True,source_origin=0,available_end=120,
           start=100,end=119,content_type='podcast',scene={'type':'podcast'},
           director=dict(start=100,end=119,climax=110,payoff_end=118,complete=True,context_score=95,reason='test'),
           detector=dict(start=100,end=119,supported=True))
  store.add_candidate(old,'awaiting additional context')
  words=[dict(start=11,end=11.5,text='test')]
  plan={'mode':'follow','regions':None,'timeline':[dict(start=0,end=19,crop=dict(x=.1,y=0,width=.3,height=1))]}
  with patch('auto_framing.video_regions',return_value=plan) as detect:
   rows=held_moments.resume(job,q,90,150,30,False,words,{'scene':{'type':'gaming'}})
  self.assertEqual(len(rows),1)
  self.assertEqual(detect.call_args.args[1:],(10,29,{'type':'podcast'}))
  self.assertEqual(detect.call_args.kwargs['words'],words)
  self.assertEqual(store.candidate(rows[0]['candidate_id'])['original']['auto_framing'],plan)
  store.update_candidate(rows[0]['candidate_id'],'exported')
  self.assertEqual(held_moments.resume(job,q,90,150,30,False,words,{}),[])

 def test_three_roles_single_service(self):
  calls=[]
  def fake(role,model,payload):
   calls.append(role)
   if model is Detection:return Detection(candidates=[Candidate(start=30,end=80,title='Payoff',evidence='timed speech',event_key='e',supported=True,scores={'entertainment':95,'context':95,'payoff':95})]),'detector'
   if model is Boundary:return Boundary(start=30,end=100,climax=60,payoff_end=75,reaction_end=95,complete=True,context_score=95,reason='Delayed reaction retained'),'director'
   return Edit(caption_style='clean',reason='Clear captions'),'editor'
  words=[{'start':i,'end':i+.9,'text':'speech'} for i in range(0,300)]
  with patch.object(directors,'ask',fake):r=directors.run(words,300,False,Quality(grounded_review=False),{}, {'id':'s','url':'https://example.test','scratch':self.tmp.name},0)
  self.assertEqual(len(r['moments']),1);self.assertEqual(r['moments'][0]['end'],100)
  self.assertIn('Editing Director',calls);self.assertTrue(any('verifier' in x for x in calls))
  rows=store.candidates();self.assertEqual(len(rows),2);self.assertEqual(rows[0]['original']['chat'],None)
 def test_live_short_requires_a_complete_payoff_and_skips_overlong_events(self):
  for seconds,context,payoff,expected in ((12,91,11,1),(39,93,38,1),(66,97,65,1),
                                          (66,80,65,0),(66,97,38,0),(75,97,74,0)):
   with self.subTest(seconds=seconds,context=context,payoff=payoff):
    def fake(role,model,payload):
     if model is Detection:
      return Detection(candidates=[Candidate(start=0,end=seconds,title='Event',evidence='timed speech',
          event_key='event',supported=True,scores={'entertainment':98})]),'detector'
     if model is Boundary:
      return Boundary(start=0,end=seconds,climax=7,payoff_end=payoff,
          complete=True,context_score=context,reason='Full reaction'),'director'
     return Edit(caption_style='clean',reason='Clear'),'editor'
    key=str((seconds,context,payoff))
    job={'id':key,'url':'https://example.test','scratch':os.path.join(self.tmp.name,key)}
    words=[dict(start=i,end=i+.9,text='word') for i in range(120)]
    with patch.object(directors,'ask',fake):
     result=directors.run(words,120,True,Quality(),{},job,0)
    self.assertEqual(len(result['moments']),expected)
    if expected:self.assertEqual(result['moments'][0]['end'],seconds)
 def test_transcript_alignment(self):
  with self.assertRaises(ValueError):validate_words([{'start':400,'end':401}],300)
 def test_nan_boundary(self):
  with self.assertRaises(ValueError):Boundary(start=0,end=float('nan'),climax=1,payoff_end=2,complete=True,context_score=90,reason='x')
 def test_cross_window_continuation_and_pending_not_duplicate(self):
  job={'id':'cross','url':'https://example.test','scratch':self.tmp.name}
  def fake(role,model,payload):
   first=payload.get('duration')==300
   if model is Detection:return Detection(candidates=[Candidate(start=250 if first else 50,end=295 if first else 90,title='Event',evidence='speech',event_key='same',supported=True,scores={'entertainment':99})]),'d'
   if model is Boundary:return Boundary(start=240 if first else 45,end=299 if first else 112,climax=280 if first else 75,payoff_end=285 if first else 95,reaction_end=298 if first else 110,complete=not first,context_score=99,reason='continued'),'b'
   return Edit(caption_style='clean',reason='readable'),'e'
  q=Quality(minimum_score=50,second_pass=False,grounded_review=False)
  with patch.object(directors,'ask',fake):
   first=directors.run([{'start':i,'end':i+.9,'text':'speech'} for i in range(300)],300,False,q,{},job,0)
   self.assertEqual(first['moments'],[]);self.assertEqual(first['pending_start'],225)
   second=directors.run([{'start':i,'end':i+.9,'text':'speech'} for i in range(315)],315,False,q,{},job,225)
   self.assertEqual(len(second['moments']),1)
   final=next(r for r in store.candidates() if r['id']==second['moments'][0]['candidate_id'])
   self.assertEqual((final['original']['start'],final['original']['end']),(270,337))
   self.assertEqual(final['original']['source_origin']+final['original']['director']['climax'],300)
 def test_repeated_video_import_identity(self):
  self.assertEqual(directors.source_group('https://youtu.be/abc?x=1'),directors.source_group('https://www.youtube.com/watch?v=abc&pp=tracking'))
 def test_retry_cached_prediction_remains_renderable(self):
  calls=[]
  def fake(role,model,payload):
   calls.append(role)
   if model is Detection:return Detection(candidates=[Candidate(start=30,end=80,title='Payoff',evidence='speech',event_key='e',supported=True,scores={'entertainment':95})]),'d'
   if model is Boundary:return Boundary(start=30,end=100,climax=60,payoff_end=75,reaction_end=95,complete=True,context_score=95,reason='Complete'),'b'
   return Edit(caption_style='clean',reason='Clear'),'e'
  words=[{'start':i,'end':i+.9,'text':'speech'} for i in range(300)];job={'id':'retry','url':'https://example.test','scratch':self.tmp.name}
  with patch.object(directors,'ask',fake):
   a=directors.run(words,300,True,Quality(grounded_review=False),{},job,0);count=len(calls)
   b=directors.run(words,300,True,Quality(grounded_review=False),{},job,0)
  self.assertEqual(len(calls),count);self.assertEqual(a['moments'][0]['candidate_id'],b['moments'][0]['candidate_id'])
 def test_evidence_rejection_skips_boundary_and_editor(self):
  from highlight_review import Review
  calls=[]
  def fake(role,model,payload):
   calls.append(role)
   if model is Detection:return Detection(candidates=[Candidate(start=10,end=30,title='Ordinary sponsor read',evidence='loud speech',event_key='ad',supported=True,scores={'entertainment':99})]),'d'
   if model is Review:return Review(decision='reject',kind='promotion',reason='No entertaining event beyond advertising'),'r'
   self.fail('Rejected event should not consume boundary or editing inference')
  with patch.object(directors,'ask',fake):result=directors.run([{'start':10,'end':11,'text':'our sponsor'}],60,True,Quality(grounded_review=True),{}, {'id':'review','url':'local','scratch':self.tmp.name},0)
  self.assertEqual(result['moments'],[]);self.assertEqual(len(calls),2);self.assertEqual(store.candidates()[0]['original']['evidence_review']['decision'],'reject')
 def test_low_final_score_cannot_bypass_threshold_via_review_state(self):
  def fake(role,model,payload):
   if model is Detection:return Detection(candidates=[Candidate(start=30,end=34,title='Weak short moment',evidence='speech',event_key='e',supported=True,scores={'entertainment':80})]),'d'
   if model is Boundary:return Boundary(start=30,end=34,climax=31,payoff_end=32,reaction_end=33,complete=True,context_score=95,reason='Short complete event'),'b'
   self.fail('Low-scoring event should not reach editing')
  with patch.object(directors,'ask',fake):result=directors.run([{'start':30,'end':30.1,'text':'speech'}],60,True,Quality(grounded_review=False),{}, {'id':'short','url':'local','scratch':self.tmp.name},0)
  self.assertEqual(result['moments'],[])
 def test_director_cannot_remove_cited_setup(self):
  from highlight_review import Review,Evidence
  def fake(role,model,payload):
   if model is Detection:return Detection(candidates=[Candidate(start=15,end=40,title='Reversal',evidence='speech',event_key='e',supported=True,scores={'entertainment':99})]),'d'
   if model is Review:return Review(decision='keep',kind='humour',setup=Evidence(start=15,end=17,quote='speech speech'),payoff=Evidence(start=30,end=32,quote='speech speech'),reason='Supported reversal'),'r'
   if model is Boundary:return Boundary(start=20,end=40,climax=30,payoff_end=32,reaction_end=35,complete=True,context_score=99,reason='Cuts setup incorrectly'),'b'
   self.fail('Unsafe boundary should not reach editing')
  with patch.object(directors,'ask',fake):result=directors.run([{'start':i,'end':i+.9,'text':'speech'} for i in range(60)],60,True,Quality(grounded_review=True),{}, {'id':'cut','url':'local','scratch':self.tmp.name},0)
  self.assertEqual(result['moments'],[])
 def test_grounded_unfinished_event_retains_context(self):
  from highlight_review import Review,Evidence
  def fake(role,model,payload):
   if model is Detection:return Detection(candidates=[Candidate(start=250,end=299,title='Challenge underway',evidence='speech',event_key='attempt',supported=True,scores={'entertainment':99})]),'d'
   if model is Review:return Review(decision='defer',kind='skill',setup=Evidence(start=250,end=252,quote='speech speech'),reason='Attempt starts before the recording boundary'),'r'
   self.fail('Unfinished event should wait for the next window before editing')
  with patch.object(directors,'ask',fake):result=directors.run([{'start':i,'end':i+.9,'text':'speech'} for i in range(300)],300,False,Quality(grounded_review=True),{}, {'id':'unfinished','url':'local','scratch':self.tmp.name},0)
  self.assertEqual(result['moments'],[]);self.assertEqual(result['pending_start'],235)
  self.assertEqual(store.candidates()[0]['state'],'awaiting additional context')
 def test_automatic_export_accepts_complete_short_clip(self):
  def fake(role,model,payload):
   if model is Detection:return Detection(candidates=[Candidate(start=10,end=18,title='Complete short joke',evidence='speech',event_key='short',supported=True,scores={'entertainment':99})]),'d'
   if model is Boundary:return Boundary(start=10,end=18,climax=14,payoff_end=16,reaction_end=18,complete=True,context_score=90,reason='Complete short joke'),'b'
   return Edit(caption_style='clean',reason='Clear captions'),'e'
  words=[{'start':i,'end':i+.9,'text':'speech'} for i in range(30)]
  with patch.object(directors,'ask',fake):result=directors.run(words,30,True,Quality(manual_review=False,grounded_review=False),{}, {'id':'short-auto','url':'local','scratch':self.tmp.name},0)
  self.assertEqual(len(result['moments']),1);self.assertFalse(result['moments'][0]['review'])
 def test_rejected_boundary_cannot_suppress_valid_overlapping_clip(self):
  def fake(role,model,payload):
   if model is Detection:return Detection(candidates=[Candidate(start=10,end=30,title='Invalid',evidence='speech',event_key='bad',supported=True,scores={'entertainment':99}),Candidate(start=12,end=32,title='Valid',evidence='speech',event_key='good',supported=True,scores={'entertainment':95})]),'d'
   if model is Boundary:
    bad=payload['candidate']['title']=='Invalid'
    return Boundary(start=10 if bad else 12,end=65 if bad else 32,climax=20,payoff_end=25,reaction_end=30,complete=True,context_score=99 if bad else 90,reason='Boundary check'),'b'
   return Edit(caption_style='clean',reason='Readable'),'e'
  with patch.object(directors,'ask',fake):result=directors.run([{'start':i,'end':i+.9,'text':'speech'} for i in range(60)],60,True,Quality(grounded_review=False),{}, {'id':'rejected-overlap','url':'local','scratch':self.tmp.name},0)
  self.assertEqual([m['title'] for m in result['moments']],['Valid'])
