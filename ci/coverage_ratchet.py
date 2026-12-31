#!/usr/bin/env python3
"""Fail only when a measure falls below the best this repository has recorded.

The coverage gate is a ratchet: the repository holds the best number it has
already recorded, and the bar only rises. It is not a threshold somebody
picked.

Irvan, 31 December 2026: "with the incomplete coverage making failures too
noisy, i am beginning to think we should rachet them", and then "yeah yeah
let's rachet them and let's see how many red we will still have". That
reverses the 27 December rule that the gate goes on at 100 and stays red until
it is covered: a check that is permanently red teaches everyone to ignore red.
100 stays a goal on the coverage page and in the roadmap, not a failing gate.

Three runners measure this repository, and each reports the measures it has:
jacoco its instructions, branches, methods and lines; llvm-cov its lines,
functions and branches; istanbul all four. Each is held to the best that slice
has ever recorded in coverage-history.json, so no run is held to a bar the
repository has not already reached. A slice with no history records nothing
here and passes: there is nothing to fall below yet.

Exit codes: 0 every measure at or above its floor, 1 a measure fell below it,
2 no usable report.
"""

import argparse
import json
import sys
import xml.etree.ElementTree as ET

# Each format's own counter names, mapped onto the four measures a floor is kept for.
MEASURES = ("statements", "branches", "functions", "lines")

JACOCO = {"INSTRUCTION": "statements", "BRANCH": "branches", "METHOD": "functions", "LINE": "lines"}
LLVM = {"lines": "lines", "functions": "functions", "branches": "branches"}
ISTANBUL = {name: name for name in MEASURES}


def totals_jacoco(path):
    root = ET.parse(path).getroot()
    out = {}
    for counter in root.findall("counter"):
        name = JACOCO.get(counter.get("type"))
        if name:
            covered = int(counter.get("covered"))
            total = int(counter.get("missed")) + covered
            if total:
                out[name] = 100.0 * covered / total
    return out


def totals_llvm_cov(path):
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    data = document.get("data") or []
    if not data:
        return {}
    totals = data[0].get("totals", {})
    out = {}
    for source, name in LLVM.items():
        covered = int(totals.get(source, {}).get("covered", 0))
        count = int(totals.get(source, {}).get("count", 0))
        if count:
            out[name] = 100.0 * covered / count
    return out


def totals_istanbul(path):
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    total = document.get("total", {})
    out = {}
    for name in ISTANBUL:
        covered = int(total.get(name, {}).get("covered", 0))
        count = int(total.get(name, {}).get("total", 0))
        if count:
            out[name] = 100.0 * covered / count
    return out


LOADERS = {"jacoco": totals_jacoco, "llvm-cov": totals_llvm_cov, "istanbul": totals_istanbul}


def floors(history, slice_name):
    """The best each measure has ever recorded for this slice, across every point."""
    with open(history, encoding="utf-8") as handle:
        document = json.load(handle)
    best = {}
    for point in document.get("points", []):
        # A point that carries slices keeps its own figures for the whole repository, not for
        # any one slice: holding the jacoco slice to the combined total would fail every run.
        slices = point.get("slices") or []
        matching = [entry for entry in slices if entry.get("slice") == slice_name]
        candidates = matching if matching else ([point] if not slices else [])
        for entry in candidates:
            for measure in MEASURES:
                value = entry.get(measure)
                if isinstance(value, (int, float)):
                    if measure not in best or value > best[measure]:
                        best[measure] = float(value)
    return best


def main(argv=None):
    ap = argparse.ArgumentParser(description="fail only below the best this repository recorded")
    ap.add_argument("--format", required=True, choices=sorted(LOADERS))
    ap.add_argument("--report", required=True)
    ap.add_argument("--history", default="coverage-history.json")
    ap.add_argument("--slice", default=None, help="the slice this report measures (default: the format)")
    args = ap.parse_args(argv)

    try:
        current = LOADERS[args.format](args.report)
    except (OSError, ValueError, ET.ParseError) as exc:
        print("coverage ratchet: no usable report (%s)" % exc, file=sys.stderr)
        return 2
    if not current:
        print("coverage ratchet: the report carried no figures", file=sys.stderr)
        return 2

    slice_name = args.slice or args.format
    try:
        best = floors(args.history, slice_name)
    except (OSError, ValueError) as exc:
        print("coverage ratchet: no readable history (%s), so nothing can be held" % exc, file=sys.stderr)
        return 2

    print("coverage ratchet: %s, held to the best this slice has recorded" % slice_name)
    short = []
    for measure in MEASURES:
        if measure not in current:
            continue
        floor = best.get(measure)
        if floor is None:
            print("  %-11s %6.2f%%   no floor recorded yet" % (measure, current[measure]))
            continue
        # Compared at the precision the page records and prints: two decimals. The report's
        # percentage is a full-precision float, so a difference in the third decimal prints as a
        # tie - and a line that says BELOW while printing the same figure as its floor is
        # unreadable whichever way the comparison is technically right. A drop the page can show
        # still fails; that is the whole point of the ratchet (main, 1 January 2027).
        shown = round(current[measure], 2)
        floor_shown = round(floor, 2)
        state = "at or above" if shown >= floor_shown else "BELOW"
        print("  %-11s %6.2f%%   floor %6.2f%%   %s" % (measure, shown, floor_shown, state))
        if state == "BELOW":
            short.append((measure, shown, floor_shown))
    if short:
        print()
        print("coverage ratchet: FAILED - %d of %d measures fell below the best this repository has recorded"
              % (len(short), len(current)))
        return 1
    print()
    print("coverage ratchet: every measure is at or above its floor")
    return 0


if __name__ == "__main__":
    sys.exit(main())
