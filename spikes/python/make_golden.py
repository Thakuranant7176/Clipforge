"""Generate golden vectors the Rust implementation must reproduce.

Usage: PYTHONPATH=. python3 make_golden.py   (writes ../../spec/golden/*)
tests/test_golden.py fails if the committed files drift from the reference code.
"""
import json
from pathlib import Path

from clipforge_ref import ass_karaoke as ak
from clipforge_ref.naming import clip_filename, streamer_folder_name
from clipforge_ref.scoring import DetectionProfile, PRESETS, score_candidate

GOLDEN = Path(__file__).resolve().parents[2] / "spec" / "golden"
BRO = [ak.Word("Bro,", 0.50, 0.80), ak.Word("what", 0.85, 1.10),
       ak.Word("just", 1.10, 1.35), ak.Word("happened?", 1.40, 2.00)]
ALL = lambda v: {s: v for s in ("chat", "speech", "audio", "visual", "unexpected")}
SCORING_INPUTS = [
    ("all_75_boundary_normal", "Balanced", ALL(75)), ("all_74_below", "Balanced", ALL(74)),
    ("all_90_boundary_high", "Balanced", ALL(90)), ("all_100", "Balanced", ALL(100)),
    ("chat_only_100_capped", "Balanced", {"chat": 100}),
    ("two_signals_redistributed", "Balanced", {"chat": 80, "speech": 60}),
    ("two_strong_signals_high", "Balanced", {"chat": 100, "speech": 100}),
    ("chat_spike_alone_others_zero", "Balanced", {"chat": 100, "speech": 0, "audio": 0, "visual": 0, "unexpected": 0}),
    ("mixed_realistic", "Balanced", {"chat": 92, "speech": 71, "audio": 85, "visual": None, "unexpected": 64}),
    ("conservative_mid", "Conservative", ALL(80)), ("sensitive_mid", "Sensitive", ALL(70)),
]


def scoring_cases():
    out = []
    for name, preset, signals in SCORING_INPUTS:
        p = PRESETS[preset]
        r = score_candidate(p, signals)
        out.append({"name": name, "preset": preset, "weights": dict(p.weights),
                    "candidate_threshold": p.candidate_threshold, "high_threshold": p.high_threshold,
                    "signals": signals,
                    "expected": {"total": r.total, "priority": r.priority,
                                 "effective_weights": r.effective_weights,
                                 "priority_cap_reason": r.priority_cap_reason}})
    return out


def naming_cases():
    return {"folders": {n: streamer_folder_name(n) for n in ("Kai Cenat", "xQc", "IShowSpeed", "a/b:c", "CON")},
            "filenames": [{"args": ["Kai Cenat", "GTA6", "Funny Reaction", "2026-11-17", 1],
                           "expected": clip_filename("Kai Cenat", "GTA6", "Funny Reaction", "2026-11-17", 1)}]}


def build():
    return {"scoring_cases.json": json.dumps(scoring_cases(), indent=2) + "\n",
            "naming_cases.json": json.dumps(naming_cases(), indent=2) + "\n",
            "gaming_bold_sample.ass": ak.to_ass(BRO, ak.CaptionStyle()),
            "gaming_bold_sample.srt": ak.to_srt(BRO, ak.CaptionStyle())}


if __name__ == "__main__":
    GOLDEN.mkdir(parents=True, exist_ok=True)
    for name, text in build().items():
        (GOLDEN / name).write_text(text, encoding="utf-8")
        print("wrote", GOLDEN / name)
