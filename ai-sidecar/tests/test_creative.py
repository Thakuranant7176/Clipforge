"""Local fixtures only. No external credentials or media."""
import time,os,unittest,tempfile,json
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fastapi.encoders import jsonable_encoder
import music_library as lib,music_api,creative,editing,music_match,music_mix,quality,scouting
from test_music import clicks

class Trends(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.enterContext(patch.dict(os.environ,CLIPFORGE_DB=str(self.root/'isolated.db')))
        self.app=FastAPI()
        self.app.include_router(creative.router)
        self.app.include_router(music_api.router)
        self.client=TestClient(self.app)
        self.record=dict(content_type='gaming',source_origin=0,start=1,end=6,title='Race outcome',director={'climax':3},settings=quality.Quality().model_dump(),transcript=[])
        self.row=creative.item('YouTube Shorts','https://www.youtube.com/shorts/abcdefghijk','Brazilian funk gaming edit',time.time())

    def cache(self):
        with lib.connect() as db:
            lib.write(db,'ideas:YouTube Shorts',dict(items=[self.row],updated=time.time()))
            lib.write(db,'creative',dict(apply=True))

    def test_source_parsers(self):
        now=datetime(2026,12,21,tzinfo=timezone.utc).timestamp()
        def parse(src,raw):
            return creative.parse(src,raw.encode(),now)
        feeds=list(creative.SOURCES)
        data='<feed><entry><title>gaming edit</title><link href="https://www.youtube.com/shorts/abcdefghijk"/><published>2026-12-19T11:00:00Z</published></entry></feed>'
        self.assertEqual(parse(feeds[0],data)[0]['style'],'Beat cut')
        self.assertFalse(parse(feeds[0],data.replace('www.youtube.com','www.youtube.com.invalid')))
        self.assertFalse(parse(feeds[0],data.replace('2026','2024')))
        self.assertRaises(ValueError,parse,feeds[0],'<!DOCTYPE foo>'+data)
        chart='2026-12-20 14:00 EST<tr><td>8</td><td><a href="/youtube/trending/video/abcdefghijk.html">unknown song</a>'
        self.assertEqual(parse(feeds[1],chart)[0]['rank'],8)
        self.assertIsNone(parse(feeds[1],chart)[0]['style'])
        reel='https://www.instagram.com/reel/ABCDEFGH122/'
        buf='<h2>Music on Instagram in December 2026</h2><h3>1. Title</h3>Then and now '+reel
        self.assertEqual(parse(feeds[2],buf)[0]['style'],'Warm story')
        later='<h3>Trend: Switch — December 15, 2026</h3>Reveal Audio: local test <iframe src="'+reel+'"></iframe>'
        self.assertEqual(parse(feeds[3],later)[0]['sound'],'local test')

    def test_mix_and_caption(self):
        path=self.root/'beat.wav'
        clicks(path)
        self.assertEqual(self.client.get('/music/listen/unknown').status_code,404)
        lib.register(lib.Import(path=str(path),rights='owned',confirmed=True,title='Test',genre='Brazilian Funk',mood='driving'))
        body=self.client.get('/music').json()
        key=body['library'][0]['id']
        self.assertEqual(self.client.get('/music/listen/'+key,headers={'Range':'bytes=0-3'}).content,b'RIFF')
        music_api.save(lib.Options(enabled=True))
        self.assertEqual(editing.default_edit(self.record).captions.style,'highlight')
        self.cache()
        edit=editing.default_edit(self.record)
        self.assertEqual(edit.captions.style,'bold')
        mix,opts=music_mix.plan(self.record,edit,[(1,6)],[])
        self.assertTrue(opts)
        self.assertEqual(mix['scene']['inspiration']['id'],self.row['id'])
        self.assertEqual(mix['scene']['progression'],'build')
        self.record['settings']['automatic_editing']=False
        self.assertNotIn('inspiration',music_match.recommend(self.record,edit,[(1,6)],[])['scene'])
        self.record['settings']['automatic_editing']=True
        self.record['output_mode']='highlights'
        self.assertNotIn('inspiration',music_match.recommend(self.record,edit,[(1,6)],[])['scene'])
        del self.record['output_mode']
        edit.music.mode='manual';edit.music.track=key
        self.assertNotIn('inspiration',music_match.recommend(self.record,edit,[(1,6)],[])['scene'])
        edit.music.mode='off'
        self.assertFalse(music_mix.plan(self.record,edit,[(1,6)],[])[1])
        self.record['settings']['caption_style']='boxed'
        self.assertEqual(editing.default_edit(self.record).captions.style,'boxed')
        self.record['settings']['caption_style']='highlight'
        self.record['features']={'panns':[{'time':2,'scores':{'music':.9}}]}
        self.assertEqual(editing.default_edit(self.record).captions.style,'highlight')
        self.assertFalse(music_mix.plan(self.record,editing.EditDecision(),[(1,6)],[])[1])

    def test_refresh_failure_expiry_and_settings(self):
        with patch.object(creative.research,'get',side_effect=OSError) as net:
            creative.update()
            net.assert_not_called()
            self.cache()
            creative.update(True)
            self.assertEqual(net.call_count,len(creative.SOURCES))
            data=self.client.get('/creative').json()
            self.assertEqual(data['items'],[self.row])
            self.assertTrue(data['feeds'][0]['error'])
            self.assertEqual(self.client.post('/creative/settings',json=dict(apply=True,pin=self.row['id'])).status_code,200)
            with lib.connect() as db:self.assertFalse(creative.cached(db,time.time()+3*creative.DAY)[0])
            self.assertEqual(self.client.post('/creative/settings',json=dict(pin='a'*16)).status_code,409)
            self.assertEqual(self.client.post('/creative/search',json={'query':'public edit'}).status_code,409)

    def test_catalog_import_skips_unknown(self):
        track=next(iter(lib.catalog().values()))
        path=self.root/(track['title']+'.wav')
        clicks(path)
        request={'files':[str(path),str(self.root/'unknown.wav')]}
        self.assertEqual(self.client.post('/music/catalog-files',json=request).status_code,422)
        result=self.client.post('/music/catalog-files',json=dict(request,confirmed=True)).json()
        self.assertEqual(result,dict(imported=1,skipped=['unknown.wav']))
        self.assertEqual(self.client.get('/music').json()['library'][0]['credit'],track['credit'])

    def test_youtube_request(self):
        response=[{'id':{'videoId':'12345678901'},'snippet':dict(title='Funk edit',publishedAt=datetime.now(timezone.utc).isoformat())}]
        with patch.object(scouting,'configured',return_value=True),patch.object(scouting.social_youtube,'vault',return_value='fixture'),patch.object(scouting,'api',return_value=response) as send:
            result=self.client.post('/creative/search',json={'query':'funk edits'}).json()
            self.assertEqual(send.call_args.kwargs['q'],'funk edits')
            self.assertEqual(result['items'][0]['style'],'Groove')
