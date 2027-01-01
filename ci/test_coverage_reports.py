"""The one reader per report format: what it reads, and the two forms istanbul hands over."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coverage_reports as reports

JACOCO = """<report name="t">
  <counter type="INSTRUCTION" missed="2" covered="18"/>
  <counter type="BRANCH" missed="0" covered="4"/>
  <counter type="METHOD" missed="0" covered="3"/>
  <counter type="LINE" missed="1" covered="9"/>
</report>"""

SUMMARY = {"total": {"statements": {"covered": 12275, "total": 16447},
                     "branches": {"covered": 2896, "total": 4996},
                     "functions": {"covered": 1374, "total": 2716},
                     "lines": {"covered": 9309, "total": 11971}}}


class Readers(unittest.TestCase):
    def test_jacoco_counts_come_out_as_counts(self):
        self.assertEqual(reports.jacoco_text(JACOCO),
                         {"statements": (18, 20), "branches": (4, 4),
                          "functions": (3, 3), "lines": (9, 10)})

    def test_the_summary_form_is_read_from_its_total_block(self):
        counts = reports.istanbul(SUMMARY)
        self.assertEqual(counts["statements"], (12275, 16447))
        self.assertEqual(counts["lines"], (9309, 11971))

    def test_the_map_form_is_read_when_there_is_no_total_block(self):
        document = {"a.js": {"statementMap": {"0": {"start": {"line": 1}},
                                              "1": {"start": {"line": 2}}},
                             "s": {"0": 1, "1": 0},
                             "b": {"0": [1, 0]},
                             "f": {"0": 3}}}
        counts = reports.istanbul(document)
        self.assertEqual(counts["statements"], (1, 2))
        self.assertEqual(counts["lines"], (1, 2))
        self.assertEqual(counts["branches"], (1, 2))
        self.assertEqual(counts["functions"], (1, 1))

    def test_a_report_with_no_counter_of_its_own_is_not_read(self):
        self.assertEqual(reports.llvm_cov({"data": [{"totals": {}}]}), {})


if __name__ == "__main__":
    unittest.main()
