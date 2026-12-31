"""The ratchet's own tests: it holds a slice to its recorded best, and to nothing else."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coverage_ratchet as ratchet

JACOCO = """<report name="t">
  <counter type="INSTRUCTION" missed="{miss}" covered="{cov}"/>
  <counter type="BRANCH" missed="0" covered="10"/>
  <counter type="METHOD" missed="0" covered="5"/>
  <counter type="LINE" missed="0" covered="20"/>
</report>"""


class Ratchet(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.history = os.path.join(self.dir, "history.json")
        with open(self.history, "w", encoding="utf-8") as handle:
            json.dump({"points": [
                {"run_id": "1", "slices": [
                    {"slice": "jacoco", "statements": 44.0, "branches": 38.0, "functions": 44.0, "lines": 41.0},
                ], "statements": 62.0, "branches": 53.0, "functions": 72.0, "lines": 78.0},
                {"run_id": "2", "slices": [
                    {"slice": "jacoco", "statements": 50.0, "branches": 38.0, "functions": 44.0, "lines": 41.0},
                ], "statements": 62.0, "branches": 53.0, "functions": 72.0, "lines": 78.0},
            ]}, handle)

    def report(self, cov, miss):
        path = os.path.join(self.dir, "jacoco.xml")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(JACOCO.format(cov=cov, miss=miss))
        return path

    def test_at_the_floor_passes(self):
        self.assertEqual(ratchet.main(["--format", "jacoco", "--report", self.report(5000, 5000),
                                       "--history", self.history, "--slice", "jacoco"]), 0)

    def test_below_the_floor_fails(self):
        self.assertEqual(ratchet.main(["--format", "jacoco", "--report", self.report(4000, 6000),
                                       "--history", self.history, "--slice", "jacoco"]), 1)

    def test_the_floor_is_the_best_ever_recorded_not_the_last(self):
        # 44.0 then 50.0: the last is higher, the best is 50.0, and 46.0 is below it.
        self.assertEqual(ratchet.main(["--format", "jacoco", "--report", self.report(4600, 5400),
                                       "--history", self.history, "--slice", "jacoco"]), 1)

    def test_a_slice_is_held_to_its_own_figures_and_not_the_combined_total(self):
        # The combined total is 62.0 statements; the jacoco slice's own best is 50.0.
        self.assertEqual(ratchet.main(["--format", "jacoco", "--report", self.report(5200, 4800),
                                       "--history", self.history, "--slice", "jacoco"]), 0)

    def test_a_missing_report_is_not_a_pass(self):
        self.assertEqual(ratchet.main(["--format", "jacoco", "--report", os.path.join(self.dir, "no.xml"),
                                       "--history", self.history]), 2)

    def test_a_slice_with_no_history_records_nothing_and_passes(self):
        self.assertEqual(ratchet.main(["--format", "jacoco", "--report", self.report(1000, 9000),
                                       "--history", self.history, "--slice", "never-measured"]), 0)


if __name__ == "__main__":
    unittest.main()
