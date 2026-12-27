import tempfile
import unittest
from pathlib import Path

from clipforge_ref.naming import (NamingError, clip_filename, create_session_dirs,
                                  next_sequence, resolve_streamer_folder, session_dirs,
                                  slugify, streamer_folder_name)


class Names(unittest.TestCase):
    def test_slugify(self):
        self.assertEqual(slugify("Kai Cenat"), "kai-cenat")
        self.assertEqual(slugify("GTA 6!!"), "gta-6")
        self.assertEqual(slugify("Ünïcode Nâme"), "unicode-name")
        self.assertEqual(slugify("???"), "unknown")

    def test_folder_names(self):
        self.assertEqual(streamer_folder_name("Kai Cenat"), "KaiCenat")
        self.assertEqual(streamer_folder_name("xQc"), "xQc")
        self.assertEqual(streamer_folder_name("IShowSpeed"), "IShowSpeed")
        self.assertEqual(streamer_folder_name("a/b:c"), "abc")
        self.assertEqual(streamer_folder_name("CON"), "_CON")
        for bad in ("", "   ", "..", "...", "///"):
            with self.assertRaises(NamingError, msg=repr(bad)):
                streamer_folder_name(bad)

    def test_collision_never_mixes_streamers(self):
        reg = {"KaiCenat": "twitch:1"}
        self.assertEqual(resolve_streamer_folder("Kai Cenat", "twitch", "twitch:1", reg), "KaiCenat")
        other = resolve_streamer_folder("Kai Cenat", "youtube", "yt:9", reg)
        self.assertEqual(other, "KaiCenat__youtube")
        reg2 = {**reg, other: "yt:9"}
        third = resolve_streamer_folder("kai cenat", "youtube", "yt:77", reg2)
        self.assertNotIn(third.lower(), {k.lower() for k in reg2})

    def test_collision_is_case_insensitive(self):
        reg = {"kaicenat": "twitch:1"}   # macOS APFS / Windows are case-insensitive
        self.assertNotEqual(resolve_streamer_folder("KaiCenat", "twitch", "twitch:2", reg).lower(),
                            "kaicenat")

    def test_clip_filename_matches_spec_example(self):
        self.assertEqual(clip_filename("Kai Cenat", "GTA6", "Funny Reaction", "2026-11-17", 1),
                         "kai-cenat_gta6_funny-reaction_2026-11-17_001.mp4")
        for bad in (("2026/11/17", 1), ("2026-11-17", 0)):
            with self.assertRaises(NamingError):
                clip_filename("a", "b", "c", bad[0], bad[1])

    def test_next_sequence(self):
        ex = ["kai-cenat_gta6_funny-reaction_2026-11-17_001.mp4",
              "kai-cenat_gta6_funny-reaction_2026-11-17_007.mp4",
              "kai-cenat_gta6_funny-reaction_2026-11-17_007.srt",
              "kai-cenat_gta6_funny-reaction_2026-11-16_099.mp4",
              "xqc_gta6_funny-reaction_2026-11-17_050.mp4"]
        self.assertEqual(next_sequence(ex, "Kai Cenat", "GTA6", "Funny Reaction", "2026-11-17"), 8)
        self.assertEqual(next_sequence([], "Kai Cenat", "GTA6", "x", "2026-11-17"), 1)


class Paths(unittest.TestCase):
    def test_session_layout(self):
        with tempfile.TemporaryDirectory() as d:
            dirs = create_session_dirs(Path(d), "KaiCenat", "sess_01")
            self.assertEqual(set(dirs), {"Candidates", "Exports", "DaVinci", "Metadata"})
            for p in dirs.values():
                self.assertTrue(p.is_dir())
                self.assertEqual(p.parent.parent.parent.name, "KaiCenat")

    def test_traversal_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for folder, sess in (("..", "s1"), ("../../etc", "s1"), ("a/../../b", "s1"),
                                 ("KaiCenat", "../x"), ("KaiCenat", "a/b"), ("KaiCenat", "")):
                with self.assertRaises(NamingError, msg=f"{folder!r},{sess!r}"):
                    session_dirs(Path(d), folder, sess)


if __name__ == "__main__":
    unittest.main()
