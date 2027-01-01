import json, os, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coverage_point as cpt

COVERAGE_JSON = {
    "meta": {"format": 3},
    "files": {"tools/x.py": {"summary": {"covered_lines": 9, "num_statements": 10}}},
    "totals": {"covered_lines": 389, "num_statements": 400, "num_branches": 20,
               "covered_branches": 18, "num_partial_branches": 1,
               "percent_covered": 97.25},
}

class CoverageJson(unittest.TestCase):
    def test_totals(self):
        c = cpt.parse_coverage_json(COVERAGE_JSON)
        self.assertEqual(c["statements_covered"], 389)
        self.assertEqual(c["statements_total"], 400)
        self.assertEqual(c["statements"], 97.25)
        self.assertEqual(c["lines"], 97.25)
        self.assertEqual(c["lines_total"], 400)
        self.assertEqual(c["branches"], 90.0)
        self.assertEqual(c["branches_covered"], 18)
        self.assertEqual(c["branches_total"], 20)
        self.assertIsNone(c["functions"])

    def test_no_branches_means_no_figure(self):
        doc = {"totals": {"covered_lines": 5, "num_statements": 5, "num_branches": 0,
                          "covered_branches": 0}}
        c = cpt.parse_coverage_json(doc)
        self.assertEqual(c["lines"], 100.0)
        self.assertIsNone(c.get("branches"))

    def test_empty_document_records_nothing(self):
        c = cpt.parse_coverage_json({})
        self.assertTrue(all(v is None for v in c.values()))

    def test_partial_totals_are_ignored(self):
        c = cpt.parse_coverage_json({"totals": {"num_statements": 10}})
        self.assertIsNone(c.get("lines"))
        self.assertIsNone(c.get("statements_covered"))

class OtherFormats(unittest.TestCase):
    def test_jacoco_counters(self):
        xml = ('<report><counter type="LINE" missed="1" covered="9"/>'
               '<counter type="BRANCH" missed="0" covered="4"/>'
               '<counter type="INSTRUCTION" missed="2" covered="18"/>'
               '<counter type="METHOD" missed="0" covered="3"/></report>')
        c = cpt.parse_jacoco(xml)
        self.assertEqual((c["lines"], c["lines_covered"], c["lines_total"]), (90.0, 9, 10))
        self.assertEqual(c["branches"], 100.0)
        self.assertEqual(c["functions"], 100.0)

    def test_lcov(self):
        text = "TN:\nSF:a.js\nLF:10\nLH:8\nBRF:4\nBRH:2\nFNF:2\nFNH:1\nend_of_record\n"
        c = cpt.parse_lcov(text)
        self.assertEqual((c["lines"], c["branches"], c["functions"]), (80.0, 50.0, 50.0))

    def test_istanbul_summary(self):
        doc = {"total": {"lines": {"covered": 5, "total": 10},
                         "statements": {"covered": 5, "total": 10},
                         "branches": {"covered": 1, "total": 2},
                         "functions": {"covered": 2, "total": 2}}}
        c = cpt.parse_istanbul(doc)
        self.assertEqual((c["lines"], c["branches"], c["functions"]), (50.0, 50.0, 100.0))

class History(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.history = os.path.join(self.dir, "coverage-history.json")

    def test_one_point_per_run(self):
        doc = cpt.load(self.history)
        point = {"run_id": "1", "run_at": "2026-12-26T00:00:00Z", "lines": 100.0}
        added, why = cpt.append(doc, dict(point))
        self.assertTrue(added, why)
        added, why = cpt.append(doc, dict(point))
        self.assertFalse(added)
        self.assertIn("run", why)
        self.assertEqual(len(doc["points"]), 1)

    def test_a_second_run_that_measured_the_same_tree_writes_nothing(self):
        # The loop this guards against: a record commit starts the next run, whose new run id
        # made a new point, whose commit started another run. A run id alone no longer buys a
        # point when the tree and the figures are the ones already recorded.
        doc = cpt.load(self.history)
        first = {"run_id": "1", "run_at": "2026-12-26T00:00:00Z", "lines": 100.0,
                 "commit": "c1", "tree": "t1"}
        added, why = cpt.append(doc, dict(first))
        self.assertTrue(added, why)
        added, why = cpt.append(doc, dict(first, run_id="2", run_at="2026-12-26T01:00:00Z"))
        self.assertFalse(added)
        self.assertIn("figures", why)
        self.assertEqual(len(doc["points"]), 1)

    def test_a_different_tree_with_the_same_figures_is_recorded(self):
        doc = cpt.load(self.history)
        first = {"run_id": "1", "run_at": "2026-12-26T00:00:00Z", "lines": 100.0,
                 "commit": "c1", "tree": "t1"}
        cpt.append(doc, dict(first))
        added, why = cpt.append(doc, dict(first, run_id="2", tree="t2"))
        self.assertTrue(added, why)
        self.assertEqual(len(doc["points"]), 2)

    def test_points_are_ordered_by_time(self):
        doc = cpt.load(self.history)
        cpt.append(doc, {"run_id": "b", "run_at": "2026-12-26T02:00:00Z"})
        cpt.append(doc, {"run_id": "a", "run_at": "2026-12-26T01:00:00Z"})
        self.assertEqual([p["run_id"] for p in doc["points"]], ["a", "b"])

    def test_main_records_and_is_idempotent(self):
        report = os.path.join(self.dir, "coverage.json")
        json.dump(COVERAGE_JSON, open(report, "w"))
        # A point must name the source it measured: the ratchet reads a floor only from one that
        # does, so the recorder refuses to write a point without it.
        argv = ["--coverage-json", report, "--history", self.history, "--source-path", "mobile",
                "--commit", "HEAD", "--run-id", "51940000000", "--now", "2026-12-26T12:00:00Z"]
        # The recorder appends the attempt to the run id, so a re-run records its own point. A test
        # that reads GITHUB_RUN_ATTEMPT out of the runner passes on the first attempt and fails on
        # every re-run of the job, which is a test of the runner rather than of the recorder
        # (pantau, 1 January 2027: green at attempt 1, red at attempt 2).
        with mock.patch.dict(os.environ, {"GITHUB_RUN_ATTEMPT": "1"}):
            self.assertEqual(cpt.main(argv), 0)
        self.assertEqual(cpt.main(argv), 0)
        doc = json.load(open(self.history))
        self.assertEqual(len(doc["points"]), 1)
        self.assertEqual(doc["points"][0]["lines"], 97.25)
        self.assertEqual(doc["points"][0]["run_id"], "51940000000")

    def test_main_refuses_without_a_report(self):
        self.assertEqual(cpt.main(["--history", self.history, "--run-id", "1"]), 2)

    def test_main_refuses_without_a_run_id(self):
        report = os.path.join(self.dir, "coverage.json")
        json.dump(COVERAGE_JSON, open(report, "w"))
        old = os.environ.pop("GITHUB_RUN_ID", None)
        try:
            self.assertEqual(cpt.main(["--coverage-json", report, "--history", self.history]), 2)
        finally:
            if old is not None: os.environ["GITHUB_RUN_ID"] = old

    def test_main_refuses_an_empty_report(self):
        report = os.path.join(self.dir, "coverage.json")
        json.dump({"totals": {}}, open(report, "w"))
        self.assertEqual(cpt.main(["--coverage-json", report, "--history", self.history,
                                   "--run-id", "7"]), 1)

if __name__ == "__main__":
    unittest.main()

class MainPaths(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.history = os.path.join(self.dir, "coverage-history.json")

    def test_jacoco_path(self):
        xml = os.path.join(self.dir, "jacoco.xml")
        open(xml, "w").write('<report><counter type="LINE" missed="1" covered="9"/>'
                             '<counter type="CLASS" missed="0" covered="1"/></report>')
        self.assertEqual(cpt.main(["--jacoco", xml, "--history", self.history,
                                   "--run-id", "j1"]), 0)
        self.assertEqual(json.load(open(self.history))["points"][0]["lines"], 90.0)

    def test_lcov_path(self):
        f = os.path.join(self.dir, "lcov.info")
        open(f, "w").write("LF:4\nLH:4\n")
        self.assertEqual(cpt.main(["--lcov", f, "--history", self.history, "--run-id", "l1"]), 0)
        self.assertEqual(json.load(open(self.history))["points"][0]["lines"], 100.0)

    def test_istanbul_path(self):
        f = os.path.join(self.dir, "summary.json")
        json.dump({"total": {"lines": {"covered": 1, "total": 4}}}, open(f, "w"))
        self.assertEqual(cpt.main(["--istanbul", f, "--history", self.history,
                                   "--run-id", "i1"]), 0)
        self.assertEqual(json.load(open(self.history))["points"][0]["lines"], 25.0)

    def test_a_rerun_gets_its_own_point(self):
        report = os.path.join(self.dir, "coverage.json")
        json.dump(COVERAGE_JSON, open(report, "w"))
        os.environ["GITHUB_RUN_ATTEMPT"] = "2"
        try:
            cpt.main(["--coverage-json", report, "--history", self.history, "--run-id", "42"])
        finally:
            os.environ.pop("GITHUB_RUN_ATTEMPT", None)
        self.assertEqual(json.load(open(self.history))["points"][0]["run_id"], "42.2")

    def test_the_script_runs_from_a_shell(self):
        import runpy
        report = os.path.join(self.dir, "coverage.json")
        json.dump(COVERAGE_JSON, open(report, "w"))
        argv = sys.argv
        sys.argv = ["coverage_point.py", "--coverage-json", report,
                    "--history", self.history, "--run-id", "s1"]
        try:
            with self.assertRaises(SystemExit) as caught:
                runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "coverage_point.py"),
                               run_name="__main__")
            self.assertEqual(caught.exception.code, 0)
        finally:
            sys.argv = argv
        self.assertEqual(len(json.load(open(self.history))["points"]), 1)

class TraceFormat(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def write(self, name, body):
        open(os.path.join(self.dir, name), "w").write(body)

    def test_counts_covered_and_missed(self):
        self.write("a.cover", "      3: x = 1\n>>>>>> y = 2\n\n      1: z = 3\n")
        c = cpt.parse_trace(self.dir)
        self.assertEqual((c["lines_covered"], c["lines_total"]), (2, 3))
        # Floored, not rounded: two of three lines is 66.666... and the recorder reports
        # 66.66, so a short count can never read as a higher number than it is (#11).
        self.assertEqual(c["lines"], 66.66)

    def test_ignores_files_that_are_not_cover(self):
        self.write("a.cover", "      1: a\n")
        self.write("notes.txt", ">>>>>> not counted\n")
        c = cpt.parse_trace(self.dir)
        self.assertEqual(c["lines_total"], 1)

    def test_an_empty_directory_records_nothing(self):
        self.assertEqual(cpt.parse_trace(self.dir), {})

    def test_main_records_a_trace(self):
        self.write("a.cover", "      1: a\n>>>>>> b\n")
        history = os.path.join(self.dir, "history.json")
        self.assertEqual(cpt.main(["--trace", self.dir, "--history", history, "--run-id", "t1"]), 0)
        point = json.load(open(history))["points"][0]
        self.assertEqual(point["lines"], 50.0)

GO_PROFILE = """mode: count
tools/a.go:1.1,3.20 2 1
tools/a.go:3.1,5.10 3 0
tools/b.go:10.1,10.30 1 4
"""

class SliceReaders(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def path(self, name, body):
        p = os.path.join(self.dir, name)
        open(p, "w").write(body)
        return p

    def test_every_slice_format_is_readable(self):
        jacoco = self.path("j.xml", '<report><counter type="LINE" missed="0" covered="2"/></report>')
        lcov = self.path("l.info", "LF:2\nLH:2\n")
        go = self.path("go.out", "mode: count\na.go:1.1,2.1 2 1\nnot a block line\n")
        llvm = self.path("l.json", json.dumps({"data": [{"totals": {"lines": {"count": 2, "covered": 2}}}]}))
        summary = self.path("s.json", json.dumps({"total": {"lines": {"covered": 1, "total": 2}}}))
        final = self.path("f.json", json.dumps(IstanbulFinal.DOC))
        cov = self.path("c.json", json.dumps(COVERAGE_JSON))
        trace = os.path.join(self.dir, "trace")
        os.makedirs(trace)
        open(os.path.join(trace, "a.cover"), "w").write("      1: a\n")
        for name, path in (("jacoco", jacoco), ("lcov", lcov), ("go-profile", go),
                           ("llvm-cov", llvm), ("istanbul", summary),
                           ("istanbul-final", final), ("coverage-json", cov), ("trace", trace)):
            counts = cpt._read_slice(name, path)
            self.assertTrue(counts, name)

class SingleFormatMains(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.history = os.path.join(self.dir, "h.json")

    def path(self, name, body):
        p = os.path.join(self.dir, name)
        open(p, "w").write(body)
        return p

    def test_go_profile_path(self):
        p = self.path("go.out", "mode: count\n\n" + "a.go:1.1,2.1 2 1\n")
        self.assertEqual(cpt.main(["--go-profile", p, "--history", self.history,
                                   "--run-id", "g1"]), 0)
        self.assertEqual(json.load(open(self.history))["points"][0]["lines"], 100.0)

    def test_llvm_cov_path(self):
        p = self.path("l.json", json.dumps({"data": [{"totals": {"lines": {"count": 2, "covered": 1}}}]}))
        self.assertEqual(cpt.main(["--llvm-cov", p, "--history", self.history,
                                   "--run-id", "v1"]), 0)
        self.assertEqual(json.load(open(self.history))["points"][0]["lines"], 50.0)

    def test_istanbul_final_path(self):
        p = self.path("f.json", json.dumps(IstanbulFinal.DOC))
        self.assertEqual(cpt.main(["--istanbul-final", p, "--history", self.history,
                                   "--run-id", "f1"]), 0)
        self.assertEqual(json.load(open(self.history))["points"][0]["lines"], 50.0)

class GoProfile(unittest.TestCase):
    def test_lines_expand_over_each_block(self):
        c = cpt.parse_go_profile(GO_PROFILE)
        # lines 1,2,3,4,5 and 10; 1,2,3 and 10 covered, 4 and 5 missed
        self.assertEqual((c["lines_covered"], c["lines_total"]), (4, 6))
        # Floored for the same reason as the trace test: four of six lines is 66.666... (#11).
        self.assertEqual(c["lines"], 66.66)

    def test_statements_come_from_the_blocks(self):
        c = cpt.parse_go_profile(GO_PROFILE)
        self.assertEqual((c["statements_covered"], c["statements_total"]), (3, 6))

    def test_a_line_covered_by_any_block_counts(self):
        c = cpt.parse_go_profile("mode: count\na.go:1.1,3.1 1 0\na.go:2.1,2.9 1 1\n")
        # lines 1..3, and only line 2 was run
        self.assertEqual(c["lines"], 33.33)

    def test_an_empty_profile_records_nothing(self):
        self.assertEqual(cpt.parse_go_profile("mode: count\n"), {})

class LlvmCov(unittest.TestCase):
    def test_totals(self):
        doc = {"data": [{"totals": {"lines": {"count": 10, "covered": 9},
                                    "branches": {"count": 4, "covered": 2},
                                    "functions": {"count": 2, "covered": 2}}}]}
        c = cpt.parse_llvm_cov_json(doc)
        self.assertEqual((c["lines"], c["branches"], c["functions"]), (90.0, 50.0, 100.0))
        self.assertEqual(c["statements"], 90.0)

    def test_no_totals(self):
        self.assertEqual(cpt.parse_llvm_cov_json({"data": []}), {})

class IstanbulFinal(unittest.TestCase):
    DOC = {"a.js": {"s": {"0": 1, "1": 0}, "b": {"0": [1, 0]}, "f": {"0": 1},
                    "statementMap": {"0": {"start": {"line": 1}}, "1": {"start": {"line": 2}}}}}

    def test_counts(self):
        c = cpt.parse_istanbul_final(self.DOC)
        self.assertEqual((c["statements_covered"], c["statements_total"]), (1, 2))
        self.assertEqual((c["branches_covered"], c["branches_total"]), (1, 2))
        self.assertEqual((c["functions_covered"], c["functions_total"]), (1, 1))
        self.assertEqual((c["lines_covered"], c["lines_total"]), (1, 2))

    def test_an_empty_report_records_nothing(self):
        self.assertEqual(cpt.parse_istanbul_final({}), {})

    def test_a_non_object_entry_is_skipped(self):
        c = cpt.parse_istanbul_final({"a.js": "not an object", "b.js": self.DOC["a.js"]})
        self.assertEqual((c["statements_covered"], c["statements_total"]), (1, 2))

class Merge(unittest.TestCase):
    def test_slices_are_summed_and_kept(self):
        a = {"lines": 90.0, "lines_covered": 9, "lines_total": 10}
        b = {"lines": 10.0, "lines_covered": 1, "lines_total": 10}
        merged = cpt.merge_slices([("kotlin", a), ("rust", b)])
        self.assertEqual((merged["lines_covered"], merged["lines_total"]), (10, 20))
        self.assertEqual(merged["lines"], 50.0)
        self.assertEqual([s["slice"] for s in merged["slices"]], ["kotlin", "rust"])

    def test_main_records_one_merged_point(self):
        d = tempfile.mkdtemp()
        jacoco = os.path.join(d, "j.xml")
        open(jacoco, "w").write('<report><counter type="LINE" missed="1" covered="9"/></report>')
        lcov = os.path.join(d, "l.info")
        open(lcov, "w").write("LF:2\nLH:2\n")
        history = os.path.join(d, "h.json")
        self.assertEqual(cpt.main(["--slice", "jacoco=" + jacoco, "--slice", "lcov=" + lcov,
                                   "--history", history, "--run-id", "m1"]), 0)
        point = json.load(open(history))["points"][0]
        self.assertEqual((point["lines_covered"], point["lines_total"]), (11, 12))
        self.assertEqual(len(point["slices"]), 2)

    def test_an_unknown_slice_name_is_refused(self):
        with self.assertRaises(SystemExit):
            cpt._read_slice("nope", "/dev/null")
