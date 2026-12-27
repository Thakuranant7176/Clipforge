"""End-to-end render tests on SYNTHETIC media only (no third-party content).

Artifacts are kept in $CF_E2E_DIR (default /tmp/cf_e2e) so frames can be inspected.
Environment: whatever ffmpeg is on PATH (Linux sandbox run is NOT a macOS result).
"""
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from urllib.parse import unquote, urlparse

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

from clipforge_ref import ass_karaoke as ak
from clipforge_ref.compose import CropProfile, Layout, Rect, build_render_cmd
from clipforge_ref.package import build_package

FFMPEG = shutil.which("ffmpeg")
FONT = "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf"
OUT = Path(os.environ.get("CF_E2E_DIR", "/tmp/cf_e2e"))
WORK = OUT / "it's: a test dir"          # deliberately hostile path: space, colon, apostrophe
PROFILE = CropProfile(webcam=Rect(900, 20, 360, 220), gameplay=Rect(0, 0, 880, 720))   # gameplay crop excludes the cam box
LAYOUT = Layout()
IN_S, OUT_S = 5.0, 17.0                  # flash + beep sit at t=10 in the source -> t=5 in the clip
WORDS = [ak.Word("Bro,", 0.50, 0.80), ak.Word("what", 0.85, 1.10),
         ak.Word("just", 1.10, 1.35), ak.Word("happened?", 1.40, 2.00)]


def run(cmd):
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode:
        raise AssertionError(f"{' '.join(map(str, cmd))}\n{r.stderr.decode()[-1500:]}")
    return r.stdout


def probe(path):
    out = run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
    return json.loads(out)


def frame_rgb(path, t, w=1080, h=1920):
    raw = run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(int)


def yellow_mask(img, tol=40):
    target = np.array([255, 216, 77])
    return (np.abs(img - target) <= tol).all(axis=2)


@unittest.skipUnless(FFMPEG and np is not None, "needs ffmpeg + numpy")
class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutil.rmtree(OUT, ignore_errors=True)
        WORK.mkdir(parents=True)
        cls.src = WORK / "source.mp4"
        vf = ("drawbox=x=900:y=20:w=360:h=220:color=magenta@1:t=fill,"
              "drawbox=x=0:y=0:w=iw:h=ih:color=white@1:t=fill:enable='between(t,10,10.1)'")
        if Path(FONT).exists():
            vf = (f"drawbox=x=900:y=20:w=360:h=220:color=magenta@1:t=fill,"
                  f"drawtext=fontfile={FONT}:text=CAM:fontsize=90:fontcolor=white:x=940:y=80,"
                  "drawbox=x=0:y=0:w=iw:h=ih:color=white@1:t=fill:enable='between(t,10,10.1)'")
        run([FFMPEG, "-v", "error", "-y",
             "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=40",
             "-f", "lavfi", "-i", "aevalsrc='if(between(t,10,10.2),0.8*sin(2*PI*1000*t),0)':s=48000:d=40",
             "-vf", vf, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "128k", str(cls.src)])
        cls.ass = WORK / "sub's: test.ass"
        cls.ass.write_text(ak.to_ass(WORDS), encoding="utf-8")
        cls.clean = WORK / "clean.mp4"
        cls.cap = WORK / "captioned.mp4"
        run(build_render_cmd(str(cls.src), str(cls.clean), IN_S, OUT_S, PROFILE, LAYOUT))
        fonts = str(Path(FONT).parent) if Path(FONT).exists() else None
        run(build_render_cmd(str(cls.src), str(cls.cap), IN_S, OUT_S, PROFILE, LAYOUT,
                             ass_path=str(cls.ass), fontsdir=fonts))

    def test_output_format_matches_spec(self):
        for f in (self.clean, self.cap):
            info = probe(f)
            v = next(s for s in info["streams"] if s["codec_type"] == "video")
            a = next(s for s in info["streams"] if s["codec_type"] == "audio")
            self.assertEqual((v["width"], v["height"]), (1080, 1920))
            self.assertEqual(v["codec_name"], "h264")
            self.assertEqual(v["pix_fmt"], "yuv420p")
            self.assertEqual(v["r_frame_rate"], "30/1")
            self.assertEqual(a["codec_name"], "aac")
            self.assertEqual(int(a["sample_rate"]), 48000)
            self.assertAlmostEqual(float(info["format"]["duration"]), OUT_S - IN_S, delta=0.15)
            self.assertAlmostEqual(float(v["duration"]), float(a["duration"]), delta=0.1)

    def test_av_sync_flash_vs_beep(self):
        # video: first frame whose downscaled luma is ~white (flash is full-frame)
        raw = run([FFMPEG, "-v", "error", "-i", str(self.clean), "-vf", "scale=16:16,format=gray",
                   "-f", "rawvideo", "-"])
        frames = np.frombuffer(raw, np.uint8).reshape(-1, 256).mean(axis=1)
        vt = int(np.argmax(frames > 250)) / 30.0
        # audio: first sample above threshold
        pcm = np.frombuffer(run([FFMPEG, "-v", "error", "-i", str(self.clean), "-vn", "-ac", "1",
                                 "-ar", "48000", "-f", "s16le", "-"]), np.int16)
        at = int(np.argmax(np.abs(pcm) > 4000)) / 48000.0
        print(f"\n[sync] flash at {vt:.3f}s  beep at {at:.3f}s  delta {abs(vt-at)*1000:.1f} ms")
        self.assertAlmostEqual(vt, 5.0, delta=0.08)
        self.assertAlmostEqual(at, 5.0, delta=0.08)
        self.assertLess(abs(vt - at), 0.05)

    def test_active_word_is_highlighted_and_moves(self):
        cents = []
        for t in (0.65, 1.65):                      # BRO, then HAPPENED?
            diff = yellow_mask(frame_rgb(self.cap, t)) & ~yellow_mask(frame_rgb(self.clean, t))
            diff[:1000, :] = False                   # caption zone only
            diff[1500:, :] = False
            n = int(diff.sum())
            self.assertGreater(n, 400, f"no highlight pixels at t={t}")
            ys, xs = np.nonzero(diff)
            cents.append((xs.mean(), ys.mean()))
        dist = ((cents[0][0] - cents[1][0]) ** 2 + (cents[0][1] - cents[1][1]) ** 2) ** 0.5
        print(f"\n[highlight] centroids {cents[0]} -> {cents[1]}  moved {dist:.0f}px")
        self.assertGreater(dist, 60)

    def test_no_caption_before_first_word(self):
        t = 0.2
        diff = yellow_mask(frame_rgb(self.cap, t)) & ~yellow_mask(frame_rgb(self.clean, t))
        self.assertLess(int(diff[1000:1500].sum()), 50)

    def test_split_layout_matches_independent_crops_of_the_source(self):
        """Rendered top/bottom must equal crops of the SOURCE frame made by separate ffmpeg calls."""
        def src_crop(rect, w, h):
            raw = run([FFMPEG, "-v", "error", "-ss", f"{IN_S + 2.0:.3f}", "-i", str(self.src),
                       "-frames:v", "1", "-vf", f"crop={rect},scale={w}:{h}:flags=lanczos",
                       "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
            return np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(int)
        top_exp = src_crop("354:220:903:20", 1080, 672)          # webcam cover-crop of the cam box
        bot_exp = src_crop("623:720:128:0", 1080, 1248)          # gameplay cover-crop (cam excluded)
        img = frame_rgb(self.clean, 2.0)
        top, bot = img[:672], img[672:]
        mad = lambda a, b: float(np.abs(a - b).mean())
        ok_top, ok_bot = mad(top, top_exp), mad(bot, bot_exp)
        swapped = mad(top, bot_exp[:672]) + mad(bot[:672], top_exp)
        print(f"\n[layout] mean-abs-diff top={ok_top:.2f} bottom={ok_bot:.2f} (swapped control {swapped:.1f})")
        self.assertLess(ok_top, 6.0)
        self.assertLess(ok_bot, 12.0)          # moving testsrc2 content + h264 loss
        self.assertGreater(swapped, 4 * (ok_top + ok_bot))

    def test_caption_stays_inside_safe_margins(self):
        for t in (0.65, 1.65):
            a, b = frame_rgb(self.cap, t), frame_rgb(self.clean, t)
            ch = (np.abs(a - b).max(axis=2) > 60)
            ch[:1000, :] = False
            ys, xs = np.nonzero(ch)
            self.assertGreater(len(xs), 2000)
            print(f"\n[margins] t={t}: caption bbox x={xs.min()}..{xs.max()} y={ys.min()}..{ys.max()} "
                  f"(width {xs.max()-xs.min()}px of 1080)")
            self.assertGreaterEqual(xs.min(), 60)
            self.assertLessEqual(xs.max(), 1080 - 60)
            self.assertGreater(ys.min(), 672 + 40)                 # never over the webcam region

    def test_davinci_package(self):
        pkg = build_package(WORK / "pkg", "kai-cenat_test_001", str(self.src), IN_S, OUT_S,
                            PROFILE, LAYOUT, [ak.Word(w.text, w.start + IN_S, w.end + IN_S) for w in WORDS],
                            ak.CaptionStyle(), final_captioned=self.cap, final_clean=self.clean)
        for rel in ("timeline.fcpxml", "Media/webcam.mov", "Media/gameplay.mov", "Media/audio.wav",
                    "Captions/subtitles.ass", "Captions/subtitles.srt", "final_captioned.mp4",
                    "final_clean.mp4", "thumbnail.jpg", "metadata.json", "README.md"):
            self.assertTrue((pkg / rel).is_file(), rel)
        w = probe(pkg / "Media/webcam.mov")["streams"][0]
        g = probe(pkg / "Media/gameplay.mov")["streams"][0]
        self.assertEqual((w["width"], w["height"]), (1080, 672))
        self.assertEqual((g["width"], g["height"]), (1080, 1248))
        self.assertAlmostEqual(float(probe(pkg / "Media/audio.wav")["format"]["duration"]), 12.0, delta=0.05)
        import xml.etree.ElementTree as ET
        root = ET.fromstring((pkg / "timeline.fcpxml").read_text().split("<!DOCTYPE fcpxml>\n", 1)[1])
        for a in root.iter("asset"):
            self.assertTrue(Path(unquote(urlparse(a.get("src")).path)).is_file(), a.get("src"))
        if shutil.which("xmllint"):
            run(["xmllint", "--noout", str(pkg / "timeline.fcpxml")])


if __name__ == "__main__":
    unittest.main()
