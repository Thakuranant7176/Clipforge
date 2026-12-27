import unittest
from unittest.mock import patch,MagicMock
import smart_capture,live_capture
class RecordedPreview(unittest.TestCase):
 def test_preview_request_needs_no_capture_source_kind(self):
  request=live_capture.PreviewRequest(url='https://www.youtube.com/watch?v=example',recorded=True,use_brave_session=False)
  fake=MagicMock();fake.__enter__.return_value.extract_info.return_value={'url':'https://example.test/video.mp4','title':'Recorded'}
  with patch.object(smart_capture.yt_dlp,'YoutubeDL',return_value=fake):
   result=smart_capture.video_preview(request)
  self.assertEqual(result[1],'Recorded')
 def test_recording_prefers_hls_with_audio_and_falls_back_when_absent(self):
  import yt_dlp
  def video(id,protocol,height):return dict(format_id=id,url='https://example.test/'+id,protocol=protocol,ext='mp4',vcodec='avc1',acodec='none',width=1920,height=height)
  def audio(id,protocol):return dict(format_id=id,url='https://example.test/'+id,protocol=protocol,ext='m4a',vcodec='none',acodec='mp4a',abr=128)
  formats=[video('hls-video','m3u8_native',1080),audio('hls-audio','m3u8_native'),video('direct-video','https',1080),audio('direct-audio','https')]
  for candidates,expected in ((formats,'hls-video+hls-audio'),(formats[2:],'direct-video+direct-audio')):
   with yt_dlp.YoutubeDL({'format':smart_capture.RECORDING_FORMAT,'quiet':True,'no_warnings':True}) as y:
    result=y.process_ie_result({'id':'fixture','title':'fixture','formats':candidates},download=False)
   self.assertEqual(result['format_id'],expected)
