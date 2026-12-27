import unittest

from clipforge_ref.compose import (CropProfile, Layout, Rect, build_filter_graph,
                                   build_render_cmd, cover_crop, escape_filter_value,
                                   visible_fraction)

PROFILE = CropProfile(webcam=Rect(900, 20, 360, 220), gameplay=Rect(0, 0, 1280, 720))


class LayoutMath(unittest.TestCase):
    def test_default_regions_35_65(self):
        self.assertEqual(Layout().regions(), (1080, 672, 1080, 1248))

    def test_presets_30_40(self):
        self.assertEqual(Layout(top_pct=30).regions(), (1080, 576, 1080, 1344))
        self.assertEqual(Layout(top_pct=40).regions(), (1080, 768, 1080, 1152))

    def test_regions_always_fill_frame_with_even_heights(self):
        for pct in (25, 33.3, 35, 37.5, 41, 50):
            w, ch, _, gh = Layout(top_pct=pct).regions()
            self.assertEqual(ch + gh, 1920)
            self.assertEqual(ch % 2, 0)
            self.assertEqual(gh % 2, 0)


class Crops(unittest.TestCase):
    def test_gameplay_cover_crop_keeps_aspect_and_reports_loss(self):
        src = Rect(0, 0, 1280, 720)
        c = cover_crop(src, 1080, 1248)
        self.assertEqual((c.w, c.h, c.x, c.y), (623, 720, 328, 0))
        self.assertAlmostEqual(c.w / c.h, 1080 / 1248, places=2)
        self.assertAlmostEqual(visible_fraction(src, c), 0.4867, places=3)  # limitation, see KNOWN_ISSUES

    def test_webcam_cover_crop(self):
        c = cover_crop(Rect(900, 20, 360, 220), 1080, 672)
        self.assertEqual((c.w, c.h, c.x, c.y), (354, 220, 903, 20))

    def test_crop_never_leaves_source_rect(self):
        src = Rect(100, 50, 500, 300)
        for fx in (0, 0.25, 1, 5, -3):
            for fy in (0, 0.5, 1):
                c = cover_crop(src, 1080, 672, (fx, fy))
                self.assertGreaterEqual(c.x, src.x)
                self.assertGreaterEqual(c.y, src.y)
                self.assertLessEqual(c.x + c.w, src.x + src.w)
                self.assertLessEqual(c.y + c.h, src.y + src.h)

    def test_tall_source_trims_height(self):
        c = cover_crop(Rect(0, 0, 400, 800), 1080, 672)
        self.assertEqual((c.w, c.h), (400, 249))


class Commands(unittest.TestCase):
    def test_escape_filter_value_two_levels(self):
        self.assertEqual(escape_filter_value("/tmp/a b/it's: x.ass"), "/tmp/a b/it\\\\\\'s\\\\: x.ass")
        self.assertEqual(escape_filter_value("C:\\subs\\a.ass"), "C\\\\:/subs/a.ass")
        self.assertEqual(escape_filter_value("a,b;c=d[e]"), "a\\,b\\;c\\=d\\[e\\]")

    def test_filter_graph_has_expected_stages(self):
        g = build_filter_graph(PROFILE, Layout(), ass_path="/tmp/x.ass", fontsdir="/tmp/fonts")
        for token in ("split=2", "vstack=inputs=2", "fps=30", "scale=1080:672", "scale=1080:1248",
                      "ass=filename=/tmp/x.ass:fontsdir=/tmp/fonts", "[v]"):
            self.assertIn(token, g)
        self.assertNotIn("ass=", build_filter_graph(PROFILE, Layout()))

    def test_render_cmd_is_argv_list_and_validates_duration(self):
        cmd = build_render_cmd("in.mp4", "out.mp4", 5, 17, PROFILE)
        self.assertTrue(all(isinstance(a, str) for a in cmd))
        self.assertEqual(cmd[cmd.index("-t") + 1], "12.000")
        self.assertIn("aresample=async=1:first_pts=0", cmd)
        for enc in ("libx264", "h264_videotoolbox"):
            self.assertIn(enc, build_render_cmd("i", "o", 0, 20, PROFILE, encoder=enc))
        for a, b in ((0, 5), (0, 120)):
            with self.assertRaises(ValueError):
                build_render_cmd("i", "o", a, b, PROFILE)
        with self.assertRaises(ValueError):
            build_render_cmd("i", "o", 0, 20, PROFILE, encoder="nope")

    def test_loudnorm_optional(self):
        self.assertNotIn("loudnorm", " ".join(build_render_cmd("i", "o", 0, 20, PROFILE)))
        self.assertIn("loudnorm", " ".join(build_render_cmd("i", "o", 0, 20, PROFILE, loudnorm=True)))


if __name__ == "__main__":
    unittest.main()
