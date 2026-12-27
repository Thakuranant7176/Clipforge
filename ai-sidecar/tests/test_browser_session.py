import unittest
from unittest.mock import patch
from fastapi import HTTPException
import browser_session as browser
import live_capture,smart_capture

class BrowserChecks(unittest.TestCase):
 def test_legacy_preference_is_never_applied(self):
  req=live_capture.PreviewRequest(url='https://www.youtube.com/watch?v=example',use_brave_session=True,brave_profile='/legacy')
  browser.apply(req)
  self.assertFalse(req.use_brave_session)
  self.assertIsNone(req.brave_profile)
  with self.assertRaises(HTTPException):browser.obsolete()
  self.assertNotIn('cookiesfrombrowser',smart_capture.download_options({'use_brave_session':True}))
 def test_no_browser_cookie_reader_or_account_claim(self):
  with patch.object(live_capture.yt_dlp,'YoutubeDL') as y:
   y.return_value.__enter__.return_value.extract_info.return_value={'live_status':'is_live','url':'sample'}
   live_capture._resolve_stream('https://youtube.com/watch?v=test',True,'/legacy')
   self.assertNotIn('cookiesfrombrowser',y.call_args.args[0])
  self.assertEqual(browser.status()['mode'],'system')
  self.assertIn('sign-in',str(live_capture.access_error(Exception('sign in'))))


 def test_challenge_is_distinct_from_restricted_recording(self):
  error=str(live_capture.access_error(Exception('Sign in to confirm you’re not a bot. --cookies-from-browser')))
  self.assertIn('human verification',error)
  self.assertNotIn('cookies',error)
  self.assertNotIn('human verification',str(live_capture.access_error(Exception('private video'))))
