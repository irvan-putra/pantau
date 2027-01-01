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

The floor is the best each measure has ever recorded, and a run may sit inside the noise the
same tree has already shown: two points at one tree measured the same code, so the widest gap
between them is the measurement's own movement, not a regression. A measure with no same-source
pair gets no tolerance.

The floor never comes down quietly. A point that names no scope or no source is not comparable and
sets no floor, and when the figure it recorded was the best a measure had, the run prints that
figure, the run that recorded it and the day, so nobody has to read this file to learn that the bar
moved. Irvan, 1 January 2027: "treat the silent drop as the defect rather than the numbers".

Exit codes: 0 every measure at or above its floor, 1 a measure fell below it,
2 no usable report.
"""

import argparse
import json
import sys

import coverage_reports as reports
import xml.etree.ElementTree as ET

# Each format's own counter names, mapped onto the four measures a floor is kept for.
MEASURES = ("statements", "branches", "functions", "lines")

JACOCO = {"INSTRUCTION": "statements", "BRANCH": "branches", "METHOD": "functions", "LINE": "lines"}
LLVM = {"lines": "lines", "functions": "functions", "branches": "branches"}
ISTANBUL = {name: name for name in MEASURES}


def totals_jacoco(path):
    """The figures this run is judged on, read by the one jacoco reader in ci/coverage_reports.py."""
    return reports.percentages(reports.jacoco(path))


def totals_llvm_cov(path):
    return reports.percentages(reports.llvm_cov(reports.load(path)))


def totals_istanbul(path):
    return reports.percentages(reports.istanbul(reports.load(path)))


LOADERS = {"jacoco": totals_jacoco, "llvm-cov": totals_llvm_cov, "istanbul": totals_istanbul}


def slice_entries(document, slice_name):
    """Every entry of one slice, with the scope it was recorded in (None if it predates scopes)."""
    entries = []
    for point in document.get("points", []):
        # A point that carries slices keeps its own figures for the whole repository, not for
        # any one slice: holding the jacoco slice to the combined total would fail every run.
        slices = point.get("slices") or []
        matching = [entry for entry in slices if entry.get("slice") == slice_name]
        candidates = matching if matching else ([point] if not slices else [])
        for entry in candidates:
            entries.append((point, entry))
    return entries


def comparable(entries, scope):
    """(usable, other_scopes): the entries this run may be judged against, and the named scopes of
    those it may not.

    A point with no scope is not a refusal. A single-slice repository has one scope, so a point
    recorded before scopes existed belongs to it - refusing it would wipe a floor that was honestly
    recorded and hand the repository a red for having a history. The refusal is for the case the
    guard exists for: a floor recorded in one scope read against a verdict computed in another,
    which is a comparison of two measurements.
    """
    usable, skipped, others = [], [], set()
    for point, entry in entries:
        named = entry.get("scope") or point.get("scope")
        source = entry.get("source") or point.get("source")
        if named and named != scope:
            others.add(named)
        elif not named or not source:
            skipped.append((point, entry))
        elif not any(isinstance(entry.get(m), (int, float)) for m in MEASURES):
            # A slice that recorded no figures is a record of nothing: it cannot set a floor, and a
            # reader has to be told, or the first real point looks like a sudden rise (pantau, 1
            # January 2027 - the webui slice was written as four Nones for weeks).
            skipped.append((point, entry))
        else:
            usable.append((point, entry))
    return usable, skipped, others


def skipped_note(skipped, slice_name):
    """The lines that say which points were left out, and why. A skip that says nothing is the same
    fault as a comparison that says nothing."""
    if not skipped:
        return []
    lines = ["coverage ratchet: %d point(s) of %s name no scope or no source, so they are not "
             "comparable and set no floor:" % (len(skipped), slice_name)]
    for point, entry in skipped[-5:]:
        why = []
        if not (entry.get("scope") or point.get("scope")):
            why.append("no scope")
        if not (entry.get("source") or point.get("source")):
            why.append("no source")
        if not any(isinstance(entry.get(m), (int, float)) for m in MEASURES):
            why.append("no figures")
        lines.append("  run %s %s: %s"
                     % (point.get("run_id"), (point.get("run_at") or "")[:10], " and ".join(why)))
    return lines


def why_skipped(point, entry):
    """Why a point is not comparable, in the words the run prints."""
    why = []
    if not (entry.get("scope") or point.get("scope")):
        why.append("no scope")
    if not (entry.get("source") or point.get("source")):
        why.append("no source")
    if not any(isinstance(entry.get(m), (int, float)) for m in MEASURES):
        why.append("no figures")
    return " and ".join(why)


def dropped_bests(skipped, best):
    """The best figure each measure lost because the point that recorded it is not comparable.

    A floor that comes down because a rule changed which points count is still a floor coming down,
    and the design says it cannot happen quietly. So the run names the figure it no longer holds
    itself to, the run that recorded it, the day, and why it was dropped. Returns one
    (measure, value, point) per measure whose dropped best is above the floor that is left.
    """
    dropped = []
    for measure in MEASURES:
        found = None
        for point, entry in skipped:
            value = entry.get(measure)
            if not isinstance(value, (int, float)):
                continue
            if found is None or value > found[0]:
                found = (float(value), point, entry)
        if found is None:
            continue
        floor = best.get(measure)
        if floor is not None and floor >= found[0]:
            continue
        dropped.append((measure, found[0], found[1], found[2]))
    return dropped


def floors(history, slice_name, scope=None):
    """The best each measure has ever recorded for this slice, in this run's scope."""
    with open(history, encoding="utf-8") as handle:
        document = json.load(handle)
    entries, _skipped, _others = comparable(slice_entries(document, slice_name),
                                           scope or "coverage-gate")
    best = {}
    for _point, entry in entries:
        for measure in MEASURES:
            value = entry.get(measure)
            if isinstance(value, (int, float)) and (measure not in best or value > best[measure]):
                best[measure] = float(value)
    return best


def tolerance_sources(history, slice_name, scope=None):
    """Where each tolerance came from: the widest same-source gap, and the two figures that made it.

    The number is not picked. Two points recorded at the same tree measured the same code, so
    whatever separates them is the measurement's own noise, and the widest such gap is how far a
    run may sit below its floor with nothing having regressed. A measure with no same-source pair
    in the history gets no entry at all, so nothing is excused on a guess.

    The pair travels with the figure so the run can print it: a tolerance nobody can audit is the
    same disease in a quieter form.
    """
    with open(history, encoding="utf-8") as handle:
        document = json.load(handle)
    entries, _skipped, _others = comparable(slice_entries(document, slice_name),
                                           scope or "coverage-gate")
    at_source = {}
    for point, entry in entries:
        source = entry.get("source") or point.get("source")
        if not source:
            continue
        for measure in MEASURES:
            value = entry.get(measure)
            if isinstance(value, (int, float)):
                at_source.setdefault(source, {}).setdefault(measure, []).append(float(value))
    widest = {}
    for source, measures in at_source.items():
        for measure, values in measures.items():
            if len(values) < 2:
                continue
            low, high = min(values), max(values)
            gap = high - low
            if measure not in widest or gap > widest[measure][0]:
                widest[measure] = (gap, source, low, high)
    return widest


def tolerances(history, slice_name):
    """How far each measure may sit below its floor: the widest gap between two points at one tree."""
    return {measure: found[0] for measure, found in tolerance_sources(history, slice_name).items()}


def judge(current, best, noise):
    """One line per measure: the figure, its floor, and what the measurement's own noise allows.

    The floor only rises. A run above it raises it through the history, and a run below it that
    is inside the noise passes without lowering anything. A run further below than the noise can
    explain fails, and the line says by how much.
    """
    rows = []
    short = []
    for measure in MEASURES:
        if measure not in current:
            continue
        shown = round(current[measure], 2)
        floor = best.get(measure)
        if floor is None:
            rows.append((measure, shown, None, "no floor recorded yet"))
            continue
        floor_shown = round(floor, 2)
        allowed = round(noise.get(measure, 0.0), 2)
        shortfall = round(floor_shown - shown, 2)
        if shortfall <= 0:
            state = "at or above"
        elif shortfall <= allowed:
            state = "within the noise of it (%.2f allowed)" % allowed
        else:
            state = "BELOW by %.2f (noise %.2f)" % (shortfall, allowed)
            short.append((measure, shown, floor_shown))
        rows.append((measure, shown, floor_shown, state))
    return rows, short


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
    # The scope of a figure here is the measurement the gate judges: the report a job parsed, held
    # to the floor that slice has recorded. The slice name already separates the languages, so the
    # scope name is the one the points are recorded under, which is what the repository's own tests
    # and history use.
    scope = "coverage-gate"
    try:
        with open(args.history, encoding="utf-8") as handle:
            document = json.load(handle)
    except (OSError, ValueError) as exc:
        print("coverage ratchet: no readable history (%s), so nothing can be held" % exc, file=sys.stderr)
        return 2
    entries, skipped, other_scopes = comparable(slice_entries(document, slice_name), scope)
    if other_scopes:
        print("coverage ratchet: this history records %s in scope %s and this run was judged in "
              "scope %s - a floor and a verdict from two scopes is not a comparison"
              % (slice_name, ", ".join(sorted(other_scopes)), scope), file=sys.stderr)
        return 2
    try:
        best = floors(args.history, slice_name, scope)
        sources = tolerance_sources(args.history, slice_name, scope)
    except (OSError, ValueError) as exc:
        print("coverage ratchet: no readable history (%s), so nothing can be held" % exc, file=sys.stderr)
        return 2
    for line in skipped_note(skipped, slice_name):
        print(line)
    for measure, value, point, entry in dropped_bests(skipped, best):
        floor = best.get(measure)
        left = ("the floor is %.2f without it" % floor if floor is not None
                else "no floor is left for it")
        print("coverage ratchet: %s is not held to %.2f, the best it has ever recorded - run %s on "
              "%s names %s, so it sets no floor; %s"
              % (measure, value, point.get("run_id"),
                 (point.get("run_at") or "a day it did not record")[:10],
                 why_skipped(point, entry), left))

    print("coverage ratchet: %s, held to the best this slice has recorded" % slice_name)
    noise = {measure: found[0] for measure, found in sources.items()}
    print("coverage ratchet: noise, read from two points recorded at one tree:")
    for measure in MEASURES:
        if measure in sources:
            gap, tree, low, high = sources[measure]
            print("  %-11s %5.2f  tree %s  %.2f and %.2f" % (measure, round(gap, 2), tree, low, high))
        else:
            print("  %-11s  0.00  no same-source pair, so nothing is allowed" % measure)
    print()
    rows, short = judge(current, best, noise)
    for measure, shown, floor_shown, state in rows:
        if floor_shown is None:
            print("  %-11s %6.2f%%   %s" % (measure, shown, state))
        else:
            print("  %-11s %6.2f%%   floor %6.2f%%   %s" % (measure, shown, floor_shown, state))
    print()
    if short:
        print("coverage ratchet: FAILED - %d of %d measures fell below the best this repository "
              "has recorded by more than the measurement's own noise"
              % (len(short), len(current)))
        return 1
    print("coverage ratchet: no measure fell below its floor by more than the measurement's own "
          "noise")
    return 0


if __name__ == "__main__":
    sys.exit(main())
