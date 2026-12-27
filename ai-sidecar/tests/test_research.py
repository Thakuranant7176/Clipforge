import json
from datetime import datetime,timezone
from pathlib import Path
import os
import tempfile
import time
import unittest
from unittest.mock import patch
from fastapi import HTTPException
import overnight
import preferences
import research
import report
import scouting
import social

class Watch(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ,CLIPFORGE_DB=str(self.root/'db')))
        self.enterContext(patch.object(scouting.social_youtube,'vault',return_value='example'))
        self.enterContext(patch.object(research.stop,'is_set',return_value=False))
        self.api=self.enterContext(patch.object(scouting,'api',side_effect=self.data))
        with scouting.connect() as db:db.execute('INSERT INTO watch_settings VALUES (1,1)')
        self.group=social.groups.create(social.groups.Group(name='Test',voice='standup'))['id']
        self.channel='UC'+'x'*22
        self.item=scouting.Follow(channel='@example',monitor=True,root=str(self.root),permitted=True)
        self.ids=['abcdefghijk','laststream1','upcoming123','privatestub','wronggroup1','fromthepast','endedstream']
    def data(self,key,resource,**kwargs):
        if resource=='channels':
            return [dict(id=self.channel,snippet=dict(title='Research'),contentDetails=dict(relatedPlaylists=dict(uploads='playlist')))]
        if resource=='playlistItems':
            return [dict(contentDetails=dict(videoId=v)) for v in self.ids]
        if resource=='search':return [dict(id=dict(videoId='laststream1'))]
        if resource=='videos':
            now=datetime.now(timezone.utc).isoformat()
            rows=[]
            for i,v in enumerate(self.ids):
                rows.append(dict(id=v,snippet=dict(channelId='other' if i==4 else self.channel,
                    publishedAt='2020-10-12T00:00:00Z' if i>=5 else now,title=v,
                    liveBroadcastContent={1:'live',2:'upcoming'}.get(i,'none')),
                    liveStreamingDetails={'actualEndTime':now} if i==6 else {},
                    status=dict(privacyStatus='private' if i==3 else 'public',uploadStatus='processed'),
                    contentDetails=dict(duration='PT10M')))
            return rows
        raise AssertionError(resource)
    def jobs(self):
        with overnight.connect() as db:return [json.loads(r['request']) for r in db.execute('SELECT * FROM night_sources')]
    def test_monitor_and_recovery(self):
        with self.assertRaises(ValueError):scouting.Follow(channel='@example',monitor=True,root=str(self.root))
        scouting.follow(self.group,self.item)
        scouting.poll()
        status=scouting.channels(self.group)['channels'][0]
        self.assertEqual(status['problem'],'')
        self.assertEqual({r['url'].split('=')[-1] for r in self.jobs()},set(self.ids[:2]+[self.ids[-1]]))
        for job in self.jobs():
            self.assertEqual(job['group_id'],self.group)
            self.assertFalse(job['social_accounts'])
            self.assertFalse(job['cleanup_uploaded'])
        with scouting.connect() as db:db.execute('UPDATE watch_channels SET next_check=0')
        scouting.poll()
        self.assertEqual(len(self.jobs()),3)
        with self.assertRaises(HTTPException):scouting.follow(self.group,self.item)
        scouting.remove(self.group,status['id'])
        self.assertEqual(scouting.channels(self.group)['channels'],[])
    def test_reference_only_and_group_isolation(self):
        scouting.follow(self.group,scouting.Follow(channel='@example'))
        scouting.poll()
        self.assertFalse(self.jobs())
        first=scouting.channels(self.group)['channels'][0]
        self.assertEqual(len(first['items']),4)
        other=social.groups.create(social.groups.Group(name='other'))['id']
        self.assertFalse(scouting.channels(other)['channels'])
        scouting.remove(other,first['id'])
        self.assertEqual(scouting.channels(self.group)['channels'],[first])
        social.groups.archive(self.group)
        self.api.reset_mock()
        with scouting.connect() as db:db.execute('UPDATE watch_channels SET next_check=0')
        scouting.poll()
        self.api.assert_not_called()
    def test_search_quota_does_not_block_recorded_uploads(self):
        scouting.follow(self.group,self.item)
        def quota(key,resource,**params):
            if resource=='search':raise HTTPException(409,'quota')
            return self.data(key,resource,**params)
        self.api.side_effect=quota
        scouting.poll()
        self.assertTrue(self.jobs())
        self.assertIn('Live search unavailable',scouting.channels(self.group)['channels'][0]['problem'])

    def test_key_removal_and_errors(self):
        scouting.follow(self.group,self.item)
        self.api.side_effect=OSError('secret')
        scouting.poll()
        result=scouting.channels(self.group)['channels'][0]
        self.assertIn('Retrying',result['problem'])
        self.assertNotIn('secret',str(result))
        scouting.key_setup(remove=True)
        result=scouting.channels(self.group)
        self.assertFalse(result['configured'])
        self.assertFalse(result['channels'][0]['monitor'])
        self.assertFalse(self.jobs())
    def test_activity_totals_and_expiry(self):
        for _ in range(2):
            report.finished(dict(id='example',analyzed_seconds=87),'completed')
            report.reclaimed('example',123)
        status=report.overnight_report()
        self.assertEqual([status[k] for k in ('completed','seconds','reclaimed')],[1,87,123])
        with patch.object(report.time,'time',return_value=time.time()+86401):
            self.assertEqual(report.overnight_report()['completed'],0)
    def test_feeds_expire_and_disable(self):
        with patch.object(research,'fetch',side_effect=[['Chess'],OSError()]) as read:
            research.refresh()
            research.refresh()
            self.assertEqual(read.call_count,2)
            feeds=research.status()['feeds']
            self.assertTrue(any(f['error'] for f in feeds))
            self.assertTrue(any(f['terms']==['Chess'] for f in feeds))
            research.configure(research.Settings(region=''))
            research.refresh()
            self.assertEqual(read.call_count,2)
            self.assertEqual(research.status()['feeds'],[])
    def test_performance_holdout(self):
        examples=[]
        for i in range(80):
            rating=i%10+1
            detector=dict(scores={preferences.DIMENSIONS[0]:rating*10})
            examples.append(dict(category='Gaming',session_id=str(i),detector=detector,
                vector=preferences.vector(detector),rating=rating,rating_id=i,retention=rating*8,target=rating*.95))
        result=preferences.evaluate(examples)
        row=result['report'][0]
        self.assertTrue(row['performance_evaluated'])
        self.assertGreater(row['after'],row['before'])
        self.assertTrue(row['ranking'])
        for e in examples[4:]:
            e.pop('target')
            e.pop('retention')
        row=preferences.evaluate(examples)['report'][0]
        self.assertFalse(row['performance_evaluated'])
