import unittest
from auto_framing import choose,gameplay_without,crop_for_face,FULL
from editing import default_edit
from quality import Quality
class AutoFraming(unittest.TestCase):
 def test_no_face_preserves_whole_source(self):
  self.assertIsNone(choose([[]]*5)['regions'])
 def test_stable_face_selects_split(self):
  r=choose([[(.02,.3,.08,.15)]]*5);self.assertEqual(r['mode'],'split')
  for box in r['regions'].values():
   self.assertGreater(box['width'],0);self.assertLessEqual(box['x']+box['width'],1);self.assertLessEqual(box['y']+box['height'],1)
 def test_transient_face_and_multiple_faces_are_not_camera(self):
  self.assertIsNone(choose([[ (.02,.3,.08,.15)],[],[],[],[]])['regions'])
  self.assertIsNone(choose([[(.02,.3,.08,.15),(.8,.3,.08,.15)]]*5)['regions'])
 def test_layout_follows_detection(self):
  record={'settings':Quality().model_dump(),'source_raw':True,'source_regions':None}
  self.assertEqual(default_edit(record).layout,'fit')
  record['source_regions']=choose([[(.02,.3,.08,.15)]]*5)['regions'];self.assertEqual(default_edit(record).layout,'split')
 def test_camera_covering_center_does_not_discard_most_gameplay(self):
  self.assertEqual(gameplay_without({'x':.2,'y':.2,'width':.6,'height':.6}),FULL)
 def test_small_face_keeps_context_instead_of_tight_enlargement(self):
  face=(.09,.42,.027,.064);box=crop_for_face(face)
  self.assertGreaterEqual(box['width'],.22-1e-9);self.assertGreaterEqual(box['height'],.22-1e-9)
  self.assertLessEqual(box['x'],face[0]);self.assertGreaterEqual(box['x']+box['width'],face[0]+face[2])
  self.assertAlmostEqual(box['width']*1920/(box['height']*1080),16/9)
 def test_context_crop_inside_portrait_and_wide_sources(self):
  for aspect in (9/16,16/9,32/9):
   for face in ((.01,.01,.04,.05),(.93,.9,.04,.05)):
    box=crop_for_face(face,aspect)
    self.assertGreaterEqual(box['x'],0);self.assertGreaterEqual(box['y'],0)
    self.assertLessEqual(box['x']+box['width'],1);self.assertLessEqual(box['y']+box['height'],1)
