import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import smart_capture


class DownloadProcessTests(unittest.TestCase):
    def test_verbose_child_does_not_block_on_stderr(self):
        with tempfile.TemporaryDirectory() as scratch:
            job={'scratch':scratch,'stop':threading.Event()}
            result=smart_capture._run_download(job,[sys.executable,'-c',
                "import sys; sys.stderr.write('x'*2000000+'finished'); sys.exit(7)"],timeout=5)
            self.assertEqual(result[0],7)
            self.assertTrue(result[1].endswith('finished'))
            self.assertLessEqual(len(result[1]),65536)
            self.assertNotIn('download_process',job)

    def test_stop_and_timeout_reap_child(self):
        for stop in (False,True):
            with self.subTest(stop=stop),tempfile.TemporaryDirectory() as scratch:
                job={'scratch':scratch,'stop':threading.Event()}
                if stop:job['stop'].set()
                real_terminate=smart_capture._terminate_download
                with patch.object(smart_capture,'_terminate_download',wraps=real_terminate) as terminate:
                    with self.assertRaisesRegex(ValueError,'Download stopped' if stop else 'Download timed out'):
                        smart_capture._run_download(job,[sys.executable,'-c','import time; time.sleep(30)'],timeout=.1)
                    self.assertIsNotNone(terminate.call_args[0][0].poll())
                self.assertNotIn('download_process',job)
