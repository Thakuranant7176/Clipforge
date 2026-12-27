import unittest,tempfile,os
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import editor_api as editor,feedback,quality_store as store,job_queue
from quality import Quality
class EditorAPI(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,{'CLIPFORGE_DB':self.tmp.name+'/db'});self.env.start()
  self.asset=Path(self.tmp.name)/'source.mp4';self.asset.write_bytes(b'fixture')
  self.original={'session_id':'s','start':10,'end':80,'event_key':'e','source_origin':0,'available_start':0,'available_end':100,'transcript':[{'start':20,'end':21,'text':'word','confidence':.9}],'settings':Quality().model_dump(),'gaps':[],'features':{},'model':'fixture','prompt_version':'test','pipeline_version':'test','schema_version':1}
  self.key=store.add_candidate(self.original,'ready for review',str(self.asset));app=FastAPI();app.include_router(editor.router);app.include_router(feedback.router);self.client=TestClient(app);job_queue.handlers['render']=lambda *a:None
 def tearDown(self):self.env.stop();self.tmp.cleanup()
 def test_drafts_approval_snapshot_and_queue(self):
  draft=self.client.get('/editor/'+self.key).json()['draft'];draft['words'][0]['text']='corrected'
  self.assertEqual(self.client.post(f'/editor/{self.key}/draft',json=draft).status_code,200)
  self.assertEqual(self.client.post(f'/editor/{self.key}/render',json=draft).status_code,409)
  approval={'status':'approved','start':draft['start'],'end':draft['end'],'edit_decision':draft['edit'],'captions':draft['words'],'training_authorized':True}
  self.assertEqual(self.client.post('/feedback/'+self.key,json=approval).status_code,200)
  self.assertEqual(self.client.post(f'/editor/{self.key}/render',json=draft).status_code,200)
  draft['end']=82
  self.assertEqual(self.client.post(f'/editor/{self.key}/render',json=draft).status_code,409)
  self.assertEqual(store.candidates()[0]['original'],self.original)
 def test_per_shot_approval_survives_json_roundtrip(self):
  self.original.update(source_raw=True,content_type='podcast',event_key='shot',
                       auto_framing=dict(mode='follow',timeline=[dict(start=0,end=70,crop=dict(x=.2,y=0,width=.3,height=1))]))
  key=store.add_candidate(self.original,'ready for review',str(self.asset))
  draft=self.client.get('/editor/'+key).json()['draft']
  self.assertEqual(draft['edit']['layout'],'follow')
  draft['edit']['focus_overrides']={'0':None}
  approval={'status':'approved','start':10,'end':80,'edit_decision':draft['edit'],'captions':draft['words']}
  self.assertEqual(self.client.post('/feedback/'+key,json=approval).status_code,200)
  self.assertEqual(self.client.post(f'/editor/{key}/render',json=draft).status_code,200)
  draft['edit']['focus_overrides']={}
  self.assertEqual(self.client.post(f'/editor/{key}/render',json=draft).status_code,409)

 def test_training_permission_required_but_not_clipping(self):
  feedback.save(self.key,feedback.Feedback(status='approved',start=10,end=80))
  self.assertEqual(feedback.dataset_rows()[0],[])
  feedback.save(self.key,feedback.Feedback(status='approved',start=10,end=80,training_authorized=True))
  self.assertGreater(len(feedback.dataset_rows()[0]),0)
 def test_explicit_final_export_without_fabricating_feedback(self):
  draft=self.client.get('/editor/'+self.key).json()['draft']
  a=self.client.post(f'/editor/{self.key}/finalize',json=draft)
  b=self.client.post(f'/editor/{self.key}/finalize',json=draft)
  self.assertEqual(a.status_code,200);self.assertEqual(a.json()['id'],b.json()['id'])
  self.assertIsNone(feedback.latest_feedback(self.key));self.assertEqual(feedback.dataset_rows()[0],[])
  job=job_queue.jobs()[0];self.assertEqual(job['candidate_id'],self.key);self.assertFalse(job['preview'])
  self.assertEqual(store.candidate(self.key)['original'],self.original)
 def test_final_export_rejects_invalid_or_rejected_candidate(self):
  draft=self.client.get('/editor/'+self.key).json()['draft']
  draft['end']=101
  self.assertEqual(self.client.post(f'/editor/{self.key}/finalize',json=draft).status_code,422)
  draft['end']=80;store.update_candidate(self.key,'rejected')
  self.assertEqual(self.client.post(f'/editor/{self.key}/finalize',json=draft).status_code,409)
 def test_final_media_does_not_fall_back_to_original_source(self):
  self.assertEqual(self.client.get(f'/editor/{self.key}/final').status_code,404)
  final=Path(self.tmp.name)/'final.mp4';final.write_bytes(b'final video')
  store.update_candidate(self.key,'exported',output=str(final))
  response=self.client.get(f'/editor/{self.key}/final')
  self.assertEqual(response.content,b'final video')
  final.unlink();self.assertEqual(self.client.get(f'/editor/{self.key}/final').status_code,404)
 def test_session_counts_finished_exports_separately_from_review(self):
  from smart_capture import view
  job={'id':'s','state':'complete','storage_root':self.tmp.name,'scratch':self.tmp.name,'ready_files':[],'analyzed_seconds':100,'reclaimed_bytes':0}
  self.assertEqual(view(job)['review_pending'],1);self.assertEqual(view(job)['captioned'],0)
  store.update_candidate(self.key,'exported',output=str(self.asset))
  result=view(job);self.assertEqual(result['review_pending'],0);self.assertEqual(result['captioned'],1)
  self.assertEqual(result['ready_files'][0]['path'],str(self.asset))
