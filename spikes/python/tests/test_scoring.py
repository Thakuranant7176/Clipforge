import math
import unittest

from clipforge_ref.scoring import (DEFAULT_WEIGHTS, PRESETS, SIGNALS, DetectionProfile,
                                   ScoringError, normalize_weights, score_candidate,
                                   validate_thresholds, validate_weights)

ALL = {s: 80.0 for s in SIGNALS}


class Weights(unittest.TestCase):
    def test_defaults_match_spec(self):
        self.assertEqual(DEFAULT_WEIGHTS, {"chat": 25, "speech": 25, "audio": 20,
                                           "visual": 15, "unexpected": 15})
        self.assertEqual(sum(DEFAULT_WEIGHTS.values()), 100)
        p = DetectionProfile()
        self.assertEqual((p.candidate_threshold, p.high_threshold), (75, 90))

    def test_weights_not_summing_to_100_are_normalized(self):
        doubled = {k: v * 2 for k, v in DEFAULT_WEIGHTS.items()}
        a = normalize_weights(doubled)
        b = normalize_weights(DEFAULT_WEIGHTS)
        for s in SIGNALS:
            self.assertAlmostEqual(a[s], b[s])
        self.assertAlmostEqual(sum(a.values()), 1.0)
        odd = normalize_weights({"chat": 50, "speech": 50, "audio": 0, "visual": 0, "unexpected": 0})
        self.assertEqual((odd["chat"], odd["speech"], odd["audio"]), (0.5, 0.5, 0.0))

    def test_invalid_weights_rejected(self):
        zero = {s: 0 for s in SIGNALS}
        for bad in (zero, {**DEFAULT_WEIGHTS, "chat": -1}, {**DEFAULT_WEIGHTS, "chat": math.nan},
                    {**DEFAULT_WEIGHTS, "chat": math.inf}, {"chat": 100}, {**DEFAULT_WEIGHTS, "chat": True}):
            with self.assertRaises(ScoringError, msg=str(bad)):
                validate_weights(bad)

    def test_redistribution_over_available_signals(self):
        eff = normalize_weights(DEFAULT_WEIGHTS, {"chat", "speech"})
        self.assertEqual((eff["chat"], eff["speech"], eff["audio"]), (0.5, 0.5, 0.0))
        r = score_candidate(DetectionProfile(), {"chat": 80, "speech": 60})
        self.assertEqual(r.total, 70.0)

    def test_unavailable_is_not_negative_evidence(self):
        r = score_candidate(DetectionProfile(), {"chat": 90, "speech": 90})
        self.assertEqual(r.total, 90.0)   # not 90 * 0.5

    def test_nothing_scorable_raises(self):
        with self.assertRaises(ScoringError):
            score_candidate(DetectionProfile(), {})
        p = DetectionProfile(weights={"chat": 0, "speech": 10, "audio": 10, "visual": 10, "unexpected": 10})
        with self.assertRaises(ScoringError):   # only a zero-weight signal is available
            score_candidate(p, {"chat": 99})


class Thresholds(unittest.TestCase):
    def test_validation(self):
        validate_thresholds(75, 90)
        for c, h in ((90, 90), (90, 75), (-1, 50), (50, 101), (math.nan, 90)):
            with self.assertRaises(ScoringError, msg=f"{c},{h}"):
                validate_thresholds(c, h)

    def test_presets_valid_and_balanced_is_default(self):
        for p in PRESETS.values():
            p.validate()
        b = PRESETS["Balanced"]
        self.assertEqual((b.candidate_threshold, b.high_threshold, dict(b.weights)),
                         (75, 90, DEFAULT_WEIGHTS))


class Priority(unittest.TestCase):
    def at(self, v):
        return score_candidate(DetectionProfile(), {s: v for s in SIGNALS})

    def test_bands(self):
        self.assertEqual(self.at(74).priority, "below_threshold")
        self.assertEqual(self.at(75).priority, "normal")
        self.assertEqual(self.at(89).priority, "normal")
        self.assertEqual(self.at(90).priority, "high")
        self.assertEqual(self.at(100).total, 100.0)

    def test_single_signal_cannot_be_high_priority(self):
        r = score_candidate(DetectionProfile(), {"chat": 100})
        self.assertEqual((r.total, r.priority), (100.0, "normal"))
        self.assertIn("capped", r.priority_cap_reason)

    def test_dominant_weight_single_corroborator_is_capped(self):
        p = DetectionProfile(weights={"chat": 100, "speech": 1, "audio": 1, "visual": 1, "unexpected": 1})
        r = score_candidate(p, {"chat": 100, "speech": 10, "audio": 10, "visual": 10, "unexpected": 10})
        self.assertGreaterEqual(r.total, 90)
        self.assertEqual(r.priority, "normal")

    def test_two_corroborating_signals_reach_high(self):
        r = score_candidate(DetectionProfile(), {"chat": 100, "speech": 100})
        self.assertEqual(r.priority, "high")
        self.assertIsNone(r.priority_cap_reason)

    def test_chat_spike_alone_with_others_available_scores_low(self):
        r = score_candidate(DetectionProfile(), {"chat": 100, "speech": 0, "audio": 0,
                                                 "visual": 0, "unexpected": 0})
        self.assertEqual((r.total, r.priority), (25.0, "below_threshold"))


class Snapshot(unittest.TestCase):
    def test_snapshot_is_isolated_from_later_changes(self):
        p = DetectionProfile(weights=dict(DEFAULT_WEIGHTS))
        r = score_candidate(p, ALL)
        p.weights["chat"] = 0.0           # user edits sliders afterwards
        self.assertEqual(r.snapshot["raw_weights"]["chat"], 25.0)
        self.assertAlmostEqual(r.snapshot["effective_weights"]["chat"], 0.25)
        self.assertEqual(r.snapshot["candidate_threshold"], 75.0)
        self.assertEqual(r.snapshot["available_signals"], sorted(SIGNALS))


if __name__ == "__main__":
    unittest.main()
