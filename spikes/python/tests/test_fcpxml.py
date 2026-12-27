import re
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from clipforge_ref.compose import Layout
from clipforge_ref.fcpxml import build_fcpxml, position_units, rational, region_positions

TIME_RE = re.compile(r"^(0|\d+/30)s$")


def parse(xml: str):
    return ET.fromstring(xml.split("<!DOCTYPE fcpxml>\n", 1)[1])


class Timeline(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="cf fcpxml "))
        self.xml = build_fcpxml("kai-cenat_clip_001", 12.0, Layout(), self.dir)
        self.root = parse(self.xml)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_header_and_version(self):
        self.assertTrue(self.xml.startswith('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>'))
        self.assertEqual(self.root.get("version"), "1.8")

    def test_all_refs_resolve_and_ids_unique(self):
        ids = [e.get("id") for e in self.root.iter() if e.get("id")]
        self.assertEqual(len(ids), len(set(ids)))
        for e in self.root.iter():
            for attr in ("ref", "format"):
                v = e.get(attr)
                if v and e.tag != "format":
                    self.assertIn(v, ids, f"{e.tag}@{attr}={v}")
        seq = self.root.find(".//sequence")
        self.assertIn(seq.get("format"), ids)

    def test_sequence_is_vertical_30fps(self):
        fmt = self.root.find(".//format[@id='r1']")
        self.assertEqual((fmt.get("width"), fmt.get("height"), fmt.get("frameDuration")),
                         ("1080", "1920", "1/30s"))

    def test_all_times_are_exact_frame_rationals(self):
        checked = 0
        for e in self.root.iter():
            for a in ("duration", "offset", "start", "tcStart"):
                v = e.get(a)
                if v and a != "tcStart":
                    self.assertRegex(v, TIME_RE)
                    checked += 1
        self.assertGreater(checked, 10)
        self.assertEqual(self.root.find(".//sequence").get("duration"), "360/30s")

    def test_tracks_are_separate_and_cover_full_duration(self):
        spine = self.root.find(".//spine")
        game = spine.find("asset-clip")
        cam = game.find("asset-clip[@lane='1']")
        aud = game.find("asset-clip[@lane='-1']")
        self.assertEqual((game.get("name"), cam.get("name"), aud.get("name")), ("Gameplay", "Webcam", "Audio"))
        for c in (game, cam, aud):
            self.assertEqual(c.get("duration"), "360/30s")
            self.assertEqual(c.get("offset"), "0s")
        self.assertIsNotNone(cam.find("adjust-transform"))   # editable transform present
        self.assertIsNotNone(game.find("adjust-transform"))

    def test_geometry_values_for_default_layout(self):
        cam_y, game_y = region_positions(Layout())
        self.assertEqual((cam_y, game_y), (32.5, -17.5))
        self.assertEqual(position_units(624, 1920), 32.5)

    def test_sources_are_absolute_file_uris_with_encoded_spaces(self):
        for a in self.root.iter("asset"):
            self.assertTrue(a.get("src").startswith("file:///"), a.get("src"))
            self.assertIn("cf%20fcpxml%20", a.get("src"))

    def test_rejects_zero_duration(self):
        with self.assertRaises(ValueError):
            build_fcpxml("x", 0.0, Layout(), self.dir)

    def test_rational(self):
        self.assertEqual((rational(0, 30), rational(90, 30)), ("0s", "90/30s"))

    @unittest.skipUnless(shutil.which("xmllint"), "xmllint not installed")
    def test_xmllint_wellformed(self):
        p = self.dir / "timeline.fcpxml"
        p.write_text(self.xml, encoding="utf-8")
        r = subprocess.run(["xmllint", "--noout", str(p)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
