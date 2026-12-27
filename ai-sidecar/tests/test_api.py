import unittest,tempfile,os,subprocess,json,sys
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from quality_api import router
from quality import Quality
class SettingsAPI(unittest.TestCase):
 def test_save_restart_restore_and_invalid_rejection(self):
  with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'CLIPFORGE_DB':tmp+'/db'}):
   app=FastAPI();app.include_router(router);client=TestClient(app)
   initial=client.get('/quality/settings').json();self.assertEqual(initial['config']['preset'],'Balanced')
   maximum=initial['presets']['Maximum Quality'];self.assertEqual(client.post('/quality/settings',json={'scope':'global','config':maximum}).status_code,200)
   restored=subprocess.check_output([sys.executable,'-c','import quality_store,json; print(quality_store.settings().model_dump_json())'],text=True)
   self.assertEqual(json.loads(restored),maximum)
   bad=maximum|{'overlap':maximum['window']};self.assertEqual(client.post('/quality/settings',json={'scope':'global','config':bad}).status_code,422)
   self.assertEqual(client.get('/quality/settings').json()['config'],maximum)
 def test_missing_outputs_are_not_reported_as_playable(self):
  from pathlib import Path
  import quality_store as store
  with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'CLIPFORGE_DB':tmp+'/db'}):
   app=FastAPI();app.include_router(router);client=TestClient(app)
   source=Path(tmp)/'source.mp4';output=Path(tmp)/'final.mp4';source.write_bytes(b'source');output.write_bytes(b'final')
   key=store.add_candidate({'session_id':'s','start':0,'end':10},'exported',str(source));store.update_candidate(key,'exported',output=str(output))
   self.assertTrue(client.get('/quality/candidates').json()[0]['output_exists'])
   output.unlink();source.unlink();row=client.get('/quality/candidates').json()[0]
   self.assertFalse(row['output_exists']);self.assertFalse(row['source_exists']);self.assertEqual(row['state'],'exported')
 def test_strict_veto_is_opt_in(self):
  from quality import preset
  self.assertFalse(Quality().grounded_review)
  for name in ['Balanced','Maximum Quality','High Volume']:self.assertFalse(preset(name).grounded_review)
 def test_recorded_range_rejects_invalid_or_live_range(self):
  from smart_capture import Request
  good={'url':'https://www.youtube.com/watch?v=test','storage_root':'/tmp/clips','source_kind':'video','start_seconds':600,'end_seconds':720}
  self.assertEqual(Request(**good).start_seconds,600)
  for bad in [{'end_seconds':500},{'source_kind':'live'},{'start_seconds':float('nan')}]:
   with self.assertRaises(ValueError):Request(**(good|bad))
