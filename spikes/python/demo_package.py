"""Build a demo DaVinci package from SYNTHETIC media so the FCPXML can be import-tested in Resolve.

Usage:  python3 demo_package.py /path/to/output_dir
Needs:  ffmpeg + ffprobe on PATH (libass for the captioned render).
Then in DaVinci Resolve: File > Import > Timeline... > <output_dir>/pkg/timeline.fcpxml
Record the outcome in CHECKLIST/08_TEST_RESULTS.md (T-RESOLVE-01) and 05_KNOWN_ISSUES.md (KI-003).
"""
import shutil
import subprocess
import sys
from pathlib import Path

from clipforge_ref import ass_karaoke as ak
from clipforge_ref.compose import CropProfile, Layout, Rect, build_render_cmd
from clipforge_ref.package import build_package

FONT_CANDIDATES = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                   "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def main(out_dir: str) -> None:
    out = Path(out_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    src = out / "synthetic_source.mp4"
    vf = "drawbox=x=900:y=20:w=360:h=220:color=magenta@1:t=fill"
    font = next((f for f in FONT_CANDIDATES if Path(f).exists()), None)
    if font:
        vf += f",drawtext=fontfile={font}:text=CAM:fontsize=90:fontcolor=white:x=940:y=80"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=40",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=40", "-vf", vf,
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(src)],
                   check=True)
    profile = CropProfile(webcam=Rect(900, 20, 360, 220), gameplay=Rect(0, 0, 880, 720))
    layout, style = Layout(), ak.CaptionStyle()
    words = [ak.Word(w, 5.5 + i * 0.35, 5.5 + i * 0.35 + 0.3)
             for i, w in enumerate("Bro, what just happened? That was insane.".split())]
    ass = out / "demo.ass"
    ass.write_text(ak.to_ass(ak.rebase_words(words, 5.0, 17.0), style), encoding="utf-8")
    cap, clean = out / "final_captioned.mp4", out / "final_clean.mp4"
    subprocess.run(build_render_cmd(str(src), str(cap), 5.0, 17.0, profile, layout, ass_path=str(ass)), check=True)
    subprocess.run(build_render_cmd(str(src), str(clean), 5.0, 17.0, profile, layout), check=True)
    pkg = build_package(out / "pkg", "demo_clip_001", str(src), 5.0, 17.0, profile, layout, words, style,
                        final_captioned=cap, final_clean=clean)
    print("Package:", pkg)
    print("Import into Resolve: File > Import > Timeline...  ->", pkg / "timeline.fcpxml")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not shutil.which("ffmpeg"):
        sys.exit(__doc__)
    main(sys.argv[1])
