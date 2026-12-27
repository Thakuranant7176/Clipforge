import json
import re
import unittest

from clipforge_ref import ass_karaoke as ak

S = ak.CaptionStyle()
BRO = [ak.Word("Bro,", 0.50, 0.80), ak.Word("what", 0.85, 1.10),
       ak.Word("just", 1.10, 1.35), ak.Word("happened?", 1.40, 2.00)]


def highlighted_words(text):
    """Words wrapped in a highlight block, in order of appearance."""
    return re.findall(r"\{\\c&H4DD8FF&[^}]*\}([^{]*)\{\\r\}", text)


class Colours(unittest.TestCase):
    def test_bgr_conversion(self):
        self.assertEqual(ak.ass_inline_color("#FFD84D"), "&H4DD8FF&")
        self.assertEqual(ak.ass_style_color("#FFD84D"), "&H004DD8FF")
        self.assertEqual(ak.ass_style_color("#FFFFFF"), "&H00FFFFFF")
        with self.assertRaises(ValueError):
            ak.ass_inline_color("yellow")


class ActiveWord(unittest.TestCase):
    def setUp(self):
        self.ev = ak.build_events(BRO, S)

    def test_one_event_per_word_with_exactly_one_highlight(self):
        self.assertEqual(len(self.ev), 4)
        expect = ["BRO,", "WHAT", "JUST", "HAPPENED?"]
        for (s, e, text, active, pi), want in zip(self.ev, expect):
            self.assertEqual(highlighted_words(text), [want])
            self.assertEqual(text.count("\\c&H4DD8FF&"), 1)

    def test_highlight_advances_in_order(self):
        self.assertEqual([a for *_x, a, _p in [(e[0], e[1], e[2], e[3], e[4]) for e in self.ev]],
                         [0, 1, 2, 3])

    def test_events_contiguous_without_overlap_or_flicker(self):
        for a, b in zip(self.ev, self.ev[1:]):
            self.assertEqual(a[1], b[0], "hand-over must be gapless")
            self.assertLess(a[0], a[1])
        self.assertEqual(self.ev[0][0], 50)
        self.assertEqual(self.ev[-1][1], 220)    # last word end 2.00 + tail 0.20

    def test_two_lines_max_and_line_width(self):
        text = self.ev[0][2]
        self.assertLessEqual(text.count("\\N") + 1, S.max_lines)

    def test_long_silence_keeps_page_without_highlight(self):
        words = [ak.Word("one", 0.0, 0.3), ak.Word("two", 0.7, 1.0)]   # gap 0.4 > hold_gap
        ev = ak.build_events(words, S)
        self.assertEqual([e[3] for e in ev], [0, None, 1])
        self.assertEqual(highlighted_words(ev[1][2]), [])
        self.assertEqual((ev[0][1], ev[1][0], ev[1][1], ev[2][0]), (30, 30, 70, 70))

    def test_base_and_highlight_styles_in_header(self):
        ass = ak.to_ass(BRO, S)
        self.assertIn("PlayResX: 1080", ass)
        self.assertIn("PlayResY: 1920", ass)
        self.assertIn("&H00FFFFFF", ass)       # base white
        self.assertEqual(ass.count("Dialogue:"), 4)

    def test_custom_colour_flows_through(self):
        ass = ak.to_ass(BRO, ak.with_overrides(S, highlight_color="#00FF88"))
        self.assertIn("\\c&H88FF00&", ass)
        self.assertNotIn("4DD8FF&", ass.split("[Events]")[1])


class Pagination(unittest.TestCase):
    def test_long_speech_is_split_into_pages_within_limits(self):
        text = "so I was walking down the street and then literally nothing could have prepared me for this".split()
        words = [ak.Word(t, i * 0.3, i * 0.3 + 0.25) for i, t in enumerate(text)]
        pages = ak.paginate(words, S)
        self.assertGreater(len(pages), 1)
        for p in pages:
            lines = ak._wrap(p, S.max_chars_per_line)
            self.assertLessEqual(len(lines), S.max_lines)
            for ln in lines:
                if len(ln) > 1:
                    self.assertLessEqual(len(" ".join(p[i].text for i in ln)), S.max_chars_per_line)
        self.assertEqual(sum(len(p) for p in pages), len(words))

    def test_silence_and_sentence_end_start_new_pages(self):
        w = [ak.Word("a", 0, .2), ak.Word("b", 5, 5.2)]
        self.assertEqual(len(ak.paginate(w, S)), 2)
        # sentence end only splits once the page has >= 3 words
        w = [ak.Word("so", 0, .2), ak.Word("I", .3, .4), ak.Word("guess.", .5, .7),
             ak.Word("then", .8, .9), ak.Word("more", 1.0, 1.2)]
        self.assertEqual([len(p) for p in ak.paginate(w, S)], [3, 2])


class Robustness(unittest.TestCase):
    def test_braces_backslashes_and_blanks_are_neutralised(self):
        words = [ak.Word("{\\fs200}evil", 0, .3), ak.Word("  ", .3, .4), ak.Word("ok", .4, .6)]
        ev = ak.build_events(words, S)
        self.assertEqual(len(ev), 2)
        joined = " ".join(e[2] for e in ev)
        self.assertNotIn("fs200", joined)

    def test_non_monotonic_asr_output_is_repaired(self):
        words = [ak.Word("a", 1.0, 1.2), ak.Word("b", 0.9, 0.95), ak.Word("c", 1.3, 1.3)]
        clean = ak.sanitize_words(words)
        starts = [w.start for w in clean]
        self.assertEqual(starts, sorted(starts))
        self.assertTrue(all(w.end > w.start for w in clean))
        ev = ak.build_events(words, S)
        for a, b in zip(ev, ev[1:]):
            self.assertLessEqual(a[1], b[0])       # never overlapping
            self.assertLess(a[0], a[1])

    def test_rebase_to_clip(self):
        words = [ak.Word("before", 1, 2), ak.Word("in", 10.5, 11), ak.Word("edge", 14.5, 16),
                 ak.Word("after", 20, 21)]
        r = ak.rebase_words(words, 10.0, 15.0)
        self.assertEqual([(w.text, w.start, w.end) for w in r], [("in", 0.5, 1.0), ("edge", 4.5, 5.0)])

    def test_uppercase_toggle(self):
        up = ak.to_ass(BRO, S)
        lo = ak.to_ass(BRO, ak.with_overrides(S, uppercase=False))
        self.assertIn("HAPPENED?", up)
        self.assertIn("happened?", lo)


class Invariants(unittest.TestCase):
    def test_random_asr_output_never_overlaps_or_has_empty_events(self):
        import random
        rng = random.Random(1234)
        for _ in range(300):
            t, words = 0.0, []
            for i in range(rng.randint(1, 40)):
                t += rng.choice([-0.1, 0.0, 0.01, 0.05, 0.3, 1.5])       # glitchy: negatives, ties
                dur = rng.choice([0.0, 0.02, 0.2, 0.6])
                txt = rng.choice(["hi", "bro,", "what.", "x", "supercalifragilistic", "{b}", "ok?"])
                words.append(ak.Word(txt, max(t, 0.0), max(t, 0.0) + dur))
            ev = ak.build_events(words, S)
            for s_, e_, text, active, _p in ev:
                self.assertLess(s_, e_)
                self.assertLessEqual(text.count("\\c&H4DD8FF&"), 1)
                self.assertEqual(active is None, text.count("\\c&H4DD8FF&") == 0)
            for a, b in zip(ev, ev[1:]):
                self.assertLessEqual(a[1], b[0], f"overlap {a[:2]} vs {b[:2]}")


class Exports(unittest.TestCase):
    def test_srt_format(self):
        srt = ak.to_srt(BRO, S)
        self.assertTrue(srt.startswith("1\n00:00:00,500 --> 00:00:02,200\n"))
        self.assertIn("BRO, WHAT JUST\nHAPPENED?", srt)

    def test_word_timing_json_roundtrip(self):
        d = json.loads(ak.to_word_timing_json(BRO, source="synthetic"))
        self.assertEqual(d["timing_source"], "synthetic")
        self.assertEqual([w["text"] for w in d["words"]], ["Bro,", "what", "just", "happened?"])
        self.assertEqual(d["words"][3]["end"], 2.0)


if __name__ == "__main__":
    unittest.main()
