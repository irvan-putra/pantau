#!/usr/bin/env python3
"""Fail unless every measure of every measured file is at 100.

Three runners measure this repository and each one reports its own measures, so
each is gated on what it can actually report rather than on a number invented to
make them look alike:

  jacoco    the Kotlin app: instructions, branches, lines, complexity, methods,
            classes
  llvm-cov  the Rust server: lines, functions, regions, branches
  istanbul  the web UI: statements, branches, functions, lines

Every file and every total is gated, and a failure names the measure, the file
and the count. A report that is missing, empty or unreadable is a failed gate,
not a pass.

Exit codes: 0 every figure at 100, 1 a figure is short, 2 no usable report.
"""

import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET

JACOCO_COUNTERS = ("INSTRUCTION", "BRANCH", "LINE", "COMPLEXITY", "METHOD", "CLASS")
LLVM_MEASURES = ("lines", "functions", "regions", "branches")
ISTANBUL_MEASURES = ("statements", "branches", "functions", "lines")

MEASURES = {
    "jacoco": JACOCO_COUNTERS,
    "llvm-cov": LLVM_MEASURES,
    "istanbul": ISTANBUL_MEASURES,
}


def load_jacoco(path):
    root = ET.parse(path).getroot()
    entries = {}
    for package in root.findall("package"):
        for cls in package.findall("class"):
            entries[cls.get("name")] = {
                counter.get("type"): (
                    int(counter.get("covered")),
                    int(counter.get("missed")) + int(counter.get("covered")),
                )
                for counter in cls.findall("counter")
            }
    totals = {
        counter.get("type"): (
            int(counter.get("covered")),
            int(counter.get("missed")) + int(counter.get("covered")),
        )
        for counter in root.findall("counter")
    }
    return entries, totals


def load_llvm_cov(path):
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    data = document.get("data") or []
    if not data:
        return {}, {}
    entries = {}
    for item in data[0].get("files", []):
        summary = item.get("summary", {})
        entries[item.get("filename", "?")] = {
            name: (int(summary.get(name, {}).get("covered", 0)), int(summary.get(name, {}).get("count", 0)))
            for name in LLVM_MEASURES
        }
    totals = {
        name: (
            int(data[0].get("totals", {}).get(name, {}).get("covered", 0)),
            int(data[0].get("totals", {}).get(name, {}).get("count", 0)),
        )
        for name in LLVM_MEASURES
    }
    return entries, totals


def load_istanbul(path):
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    entries = {}
    for name, summary in document.items():
        if name == "total":
            continue
        entries[name] = {
            measure: (
                int(summary.get(measure, {}).get("covered", 0)),
                int(summary.get(measure, {}).get("total", 0)),
            )
            for measure in ISTANBUL_MEASURES
        }
    totals = {
        measure: (
            int(document.get("total", {}).get(measure, {}).get("covered", 0)),
            int(document.get("total", {}).get(measure, {}).get("total", 0)),
        )
        for measure in ISTANBUL_MEASURES
    }
    return entries, totals


LOADERS = {"jacoco": load_jacoco, "llvm-cov": load_llvm_cov, "istanbul": load_istanbul}


def percent(covered, total):
    if total == 0:
        return "   -  "
    return "%6.2f%%" % (100.0 * covered / total)


def print_figure(title, totals, measures):
    print(title)
    for name in measures:
        covered, total = totals.get(name, (0, 0))
        print(
            "  %-11s %9d/%-9d %s"
            % (name.lower(), covered, total, percent(covered, total))
        )
    print()


def load_uncollected(path):
    """The files the report cannot carry at all, each with its reason and its proof.

    A file that cannot be collected is not a file at zero: its coverage is unknown, and
    counting it as a short figure says a test is missing when the measurement itself
    failed. Four SFCs in the web UI are in that state (pantau #10): istanbul cannot parse
    them, so they never reach the report. The entry names the reason and quotes the error,
    and an entry whose file does start being measured is stale and fails, so this cannot
    quietly excuse a file that got fixed.
    """
    if not path:
        return {}
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    entries = {}
    for entry in document.get("uncollected", []):
        name = entry.get("file") or ""
        if not name or not entry.get("reason") or not entry.get("proof"):
            raise ValueError("every uncollected entry needs file, reason and proof")
        entries[name] = entry
    return entries


def gate(fmt, report_path, max_short, uncollected_path=None, report_only=False):
    if not os.path.exists(report_path):
        print("coverage gate: no %s report at %s" % (fmt, report_path), file=sys.stderr)
        print(
            "coverage gate: the tests did not run, so nothing was measured. A "
            "missing report is a failed gate, not a pass.",
            file=sys.stderr,
        )
        return 2

    try:
        entries, totals = LOADERS[fmt](report_path)
    except (ET.ParseError, json.JSONDecodeError, ValueError) as error:
        print(
            "coverage gate: %s is not a readable %s report: %s"
            % (report_path, fmt, error),
            file=sys.stderr,
        )
        return 2

    if not entries:
        print("coverage gate: %s holds no measured files" % report_path, file=sys.stderr)
        print(
            "coverage gate: an empty report is a failed gate, not a pass.",
            file=sys.stderr,
        )
        return 1

    measures = MEASURES[fmt]
    short = []
    for name in sorted(entries):
        for measure in measures:
            covered, total = entries[name].get(measure, (0, 0))
            if total and covered < total:
                short.append((name, measure, covered, total))

    uncollected = load_uncollected(uncollected_path)
    stale = []
    for name in sorted(uncollected):
        measured = [key for key in entries if key.endswith("/" + name) or key == name]
        # A file that could not be collected is in the report at 0 of n, so a total
        # says nothing. What says it is being measured now is any covered count.
        if any(entries[key].get(m, (0, 0))[0] for key in measured for m in measures):
            stale.append(name)
            continue
        short = [s for s in short if not (s[0].endswith("/" + name) or s[0] == name)]

    print("coverage gate: %s, every measure at 100\n" % fmt)
    print_figure("measured files (%d)" % len(entries), totals, measures)
    for name in sorted(uncollected):
        entry = uncollected[name]
        print("not collected: %s - %s" % (name, entry["reason"]))
        print("  proof: %s" % entry["proof"])
    if uncollected:
        print()
    if stale:
        print(
            "coverage gate: FAILED - %d uncollected entr%s now carr%s coverage, so the "
            "entr%s stale: %s"
            % (
                len(stale),
                "y" if len(stale) == 1 else "ies",
                "ies" if len(stale) == 1 else "y",
                "y is" if len(stale) == 1 else "ies are",
                ", ".join(stale),
            )
        )
        return 1

    if not short:
        print("coverage gate: PASSED - every file is at 100 on every measure")
        return 0

    print(
        "short: %d figure%s across %d file%s"
        % (
            len(short),
            "" if len(short) == 1 else "s",
            len({s[0] for s in short}),
            "" if len({s[0] for s in short}) == 1 else "s",
        )
    )
    for name, measure, covered, total in short[:max_short]:
        print("  %-11s %d of %d   %s" % (measure.lower(), covered, total, name))
    if len(short) > max_short:
        print("  ... and %d more" % (len(short) - max_short))
    print()
    if report_only:
        # The 100 goal, printed and not failed. The gate itself is the ratchet in
        # the ratchet (fetched from patuh at RATCHET_REF); this step exists so the number stays visible and so a
        # missing report and a stale uncollected entry still fail, which the ratchet does
        # not check. A step that always passes would be decoration, so this one keeps the
        # two failures it can still raise above.
        print(
            "coverage goal: %d figure%s short of 100, printed and not failed"
            % (len(short), "" if len(short) == 1 else "s")
        )
        return 0
    print(
        "coverage gate: FAILED - %d figure%s short; every one of them has to reach "
        "100 before this gate is green" % (len(short), "" if len(short) == 1 else "s")
    )
    return 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--format", required=True, choices=sorted(LOADERS), help="which runner wrote the report"
    )
    parser.add_argument("--report", required=True, help="path to the report file")
    parser.add_argument(
        "--max-short",
        type=int,
        default=60,
        help="how many short figures to list (default: 60)",
    )
    parser.add_argument(
        "--uncollected",
        default=None,
        help="JSON file naming the files the report cannot carry, with reason and proof",
    )
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="print the 100 goal without failing on it; a missing report and a stale "
             "uncollected entry still fail",
    )
    args = parser.parse_args(argv)
    return gate(args.format, args.report, args.max_short, args.uncollected, args.report_only)


if __name__ == "__main__":
    sys.exit(main())
