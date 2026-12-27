import unittest,tempfile,os
from quality import *
import quality_store as store
from recovery import RetryPolicy

class QualityChecks(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=os.environ.get('CLIPFORGE_DB');os.environ['CLIPFORGE_DB']=self.tmp.name+'/db.sqlite'
 def tearDown(self):
  if self.old:os.environ['CLIPFORGE_DB']=self.old
  else:os.environ.pop('CLIPFORGE_DB',None)
  self.tmp.cleanup()
 def boundary(self,**kw):return Boundary(**(dict(start=10,end=80,climax=40,payoff_end=50,reaction_end=70,complete=True,context_score=90,reason='Evidence')|kw))
 def test_inside_window(self):self.assertEqual(validate_boundary(self.boundary(),300,Quality())[0],'validated')
 def test_cross_window_absolute_gap(self):self.assertEqual(validate_boundary(self.boundary(),300,Quality(),[(350,355)],300)[0],'rejected')
 def test_climax_after_cut(self):self.assertEqual(validate_boundary(self.boundary(end=35),300,Quality())[0],'rejected')
 def test_delayed_reaction(self):self.assertEqual(validate_boundary(self.boundary(end=60),300,Quality())[0],'rejected')
 def test_incomplete(self):self.assertEqual(validate_boundary(self.boundary(complete=False),300,Quality(reject_incomplete=False))[0],'awaiting additional context')
 def test_hallucinated_timestamps(self):self.assertEqual(validate_boundary(self.boundary(end=400),300,Quality())[0],'rejected')
 def test_not_truncated(self):self.assertEqual(validate_boundary(self.boundary(end=200),300,Quality(auto_extend=False))[0],'ready for review')
 def test_duplicate_overlap(self):
  a=dict(session_id='s',start=0,end=30,text='same',event_key='event');self.assertTrue(duplicate(a,a|{'start':2},.75));self.assertFalse(duplicate(a,a|{'session_id':'other'},.75))
 def test_config_validation(self):
  for v in ({'overlap':180,'window':120},{'minimum_duration':100,'maximum_duration':20},{'concurrent_jobs':3},{'minimum_score':float('nan')}):
   with self.assertRaises(ValueError):Quality(**v)
 def test_weights_unavailable(self):
  c=Candidate(start=0,end=10,title='t',event_key='e',evidence='e',supported=True,scores={'entertainment':80,'chat':100});self.assertEqual(score(c,Quality(),{'entertainment'}),80)
 def test_presets_and_persistence(self):
  for name in ('Maximum Quality','Balanced','High Volume','Custom'):
   q=preset(name);store.save_settings('global',q.model_dump());self.assertEqual(store.settings().model_dump(),q.model_dump())
  store.save_settings('creator',Quality(minimum_score=90).model_dump());self.assertEqual(store.settings('creator').minimum_score,90)
 def test_original_immutable(self):
  key=store.add_candidate({'session_id':'s','start':0,'event_key':'x'},'detected')
  with self.assertRaises(Exception):
   with store.connect() as db:db.execute('UPDATE quality_candidates SET original=? WHERE id=?',('{}',key))

class RecoveryChecks(unittest.TestCase):
 def test_first_retry_waits_30(self):
  p=RetryPolicy(RecoverySettings(),100);self.assertFalse(p.begin(129.9));self.assertTrue(p.begin(130))
 def test_subsequent_wait(self):
  p=RetryPolicy(RecoverySettings(),0);p.begin(30);self.assertFalse(p.begin(59));self.assertTrue(p.begin(60))
 def test_five_attempts(self):
  p=RetryPolicy(RecoverySettings(),0)
  for t in (30,60,90,120,150):self.assertTrue(p.begin(t))
  self.assertFalse(p.begin(180))
 def test_deadline(self):
  p=RetryPolicy(RecoverySettings(),0);self.assertFalse(p.begin(300));self.assertEqual(p.remaining(400),0)
 def test_independent_streams(self):
  a=RetryPolicy(RecoverySettings(),0);b=RetryPolicy(RecoverySettings(),100);a.begin(30);self.assertEqual(b.attempts,0)
 def test_disabled(self):self.assertFalse(RetryPolicy(RecoverySettings(enabled=False),0).begin(30))
 def test_bounded_attempt_budget(self):self.assertEqual(RetryPolicy(RecoverySettings(),0).remaining(295),5)

if __name__=='__main__':unittest.main()
