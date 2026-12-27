import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from make_golden import GOLDEN, build  # noqa: E402


class Golden(unittest.TestCase):
    def test_committed_vectors_match_reference_code(self):
        for name, text in build().items():
            on_disk = (GOLDEN / name).read_text(encoding="utf-8")
            self.assertEqual(on_disk, text, f"{name} drifted; re-run make_golden.py deliberately")


if __name__ == "__main__":
    unittest.main()
