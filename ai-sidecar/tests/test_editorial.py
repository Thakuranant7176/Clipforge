import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from editing import PostingDraft
import editorial
import research
import social
import quality_store as store


class Copy(unittest.TestCase):
    def setUp(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ,CLIPFORGE_DB=str(root/'db')))
        self.root=root
        self.record=dict(title='A crazy moment',content_type='gaming',session_id='s',
            edit=dict(post_titles=['Why did the GTA 6 getaway car disappear?', 'The GTA 6 getaway that lasted 999 hours',
                'How did the getaway turn into a foot race?', 'Who left the getaway car at the bank?'],
                      post_description='The getaway driver escapes on foot.',post_hashtags='#GTA6 #Getaway'))
        self.inputs=dict(spoken='The GTA 6 getaway car disappeared at the bank. It was a foot race.',overrides={})
        with research.connect() as db:
            db.execute('insert into trend_feeds values(?,?,?,?,?,?)',('IN','Google Trends',time.time(),time.time(),
                json.dumps(['GTA 6','Taylor Swift','NFL']),''))

    def test_hooks_and_trends(self):
        base,posts,audit=editorial.compose(self.record,self.inputs)
        self.assertIn('GTA 6',base.title)
        self.assertEqual(len(audit['choices']),3)
        self.assertNotIn('999',str(audit))
        self.assertEqual([r['tag'] for r in audit['signals']],['#GTA6'])
        self.assertNotIn('Taylor',str(posts))
        self.assertIn('#GTA6',posts['youtube']['title'])
        self.assertIn('driver',posts['instagram']['caption'])
        self.assertEqual(editorial.brief(dict(self.record,brand={'voice':'podcast'}))['instruction'].count('Calm'),1)

    def test_offline_stale_and_manual(self):
        with research.connect() as db:db.execute('UPDATE trend_feeds SET refreshed=1')
        self.assertEqual(editorial.matches(self.record,self.inputs['spoken']),[])
        manual=PostingDraft(title='Custom copy',description='Keep this sentence.',hashtags='#Custom')
        inputs=editorial.seed(self.record,manual,[dict(text='GTA 6')])
        base,posts,audit=editorial.compose(self.record,inputs)
        self.assertEqual(base,manual)
        self.assertEqual(editorial.compose(self.record,audit)[0],manual)
        self.assertEqual(posts['youtube']['title'],'Custom copy')

    def test_disabled_never_fetches(self):
        research.configure(research.Settings(region=''))
        with patch.object(research,'get') as get:
            research.refresh()
            get.assert_not_called()
        self.assertFalse(research.status()['feeds'])

    def test_group_preview_and_refresh(self):
        gid=social.groups.create(social.groups.Group(name='Studio',voice='podcast'))['id']
        other=social.groups.create(social.groups.Group(name='Other'))['id']
        self.record['group_id']=gid
        out=self.root/'sample.mp4'
        out.write_bytes(b'fixture')
        key=store.add_candidate(self.record,'validated')
        _,_,audit=editorial.compose(self.record,self.inputs)
        audit['updated']=1
        store.stage_export(key,out,dict(group_id=gid,editorial=audit))
        store.commit_export(key,out)
        preview=social.preview_group(social.GroupPreparation(group=gid,clips=[key]))[0]
        self.assertIn('#GTA6',preview['hashtags'])
        with self.assertRaises(social.HTTPException):
            social.preview_group(social.GroupPreparation(group=other,clips=[key]))
        with social.connect() as db:
            db.execute("""INSERT INTO social_exports(id,path,files,posts,cleanup,state,created,group_id)
                VALUES(?,?,?,?,0,'ready',0,?)""",(key,str(out),'{}','{}',gid))
        with social.connect() as db:
            editorial.refresh_delivery(db,key,str(out),gid)
            body=json.loads(db.execute('select posts from social_exports').fetchone()[0])
            self.assertIn('#GTA6',body['youtube']['title'])

    def test_refresh_legacy_is_explicit_and_reversible(self):
        gid=social.groups.create(social.groups.Group(name='Team'))['id']
        self.record.update(group_id=gid,text=self.inputs['spoken'])
        out=self.root/'old.mp4'
        out.write_bytes(b'fixture')
        key=store.add_candidate(self.record,'validated')
        store.stage_export(key,out,dict(group_id=gid))
        store.commit_export(key,out)
        original=json.dumps(dict(group_id=gid,clip_id=key,title='My original',description='Kept.',
                                 hashtags='#Old'))
        sidecar=out.with_suffix('.posting.json')
        sidecar.write_text(original)
        request=social.GroupPreparation(group=gid,clips=[key])
        old=social.preview_group(request)[0]
        self.assertEqual(old['title'],'My original')
        self.assertEqual(old['hashtags'],'#Old')
        fresh=social.preview_group(request.model_copy(update={'refresh':[key]}))[0]
        self.assertIn('#GTA6',fresh['hashtags'])
        self.assertNotEqual(fresh['title'],old['title'])
        self.assertEqual(social.preview_group(request)[0],old)
        self.assertEqual(sidecar.read_text(),original)
        with social.connect() as db:
            row=db.execute('SELECT * FROM quality_candidates WHERE id=?',(key,)).fetchone()
            brand=social.groups.snapshot(social.groups.require(db,gid))
            posts,preview=social.group_copy(db,row,brand,'New title',True)
            self.assertEqual(posts['youtube']['title'],'New title')
            self.assertIn('#GTA6',posts['instagram']['caption'])
            self.assertEqual(preview['hashtags'],fresh['hashtags'])

    def test_opening(self):
        words=[dict(text='Um',start=0,end=.45),dict(text='Why',start=1.3,end=1.5)]
        self.assertAlmostEqual(editorial.opening(words,{},0,4,25,10),1.2)
        for cues,core,end in (({'events':[dict(time=.1)]},4,25),({},4,11),({},1,25)):
            self.assertEqual(editorial.opening(words,cues,0,core,end,10),0)
        words[0]['text']='Wait'
        self.assertEqual(editorial.opening(words,{},0,4,25,10),0)

    def test_duplicates_are_group_scoped(self):
        phrase='The first time that I saw this thing happen there was a very particular problem with the engine in our car.'
        record=dict(session_id='past',group_id='a',text=phrase)
        key=store.add_candidate(record,'uploaded')
        self.assertEqual(editorial.prior_match(dict(id='new',group_id='a'),phrase.lower(),.75),key)
        self.assertIsNone(editorial.prior_match(dict(id='new',group_id='b'),phrase,.75))
        self.assertIsNone(editorial.prior_match(dict(id='new',group_id='a'),phrase[:22],.75))
        self.assertIsNone(editorial.prior_match(dict(id='new',group_id='a',output_mode='highlights'),phrase,.75))
