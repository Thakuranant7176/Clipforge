"""Panel and regeneration regression checks. No real library or social activity."""
from pathlib import Path
from unittest.mock import patch
import tempfile,threading,subprocess,os,unittest
import numpy as np
import cv2
from fastapi import FastAPI
from fastapi.testclient import TestClient
import auto_framing,editing,editor_api,job_queue,quality_store,render_engine
import context_ai
from panel_geometry import split_panels,frame_geometry
from quality import Quality
from live_capture import FFMPEG


class Panels(unittest.TestCase):
    def setUp(self):
        # 1:2 scale model of the reported upper-left inset on a 1080p source.
        self.image=np.zeros((540,960,3),np.uint8)
        self.image[:]=[10,50,20]
        self.image[:173,:220]=[210,210,210]
        self.face=(.12,.09,.052,.12)
        self.box=auto_framing.corner_bounds(self.image,self.face)
        self.regions={'facecam':self.box,'gameplay':auto_framing.gameplay_without(self.box)}
        self.record=dict(start=0,end=3,available_start=0,available_end=3,source_origin=0,
                         source_raw=True,content_type='gaming',session_id='fixture',
                         settings=Quality().model_dump(),source_regions=self.regions,
                         transcript=[],nonverbal=True,silent_source=True,no_audio=True)
        self.edit=editing.default_edit(self.record)

    def test_edges_and_grid_fill(self):
        self.assertAlmostEqual(self.box['height'],173/540)
        self.assertAlmostEqual(self.box['width'],220/960)
        e=self.edit
        camera,gameplay=split_panels(e,e.facecam,e.gameplay,(1920,1080),1080,1920)
        self.assertEqual(camera['source'],[0,0,440,346])
        self.assertGreaterEqual(gameplay['source'][0],440)
        self.assertEqual(camera['target'][3],gameplay['target'][1])
        self.assertEqual(camera['target'][3]+gameplay['target'][3],1920)
        for panel in (camera,gameplay):
            tw,th=panel['target'][2:]
            sw,sh=panel['source'][2:]
            self.assertEqual(tw,1080)
            self.assertAlmostEqual(sw/sh,tw/th,delta=.005)

    def test_camera_changes_zoom_and_absence(self):
        faces=[[self.face]]*6+[[]]*6
        plan=auto_framing.track(faces,12,36,16/9,{'type':'gaming'},[self.box]*6+[None]*6)
        self.assertEqual(plan['mode'],'dynamic')
        self.assertEqual(plan['timeline'][0]['regions'],self.regions)
        self.assertIsNone(plan['timeline'][1]['regions'])
        p=dict(self.record,auto_framing=plan)
        e=editing.default_edit(p)
        e.camera=editing.CameraView(zoom=1.3,x=.9,y=.7)
        panels=frame_geometry(e,p,3,(960,540))['panels']
        self.assertGreater(panels[0]['source'][0],0)
        self.assertGreater(panels[0]['source'][1],0)
        self.assertEqual(panels[1]['source'][0],220)
        wide=frame_geometry(e,p,16,(960,540))['panels']
        self.assertEqual(len(wide),1)
        self.assertEqual(wide[0]['source'],(0,0,960,540))
        for observations in ([[]]*8,[[self.face,(.75,.25,.055,.12)]]*8):
            self.assertIsNone(auto_framing.track(observations,0,8,16/9,{'type':'gaming'})['regions'])

    def test_real_filter_no_blur_or_camera_copy(self):
        e=self.edit
        e.resolution='720x1280';e.fps=10
        graph=render_engine.filter_graph(e,[(0,.3)],0,720,1280,False,[],source_size=(960,540))
        self.assertNotIn('boxblur',graph)
        cv2.circle(self.image,(110,86),34,(255,0,0),-1)
        result=subprocess.run([FFMPEG,'-loglevel','error','-f','rawvideo','-video_size','960x540','-pix_fmt','bgr24',
            '-framerate','10','-i','pipe:0','-filter_complex',graph,'-map','[video]','-frames:v','1',
            '-pix_fmt','bgr24','-f','rawvideo','pipe:1'],input=self.image.tobytes()*3,capture_output=True,check=True)
        frame=np.frombuffer(result.stdout,dtype=np.uint8).reshape((1280,720,3))
        boundary=round(1280*e.split_ratio/2)*2
        self.assertGreater(frame[0:boundary-2,[1,-2]].mean(),195)
        self.assertLess(frame[boundary+2:,:,0].max(),30)
        y,x=np.where(frame[:boundary,:,1]<45)
        self.assertLess(abs(np.ptp(x)-np.ptp(y)),6)

    def test_camera_survives_faces_in_game_and_looking_away(self):
        # Lower-left inset with additional faces in the game, then an occlusion.
        box=dict(self.box,y=1-self.box['height'])
        face=(.12,.76,.052,.12)
        other=(.78,.20,.038,.09)
        detections=[[face]]*3+[[other,face]]*8+[[]]*3+[[face]]*10
        scene=dict(type='gaming',boxes=dict(facecam=box))
        plan=auto_framing.track(detections,0,158,16/9,scene,[box]*24)
        self.assertEqual(plan['mode'],'split')
        self.assertEqual(plan['measured_edges'],24)
        self.assertEqual(plan['regions']['facecam'],box)
        self.assertEqual(plan['regions']['gameplay']['x'],box['width'])
        self.assertIsNone(auto_framing.inset_track(box,detections,[box]*11+[None]*2+[box]*11))
        self.assertIsNone(auto_framing.inset_track(box,[[other]]*24,[box]*24))
        self.assertIsNone(auto_framing.inset_track(box,detections,[self.box]*24))

    def test_game_explanation_needs_corroboration_and_respects_manual_settings(self):
        boxes=dict(facecam=self.box,gameplay=self.regions['gameplay'])
        scene=dict(type='education',method='Qwen vision',boxes=boxes)
        corrected=context_ai.reconcile_scene(scene,'gaming','auto')
        self.assertEqual((corrected['type'],corrected['raw_type']),('gaming','education'))
        for prior,choice in [('education','auto'),('gaming','education'),(None,'auto')]:
            self.assertEqual(context_ai.reconcile_scene(scene,prior,choice)['type'],'education')
        for role in ('speaker','shared_screen'):
            slides=dict(scene,boxes=dict(boxes,**{role:self.box}))
            self.assertEqual(context_ai.reconcile_scene(slides,'gaming','auto'),slides)
        record=dict(self.record,scene=scene,content_type='education',source_regions=None,auto_framing=dict(mode='fit'))
        row=dict(original=record,source_exists=True,asset='fixture')
        with patch.object(auto_framing,'video_regions',return_value=dict(mode='split',regions=self.regions)) as check:
            self.assertIs(editor_api.updated_camera(row),record)
            check.return_value['measured_edges']=18
            update=editor_api.updated_camera(row)
            self.assertEqual(editing.default_edit(update).layout,'split')
            self.assertEqual(record['content_type'],'education')
            for override in [dict(output_mode='highlights'),dict(settings=dict(record['settings'],content_type='education'))]:
                self.assertEqual(editor_api.updated_camera(dict(row,original=dict(record,**override)))['auto_framing']['mode'],'fit')
            self.assertEqual(check.call_count,2)

    def test_continuous_landscape(self):
        p=dict(self.record,end=720,available_end=720,output_mode='highlights')
        e=editing.default_edit(p)
        self.assertEqual((e.layout,e.fps,e.resolution),('fit','source','1920x1080'))
        self.assertEqual(render_engine.output_dimensions(e,p,dict(width=960,height=540)),(960,540))
        self.assertEqual(editing.validate_plan(e,0,720,p),[(0,720)])
        e.cuts=[editing.Span(start=5,end=9)]
        with self.assertRaisesRegex(ValueError,'continuous'):
            editing.validate_plan(e,0,720,p)

    def test_camera_roundtrip_and_regeneration_failure(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'CLIPFORGE_DB':tmp+'/fixture.db'}),patch.dict(job_queue.handlers,{'render':render_engine.render}):
            path=Path(tmp)/'Clips/.review/abc/fixture.mp4'
            path.parent.mkdir(parents=True)
            subprocess.run([FFMPEG,'-loglevel','error','-f','lavfi','-i','testsrc2=size=960x540:duration=3:rate=24',
                '-c:v','libx264','-threads','2',str(path)],check=True)
            key=quality_store.add_candidate(self.record,'exported',str(path))
            old=path.parents[2]/'only.mp4'
            old.write_bytes(b'previous version')
            quality_store.update_candidate(key,'exported',output=str(old))
            app=FastAPI()
            app.include_router(editor_api.router)
            client=TestClient(app)
            url='/editor/'+key
            data=client.get(url).json()['draft']
            data['edit']['camera']=dict(zoom=1.35,x=.2,y=.6)
            self.assertEqual(client.post(url+'/finalize',json=data).status_code,200)
            saved=client.get(url).json()['draft']
            self.assertEqual(saved['edit']['camera'],data['edit']['camera'])
            response=client.post(url+'/framing',json=dict(edit=data['edit'],position=1,width=960,height=540))
            self.assertEqual(response.status_code,200)
            self.assertEqual(len(response.json()['panels']),2)
            payload=dict(data,record=self.record,candidate_id=key,asset=str(path))
            with patch('render_engine.inspect',side_effect=ValueError('Quality check failed')):
                with self.assertRaisesRegex(ValueError,'Quality check failed'):
                    render_engine._render(payload,threading.Event(),lambda _:None,software=True)
            self.assertEqual(old.read_bytes(),b'previous version')
            self.assertEqual(quality_store.candidate(key)['output'],str(old))
            self.assertTrue(path.is_file())
