#!/usr/bin/env python3
"""Append this run's coverage to this repository's own history file.

Irvan, app chat 2026-12-26 18:52: the history lives where the work does. Each
repository with a coverage gate writes its own summary as part of its own run,
and patuh reads those files with no credential at all.

    python3 tools/coverage_point.py --jacoco path/to/jacocoTestReport.xml
    python3 tools/coverage_point.py --lcov coverage/lcov.info
    python3 tools/coverage_point.py --istanbul coverage/coverage-summary.json
    python3 tools/coverage_point.py --coverage-json coverage.json
    python3 tools/coverage_point.py --trace .coverage-raw

One point per run, keyed on the run id, so a re-run of the same workflow - or a
second run of this script in the same job - does not duplicate it:

    {"started": "2026-12-26",
     "points": [{"run_id": "...", "run_at": "...", "statements": 100.0,
                 "branches": 100.0, "functions": 100.0, "lines": 100.0}]}

Run id and time come from GITHUB_RUN_ID and GITHUB_RUN_ATTEMPT when the script
runs in Actions; outside Actions they come from --run-id and --now, so a local
run can be recorded honestly instead of pretending to be a workflow.
"""
import argparse
import datetime
import hashlib
import json
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT = os.path.join(ROOT, "coverage-history.json")


def parse_jacoco(xml):
    """The report-level counters, as percentages and as the raw counts.

    The counts matter: one aggregate line over every repository has to weight a
    large repository above a small one, and that cannot be done from percentages
    (Irvan, app chat 2026-12-26 19:16).
    """
    out = {}
    for kind, name in (("INSTRUCTION", "statements"), ("BRANCH", "branches"),
                       ("METHOD", "functions"), ("LINE", "lines")):
        found = re.findall(r'<counter type="%s" missed="(\d+)" covered="(\d+)"/>' % kind, xml)
        if not found:
            continue
        missed, covered = int(found[-1][0]), int(found[-1][1])
        total = missed + covered
        out[name] = covered
        out[name + "_total"] = total
    return _with_percentages(out)


def parse_lcov(text):
    def last(key):
        found = re.findall(r"^%s:(\d+)$" % key, text, re.M)
        return int(found[-1]) if found else None
    out = {}
    for name, hit_key, total_key in (("lines", "LH", "LF"), ("branches", "BRH", "BRF"),
                                     ("functions", "FNH", "FNF")):
        hit, total = last(hit_key), last(total_key)
        if hit is not None and total:
            out[name], out[name + "_total"] = hit, total
    out.setdefault("lines", out.get("statements"))
    out["statements"] = out.get("lines")
    out["statements_total"] = out.get("lines_total")
    return _with_percentages(out)


def parse_istanbul(doc):
    total = (doc or {}).get("total") or {}
    out = {}
    for name in ("statements", "branches", "functions", "lines"):
        block = total.get(name) or {}
        if isinstance(block.get("covered"), int) and isinstance(block.get("total"), int):
            out[name], out[name + "_total"] = block["covered"], block["total"]
    return _with_percentages(out)


def parse_coverage_json(doc):
    """Python's own coverage json (`coverage json -o coverage.json`).

    It reports statements and lines as the same figure and has no function
    counter, so functions is left None rather than invented: a page that shows
    no function figure for these repositories is telling the truth, and a zero
    would read as a measurement.
    """
    totals = (doc or {}).get("totals") or {}
    out = {}
    statements = totals.get("num_statements")
    covered = totals.get("covered_lines")
    if isinstance(statements, int) and isinstance(covered, int):
        out["statements"], out["statements_total"] = covered, statements
        out["lines"], out["lines_total"] = covered, statements
    branches, branches_covered = totals.get("num_branches"), totals.get("covered_branches")
    if isinstance(branches, int) and isinstance(branches_covered, int) and branches:
        out["branches"], out["branches_total"] = branches_covered, branches
    return _with_percentages(out)


def parse_trace(directory):
    """Python's stdlib tracer, `python3 -m trace --count --missing --coverdir DIR`.

    Each .cover file holds one source file's lines, each prefixed with the number
    of times it ran, or with >>>>>> when it never ran. That is an exact line
    count, which is the only figure this format carries: statements, branches
    and functions are left empty rather than copied from lines.
    """
    covered = missed = 0
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".cover"):
            continue
        with open(os.path.join(directory, name), encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith(">>>>>>"):
                    missed += 1
                elif re.match(r"^\s*\d+:", line):
                    covered += 1
    if not covered and not missed:
        return {}
    out = {"lines": covered, "lines_total": covered + missed}
    return _with_percentages(out)


def parse_go_profile(text):
    """Go's cover profile, expanded to lines the way `go tool cover -html` does.

    A profile line is `path.go:startLine.startCol,endLine.endCol statements count`:
    statement blocks, not lines. Each block covers the line range it spans, so a
    line is covered when any block that spans it ran, which is the expansion the
    Go tooling itself draws. Both figures are reported: lines from that
    expansion, statements from the block counts.
    """
    lines_seen = {}
    covered_statements = total_statements = 0
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("mode:"):
            continue
        m = re.match(r"^(.+):(\d+)\.\d+,(\d+)\.\d+ (\d+) (\d+)$", line)
        if not m:
            continue
        _, start, end, statements, count = m.groups()
        start, end, statements, count = int(start), int(end), int(statements), int(count)
        total_statements += statements
        if count > 0:
            covered_statements += statements
        for number in range(start, end + 1):
            lines_seen[number] = lines_seen.get(number, False) or count > 0
    if not lines_seen:
        return {}
    out = {"lines": sum(1 for v in lines_seen.values() if v),
           "lines_total": len(lines_seen),
           "statements": covered_statements,
           "statements_total": total_statements}
    return _with_percentages(out)


def parse_llvm_cov_json(doc):
    """cargo llvm-cov --json --summary-only."""
    data = (doc or {}).get("data") or []
    totals = (data[0] or {}).get("totals") if data else None
    if not totals:
        return {}
    out = {}
    for key, name in (("lines", "lines"), ("branches", "branches"), ("functions", "functions")):
        block = totals.get(key) or {}
        if isinstance(block.get("covered"), int) and isinstance(block.get("count"), int):
            out[name] = block["covered"]
            out[name + "_total"] = block["count"]
    if "lines" in out:
        out["statements"] = out["lines"]
        out["statements_total"] = out["lines_total"]
    return _with_percentages(out)


def parse_istanbul_final(doc):
    """istanbul's coverage, in either of the two forms this repository hands it.

    coverage-merged.json is the summary form: one entry per file, each carrying statements,
    branches, functions and lines blocks of covered, total and pct, plus a "total" block for the
    whole run. coverage-final.json is the map form: one entry per file carrying statementMap, s, b
    and f. The summary form is read first and exactly, because its total block is the same block the
    ratchet judges - reading it any other way is how the webui slice came to be recorded as nothing
    while the ratchet read 74.63 from the same file (pantau, 1 January 2027).
    """
    total = (doc or {}).get("total")
    if isinstance(total, dict):
        out = {}
        for name in ("statements", "branches", "functions", "lines"):
            block = total.get(name) or {}
            covered, count = block.get("covered"), block.get("total")
            if isinstance(covered, int) and isinstance(count, int) and count:
                out[name] = covered
                out[name + "_total"] = count
        if out:
            return _with_percentages(out)
    out = {"statements": 0, "statements_total": 0, "branches": 0,
           "branches_total": 0, "functions": 0, "functions_total": 0,
           "lines": 0, "lines_total": 0}
    seen_line = {}
    for path, entry in (doc or {}).items():
        if not isinstance(entry, dict):
            continue
        for hit in (entry.get("s") or {}).values():
            out["statements_total"] += 1
            out["statements"] += 1 if hit else 0
        for hits in (entry.get("b") or {}).values():
            for hit in hits or []:
                out["branches_total"] += 1
                out["branches"] += 1 if hit else 0
        for hit in (entry.get("f") or {}).values():
            out["functions_total"] += 1
            out["functions"] += 1 if hit else 0
        for statement_id, hit in (entry.get("s") or {}).items():
            loc = ((entry.get("statementMap") or {}).get(statement_id) or {}).get("start") or {}
            number = loc.get("line")
            if isinstance(number, int):
                key = (path, number)
                seen_line[key] = seen_line.get(key, False) or bool(hit)
    if seen_line:
        out["lines"] = sum(1 for v in seen_line.values() if v)
        out["lines_total"] = len(seen_line)
    if not out["statements_total"]:
        return {}
    return _with_percentages(out)


def _read_slice(name, path):
    """Read one slice by the name the caller gives it."""
    name = name.strip().lower()
    text = None
    if name in ("jacoco", "lcov", "go-profile"):
        text = open(path, encoding="utf-8").read()
    if name == "jacoco":
        return parse_jacoco(text)
    if name == "lcov":
        return parse_lcov(text)
    if name == "go-profile":
        return parse_go_profile(text)
    if name == "llvm-cov":
        return parse_llvm_cov_json(json.load(open(path, encoding="utf-8")))
    if name in ("istanbul", "istanbul-summary"):
        return parse_istanbul(json.load(open(path, encoding="utf-8")))
    if name == "istanbul-final":
        return parse_istanbul_final(json.load(open(path, encoding="utf-8")))
    if name == "coverage-json":
        return parse_coverage_json(json.load(open(path, encoding="utf-8")))
    if name == "trace":
        return parse_trace(path)
    raise SystemExit("coverage_point: unknown slice format %r" % name)


def merge_slices(slices):
    """One point from several measured slices: covered summed, totals summed.

    A repository with more than one language is one repository on the page, so
    it records one point per run: the measures are summed across slices by their
    counts, and each slice's own figures are kept inside the point so a later
    question about one language can be answered from the file.
    """
    totals = {}
    kept = []
    for name, counts in slices:
        # The scope these figures were measured in. A floor recorded in one scope is not a verdict
        # computed in another, and the ratchet refuses to compare them.
        entry = {"slice": name, "scope": "coverage-gate"}
        counts = counts or {}
        for key, value in counts.items():
            entry[key] = value
        for measure in ("statements", "branches", "functions", "lines"):
            covered = counts.get(measure + "_covered")
            total = counts.get(measure + "_total")
            if isinstance(covered, int) and isinstance(total, int):
                totals[measure + "_covered"] = totals.get(measure + "_covered", 0) + covered
                totals[measure + "_total"] = totals.get(measure + "_total", 0) + total
        kept.append(entry)
    merged = dict(totals)
    for name in ("statements", "branches", "functions", "lines"):
        if name + "_covered" in merged:
            merged[name] = merged[name + "_covered"]
    merged = _with_percentages(merged)
    merged["slices"] = kept
    # The point names its scope as well as its slices: a point that names neither a scope nor a
    # source cannot set a floor, and the recorder refuses to write one.
    merged["scope"] = "coverage-gate"
    return merged


def _with_percentages(counts):
    """Both the percentages the page shows and the counts the aggregate needs."""
    out = {}
    for name in ("statements", "branches", "functions", "lines"):
        covered, total = counts.get(name), counts.get(name + "_total")
        out[name] = (100.0 if covered >= total else math.floor(10000.0 * covered / total) / 100.0) if covered is not None and total else None
        if covered is not None and total:
            out[name + "_covered"], out[name + "_total"] = covered, total
    return out


def load(path):
    if not os.path.exists(path):
        return {"started": datetime.date.today().isoformat(), "points": []}
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    doc.setdefault("points", [])
    doc.setdefault("started", datetime.date.today().isoformat())
    return doc


def measured(point):
    """What a point is a measurement of: the commit and tree it read, and the figures.

    Not the run: the run id is what made the loop possible. A record commit started the next
    run, whose new run id made a new point, whose commit started another run (pantau, 31
    December 2026 - a third record commit an hour after the second). A run that measured the
    same tree and got the same figures has nothing to add, whatever started it.
    """
    return (
        str(point.get("commit") or ""),
        str(point.get("tree") or ""),
        tuple(point.get(measure) for measure in ("statements", "branches", "functions", "lines")),
    )


def append(doc, point):
    """(added, why not): a point is recorded once per run and once per measurement."""
    key = str(point.get("run_id"))
    for existing in doc["points"]:
        if str(existing.get("run_id")) == key:
            return False, "this run is already recorded"
    seen = measured(point)
    if seen[0] or seen[1]:
        for existing in doc["points"]:
            if measured(existing) == seen:
                return False, "this commit, tree and these figures are already recorded"
    doc["points"].append(point)
    doc["points"].sort(key=lambda p: p.get("run_at") or "")
    return True, ""


def head_tree():
    """The tree of the commit being measured, or None outside a git checkout."""
    try:
        done = subprocess.run(["git", "rev-parse", "HEAD^{tree}"],
                              cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              capture_output=True, text=True, check=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() or None


def source_hash(commit, paths):
    """The hash of the code this measurement covers: the tree at each measured path, combined.

    Two points are comparable for noise when they measured the same code. The whole-repo tree is
    not that: a docs commit or a record commit moves the tree without touching a line the
    coverage tool measured, and a pair like that is exactly the one a tolerance has to be read
    from (pantau, 1 January 2027). So each point carries the hash of the paths its slice actually
    measures. One path is its git tree hash; several are combined in a stable order, which is one
    implementation rather than a special case.

    Returns None when the commit or a path cannot be resolved, so a point without a source hash
    simply is not comparable and no tolerance is read from it.
    """
    if not commit or not paths:
        return None
    resolved = []
    for path in sorted(set(paths)):
        try:
            done = subprocess.run(["git", "rev-parse", "%s:%s" % (commit, path)], cwd=ROOT,
                                  capture_output=True, text=True, check=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None
        resolved.append((path, done.stdout.strip()))
    if len(resolved) == 1:
        return resolved[0][1]
    joined = "\n".join("%s %s" % (path, sha) for path, sha in resolved)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description="record this run's coverage in this repository")
    ap.add_argument("--jacoco")
    ap.add_argument("--lcov")
    ap.add_argument("--istanbul")
    ap.add_argument("--coverage-json")
    ap.add_argument("--trace")
    ap.add_argument("--go-profile")
    ap.add_argument("--llvm-cov")
    ap.add_argument("--istanbul-final")
    ap.add_argument("--slice", action="append", default=[],
                    help="FORMAT=PATH, repeatable; with more than one, the run records one merged point")
    ap.add_argument("--history", default=DEFAULT)
    ap.add_argument(
        "--source-path",
        action="append",
        default=[],
        help="a path whose code this measurement covers, or SLICE=PATH for one slice of a "
        "multi-slice point (repeatable); the point records the combined hash of them so two "
        "points that measured the same code can be compared",
    )
    ap.add_argument("--run-id", default=os.environ.get("GITHUB_RUN_ID"))
    ap.add_argument("--commit", default=None, help="the commit this measurement belongs to "
                    "(default: GITHUB_SHA)")
    ap.add_argument("--tree", default=None, help="the tree it read (default: git rev-parse HEAD^{tree})")
    ap.add_argument("--now", default=None)
    args = ap.parse_args(argv)

    counts = None
    if args.slice:
        counts = merge_slices([(name, _read_slice(name, path)) for name, path in
                               (s.split("=", 1) for s in args.slice)])
    elif args.jacoco:
        counts = parse_jacoco(open(args.jacoco, encoding="utf-8").read())
    elif args.lcov:
        counts = parse_lcov(open(args.lcov, encoding="utf-8").read())
    elif args.istanbul:
        counts = parse_istanbul(json.load(open(args.istanbul, encoding="utf-8")))
    elif args.coverage_json:
        counts = parse_coverage_json(json.load(open(args.coverage_json, encoding="utf-8")))
    elif args.trace:
        counts = parse_trace(args.trace)
    elif args.go_profile:
        counts = parse_go_profile(open(args.go_profile, encoding="utf-8").read())
    elif args.llvm_cov:
        counts = parse_llvm_cov_json(json.load(open(args.llvm_cov, encoding="utf-8")))
    elif args.istanbul_final:
        counts = parse_istanbul_final(json.load(open(args.istanbul_final, encoding="utf-8")))
    else:
        print("coverage_point: name one of --jacoco, --lcov, --istanbul, --coverage-json, --trace, --go-profile, --llvm-cov, --istanbul-final, or --slice FORMAT=PATH",
              file=sys.stderr)
        return 2
    if not counts or all(v is None for k, v in counts.items() if "_" not in k):
        print("coverage_point: no counters found, so nothing was recorded", file=sys.stderr)
        return 1

    run_id = args.run_id
    if not run_id:
        print("coverage_point: no run id (set GITHUB_RUN_ID or --run-id), so a re-run "
              "could not be told from the first run", file=sys.stderr)
        return 2
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT")
    if attempt and attempt != "1":
        run_id = "%s.%s" % (run_id, attempt)
    now = args.now or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    doc = load(args.history)
    point = dict(run_id=run_id, run_at=now, **counts)
    commit = getattr(args, "commit", None) or os.environ.get("GITHUB_SHA")
    if commit:
        point["commit"] = commit
    tree = getattr(args, "tree", None) or head_tree()
    if tree:
        point["tree"] = tree
    plain = [value for value in args.source_path if "=" not in value]
    by_slice = {}
    for value in args.source_path:
        if "=" in value:
            name, path = value.split("=", 1)
            by_slice.setdefault(name, []).append(path)
    source = source_hash(commit, plain)
    if source:
        point["source"] = source
    for entry in point.get("slices") or []:
        scoped = source_hash(commit, by_slice.get(entry.get("slice"), []))
        if scoped:
            entry["source"] = scoped
    # The scope these figures were measured in, on the point as well as on its slices: a point that
    # names neither a scope nor a source cannot set a floor.
    point.setdefault("scope", "coverage-gate")

    # A point that names no scope or no source cannot set a floor: the ratchet skips it and says so.
    # Writing one anyway adds a line to the history that can never be compared, so the recorder
    # refuses instead of recording something the gate will have to explain away.
    # A point names its source when it has one, or when every slice it carries does: this recorder
    # takes its paths per slice, so the point-level hash can be absent while each slice is named.
    slices = point.get("slices") or []
    named_source = bool(point.get("source")) or (bool(slices) and all(e.get("source") for e in slices))
    missing = [name for name in ("scope",) if not point.get(name)]
    if not named_source:
        missing.append("source")
    if missing:
        print("coverage_point: this point names no %s, so the ratchet could never compare it - "
              "nothing was recorded" % " and no ".join(missing), file=sys.stderr)
        return 2
    added, why = append(doc, point)
    with open(args.history, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
        f.write("\n")
    print("coverage_point: %s run %s (%s lines)%s"
          % ("recorded" if added else "nothing to record",
             run_id, counts.get("lines"), "" if added else " - " + why))
    return 0


if __name__ == "__main__":
    sys.exit(main())
