import unittest,tempfile,os,json
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
from quality import Quality
import quality_store as store
import feedback as f
class FeedbackChecks(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,{'CLIPFORGE_DB':self.tmp.name+'/db'});self.env.start()
  self.asset=Path(self.tmp.name)/'source.mp4';self.asset.write_bytes(b'fixture')
  self.record={'session_id':'session','start':10,'end':80,'event_key':'event','available_start':0,'available_end':300,'source_origin':0,'transcript':[{'start':10,'end':11,'text':'hello'}],'features':{},'settings':Quality().model_dump(),'model':'test','pipeline_version':'2','prompt_version':'1','schema_version':1,'preset':'Balanced','gaps':[]}
  self.key=store.add_candidate(self.record,'ready for review',str(self.asset))
 def tearDown(self):self.env.stop();self.tmp.cleanup()
 def review(self,**kw):return f.Feedback(**(dict(status='approved',start=8,end=85,rating=4,training_authorized=True)|kw))
 def test_correction_preserves_original_and_revisions(self):
  f.save(self.key,self.review());f.save(self.key,self.review(start=5))
  self.assertEqual(store.candidates()[0]['original'],self.record);self.assertEqual(len(f.records()),2);self.assertEqual(f.latest_feedback(self.key)['start'],5)
  with self.assertRaises(Exception):
   with f.connect() as db:db.execute('DELETE FROM quality_feedback')
 def test_invalid_bounds_missing_media_and_rejection_reason(self):
  with self.assertRaises(HTTPException):f.save(self.key,self.review(end=301))
  with self.assertRaises(ValueError):self.review(status='rejected')
  self.asset.unlink()
  with self.assertRaises(HTTPException):f.save(self.key,self.review())
 def test_reproducible_export_and_session_split(self):
  f.save(self.key,self.review())
  second=store.add_candidate(self.record|{'start':100,'end':150,'event_key':'second'},'validated',str(self.asset));f.save(second,self.review(start=100,end=150))
  with patch.object(Path,'home',return_value=Path(self.tmp.name)):
   a=f.export_dataset();before={p.name:p.read_bytes() for p in Path(a['folder']).iterdir()};b=f.export_dataset();self.assertEqual(a,b);self.assertEqual(before,{p.name:p.read_bytes() for p in Path(b['folder']).iterdir()})
  rows,_=f.dataset_rows();self.assertEqual(len({r['split'] for r in rows}),1);self.assertEqual(len({r['session_group'] for r in rows}),1)
 def test_comparable_preferences_only(self):
  f.save(self.key,self.review());key=store.add_candidate(self.record|{'start':100,'end':140,'event_key':'bad'},'ready for review',str(self.asset));f.save(key,self.review(status='rejected',start=100,end=140,reasons=['Boring moment']))
  rows,_=f.dataset_rows();self.assertEqual(sum(r['task']=='preference' for r in rows),1)
  other=store.add_candidate(self.record|{'session_id':'other','event_key':'bad'},'ready for review',str(self.asset));f.save(other,self.review(status='rejected',reasons=['Boring moment']))
  self.assertEqual(sum(r['task']=='preference' for r in f.dataset_rows()[0]),1)
 def test_missing_highlight_and_low_quality_filter(self):
  new=f.missing(f.Missing(reference_id=self.key,start=100,end=160,note='Missed payoff'));self.assertTrue(next(r for r in store.candidates() if r['id']==new['id'])['original']['human_missing'])
  f.save(new['id'],self.review(start=100,end=160));f.save(self.key,self.review(rating=1));rows,skipped=f.dataset_rows();self.assertEqual(skipped['invalid_or_missing'],1);self.assertTrue(all(r['sample_id']!=self.key for r in rows))
 def test_no_gap_samples(self):
  key=store.add_candidate(self.record|{'event_key':'gap','gaps':[[20,30]]},'ready for review',str(self.asset))
  with self.assertRaises(HTTPException):f.save(key,self.review())
 def test_analytics_empty_is_unknown(self):self.assertIsNone(f.analytics()['approval_rate'])
 def test_duplicate_export_filter(self):
  f.save(self.key,self.review());key=store.add_candidate(self.record|{'event_key':'copy'},'ready for review',str(self.asset));f.save(key,self.review());self.assertEqual(f.dataset_rows()[1]['duplicate'],1)
