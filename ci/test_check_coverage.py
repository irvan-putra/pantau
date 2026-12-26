#!/usr/bin/env python3
"""Tests for ci/check-coverage.py.

The gate decides whether every other check is enough, so it is tested before the
builds run in CI: a gate that silently passes is worse than no gate. Each test
writes a report in one of the three formats and asserts on the exit code and on
the words the failure uses.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-coverage.py")

JACOCO_COUNTERS = ("INSTRUCTION", "BRANCH", "LINE", "COMPLEXITY", "METHOD", "CLASS")


def jacoco_report(classes):
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<report name="pantau">']
    for class_name, counters in classes.items():
        package = class_name.rsplit("/", 1)[0]
        lines.append('  <package name="%s">' % package)
        lines.append('    <class name="%s" sourcefilename="X.kt">' % class_name)
        for name in JACOCO_COUNTERS:
            missed, covered = counters.get(name, (0, 0))
            lines.append(
                '      <counter type="%s" missed="%d" covered="%d"/>' % (name, missed, covered)
            )
        lines.append("    </class>")
        lines.append("  </package>")
    for name in JACOCO_COUNTERS:
        missed = sum(c.get(name, (0, 0))[0] for c in classes.values())
        covered = sum(c.get(name, (0, 0))[1] for c in classes.values())
        lines.append('  <counter type="%s" missed="%d" covered="%d"/>' % (name, missed, covered))
    lines.append("</report>")
    return "\n".join(lines) + "\n"


def jacoco_counters(value, short_measure=None, missed=0):
    counters = {name: (0, value) for name in JACOCO_COUNTERS}
    if short_measure:
        counters[short_measure] = (missed, value)
    return counters


def llvm_report(files, totals):
    def block(covered, count):
        return {"count": count, "covered": covered, "percent": 100.0 * covered / count if count else 0.0}

    return json.dumps(
        {
            "type": "llvm.coverage.json.export",
            "version": "2.0.1",
            "data": [
                {
                    "totals": {name: block(*totals[name]) for name in totals},
                    "files": [
                        {"filename": name, "summary": {m: block(*values[m]) for m in values}}
                        for name, values in files.items()
                    ],
                }
            ],
        }
    )


def istanbul_report(files, total):
    def block(covered, count):
        return {"total": count, "covered": covered, "skipped": 0,
                "pct": 100.0 * covered / count if count else 100.0}

    document = {"total": {name: block(*total[name]) for name in total}}
    for name, values in files.items():
        document[name] = {m: block(*values[m]) for m in values}
    return json.dumps(document)


def run(tmp, fmt, text):
    path = os.path.join(tmp, "report")
    if text is not None:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    return subprocess.run(
        [sys.executable, GATE, "--format", fmt, "--report", path],
        capture_output=True,
        text=True,
    )


class JacocoTest(unittest.TestCase):
    def test_all_at_100_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run(tmp, "jacoco", jacoco_report({"com/vanipy/pantau/ServerPort": jacoco_counters(20)}))
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("PASSED", result.stdout)

    def test_short_counter_names_measure_and_class(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run(
                tmp,
                "jacoco",
                jacoco_report({"com/vanipy/pantau/ServerPort": jacoco_counters(10, "BRANCH", 2)}),
            )
            self.assertEqual(1, result.returncode, result.stdout + result.stderr)
            self.assertIn("branch", result.stdout)
            self.assertIn("10 of 12", result.stdout)
            self.assertIn("com/vanipy/pantau/ServerPort", result.stdout)


class LlvmCovTest(unittest.TestCase):
    def test_all_at_100_passes(self):
        totals = {m: (10, 10) for m in ("lines", "functions", "regions", "branches")}
        files = {"pantau-server/src/main.rs": {m: (10, 10) for m in totals}}
        with tempfile.TemporaryDirectory() as tmp:
            result = run(tmp, "llvm-cov", llvm_report(files, totals))
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_short_measure_names_file(self):
        totals = {m: (10, 10) for m in ("lines", "functions", "regions", "branches")}
        totals["branches"] = (4, 10)
        files = {
            "pantau-server/src/main.rs": {
                "lines": (10, 10),
                "functions": (10, 10),
                "regions": (10, 10),
                "branches": (4, 10),
            }
        }
        with tempfile.TemporaryDirectory() as tmp:
            result = run(tmp, "llvm-cov", llvm_report(files, totals))
            self.assertEqual(1, result.returncode, result.stdout + result.stderr)
            self.assertIn("branches", result.stdout)
            self.assertIn("4 of 10", result.stdout)
            self.assertIn("pantau-server/src/main.rs", result.stdout)


class IstanbulTest(unittest.TestCase):
    def test_all_at_100_passes(self):
        total = {m: (10, 10) for m in ("statements", "branches", "functions", "lines")}
        files = {"/src/App.ts": {m: (10, 10) for m in total}}
        with tempfile.TemporaryDirectory() as tmp:
            result = run(tmp, "istanbul", istanbul_report(files, total))
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_short_measure_names_file(self):
        total = {m: (10, 10) for m in ("statements", "branches", "functions", "lines")}
        total["functions"] = (3, 10)
        files = {
            "/src/App.ts": {
                "statements": (10, 10),
                "branches": (10, 10),
                "functions": (3, 10),
                "lines": (10, 10),
            }
        }
        with tempfile.TemporaryDirectory() as tmp:
            result = run(tmp, "istanbul", istanbul_report(files, total))
            self.assertEqual(1, result.returncode, result.stdout + result.stderr)
            self.assertIn("functions", result.stdout)
            self.assertIn("/src/App.ts", result.stdout)


class FailureTest(unittest.TestCase):
    def test_missing_report_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            for fmt in ("jacoco", "llvm-cov", "istanbul"):
                with self.subTest(fmt=fmt):
                    result = run(tmp, fmt, None)
                    self.assertEqual(2, result.returncode)
                    self.assertIn("no %s report at" % fmt, result.stderr)
                    self.assertIn("failed gate, not a pass", result.stderr)

    def test_unreadable_report_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run(tmp, "istanbul", "not json")
            self.assertEqual(2, result.returncode)
            self.assertIn("not a readable istanbul report", result.stderr)

    def test_empty_report_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run(tmp, "jacoco", jacoco_report({}))
            self.assertEqual(1, result.returncode)
            self.assertIn("holds no measured files", result.stderr)


if __name__ == "__main__":
    unittest.main()
