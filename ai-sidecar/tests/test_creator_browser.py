"""Creator browser checks run with fake directories and no external logins."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException
import creator_browser as browser
import distribution


class CreatorBrowserTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        env = patch.multiple(browser, PROFILES=root / 'Profiles',
                             BRAVE=root / 'Brave Browser.app', PREFERENCE=root / 'ClipForge/creator-browser.json')
        env.start()
        self.addCleanup(env.stop)
        self.binary = browser.BRAVE / 'Contents/MacOS/Brave Browser'
        self.binary.parent.mkdir(parents=True)
        self.binary.touch()
        self.profile = browser.PROFILES / 'Profile 1'
        self.profile.mkdir(parents=True)
        (browser.PROFILES / 'Default').mkdir()
        launch = patch.object(browser.subprocess, 'run')
        self.launch = launch.start()
        self.addCleanup(launch.stop)

    def test_work_only(self):
        browser.PREFERENCE.parent.mkdir()
        browser.PREFERENCE.with_name("safari-work.json").write_text('["gaming","Personal","Default","podcast"]')
        self.assertEqual([x['id'] for x in browser.choices()['choices']],['Safari:gaming','Safari:podcast'])
        with self.assertRaises(browser.BrowserError):
            browser.create_profile()
        for folder in ('Safari:Personal','Safari','system','Profile 1','Default','Google Chrome'):
            with self.assertRaises(browser.BrowserError):
                browser._launch('https://example.com',route=dict(selected=folder,identity=folder))
        self.launch.assert_not_called()
        browser.select('Safari:gaming')
        browser.open_dashboard('youtube')
        self.assertEqual([c.args[0][0] for c in self.launch.call_args_list],['/usr/bin/osascript','/usr/bin/pbcopy'])
        self.launch.side_effect=subprocess.CalledProcessError(1,'cancel')
        with self.assertRaises(browser.BrowserError):
            browser.open_dashboard('instagram')
        self.assertEqual(self.launch.call_count,3)

    def test_selection_survives_reload_and_explicit_reset(self):
        self.assertEqual(browser.current()['selected'], 'system')
        browser.select('Profile 1', 'Editing')
        self.assertEqual(browser.current()['label'], 'Brave · Editing')
        self.assertEqual(browser.PREFERENCE.stat().st_mode & 0o777, 0o600)
        self.assertEqual([item['id'] for item in browser.choices()['choices']], ['system', 'Default', 'Profile 1'])
        browser.select('system')
        browser.open_dashboard('youtube')
        self.assertEqual(self.launch.call_args.args[0], ['/usr/bin/open', 'https://studio.youtube.com/'])
        self.assertEqual(browser.select('Profile 1')['label'], 'Brave · Editing')

    def test_fresh_setup_needs_no_profile_or_saved_setting(self):
        self.binary.unlink()
        result = browser.choices()
        self.assertEqual(result['selected'], 'system')
        self.assertEqual([p['id'] for p in result['choices']], ['system'])
        self.assertFalse(browser.PREFERENCE.exists())
        self.launch.assert_not_called()

    def test_setup_label_is_local_optional_and_specific_to_the_profile(self):
        self.assertEqual(browser.select('Profile 1')['label'], 'Brave · Profile 1')
        self.assertEqual(browser.select('Profile 1', '  Publishing  ')['label'], 'Brave · Publishing')
        self.assertEqual(browser.select('Default')['label'], 'Brave · Default')
        self.assertEqual(browser.select('Profile 1')['choices'][2]['alias'], 'Publishing')
        with self.assertRaises(browser.BrowserError):
            browser.select('Profile 1', 'a' * 49)
        self.assertEqual(browser.current()['label'], 'Brave · Publishing')
        self.assertEqual(browser.select('Profile 1', '')['label'], 'Brave · Profile 1')
        self.assertFalse(list(self.profile.iterdir()))
        self.launch.assert_not_called()

    def test_targets_stay_in_one_profile(self):
        browser.select('Profile 1')
        for provider, url in browser.DASHBOARDS.items():
            browser.open_dashboard(provider, 'Profile 1')
            args = self.launch.call_args.args[0]
            self.assertEqual(args, ['/usr/bin/open', '-n', '-a', str(browser.BRAVE), '--args',
                                    '--profile-directory=Profile 1', '--ignore-profile-directory-if-not-exists',
                                    '--new-window', url])
        self.assertEqual(browser.DASHBOARDS['youtube-upload'], 'https://www.youtube.com/upload')
        self.assertEqual(browser.DASHBOARDS['youtube'], 'https://studio.youtube.com/')

    def test_profile_missing_or_replaced_stops_open(self):
        browser.select('Profile 1')
        self.profile.rename(browser.PROFILES / 'old')
        for _ in range(2):
            self.assertTrue(browser.current()['problem'])
            with self.assertRaises(browser.BrowserError):
                browser.open_dashboard('youtube-upload')
            self.profile.mkdir(exist_ok=True)
        self.launch.assert_not_called()
        self.assertEqual(browser.select('Profile 1')['label'], 'Brave · Profile 1')

    def test_no_substitution_or_untrusted_target(self):
        browser.select('Profile 1')
        for folder in ('../Default', '/tmp', '--args', 'Guest Profile', 'Profile 1/..', 'Profile 1\n'):
            with self.assertRaises(browser.BrowserError):
                browser.select(folder)
        (browser.PROFILES / 'Profile 2').symlink_to(self.profile, target_is_directory=True)
        with self.assertRaises(browser.BrowserError):
            browser.select('Profile 2')
        with self.assertRaises(browser.BrowserError):
            browser.open_dashboard('https://example.org/')
        with self.assertRaises(browser.BrowserError):
            browser.open_google_consent('https://accounts.google.com.example.org/o/oauth2/v2/auth')
        with self.assertRaises(browser.BrowserError):
            browser.open_dashboard('youtube', expected='Default')
        self.binary.unlink()
        with self.assertRaises(browser.BrowserError):
            browser.open_dashboard('instagram')
        self.launch.assert_not_called()

    def test_damaged_preference_must_be_repaired_explicitly(self):
        browser.select('Profile 1')
        for content in ('{', 'null', json.dumps({'version': 1, 'selected': 'Default', 'aliases': {}})):
            browser.PREFERENCE.write_text(content)
            self.assertTrue(browser.choices()['problem'])
            with self.assertRaises(browser.BrowserError):
                browser.open_dashboard('instagram')
        self.launch.assert_not_called()
        self.assertEqual(browser.select('Default')['problem'], '')

    def test_failed_launch_does_not_open_another_profile(self):
        browser.select('Profile 1')
        self.launch.side_effect = subprocess.CalledProcessError(1, 'open')
        with self.assertRaises(browser.BrowserError):
            browser.open_dashboard('youtube')
        self.launch.assert_called_once()

    def test_oauth_consent_uses_same_profile_and_stops_if_missing(self):
        browser.select('Profile 1')
        self.launch.side_effect = OSError('test')
        with self.assertRaises(HTTPException) as failed:
            distribution.authorize()
        self.assertEqual(failed.exception.status_code, 409)
        args = self.launch.call_args.args[0]
        self.assertIn('--profile-directory=Profile 1', args)
        self.assertTrue(args[-1].startswith('https://accounts.google.com/o/oauth2/v2/auth?'))
        self.profile.rmdir()
        with self.assertRaises(HTTPException) as unavailable:
            distribution.authorize()
        self.assertIn('Brave profile', unavailable.exception.detail)
        self.launch.assert_called_once()


    def test_transient_spawn_rechecks_exact_profile(self):
        import errno
        browser.select('Profile 1')
        self.launch.side_effect=[OSError(errno.EAGAIN,'busy'),None]
        with patch.object(browser.time,'sleep'):
            browser.open_dashboard('youtube')
        self.assertEqual(self.launch.call_args_list[0],self.launch.call_args_list[1])
        self.launch.reset_mock()
        self.launch.side_effect=OSError(errno.EAGAIN,'busy')
        with patch.object(browser.time,'sleep',side_effect=lambda _:self.profile.rmdir()):
            with self.assertRaises(browser.BrowserError):
                browser.open_dashboard('youtube')
        self.launch.assert_called_once()
