"""One reader per coverage report format, used by both the recorder and the ratchet.

The recorder writes the history and the ratchet judges it, and each grew its own reader for the same
three formats. Two readers of one report are two answers to one question, and this repository paid
for it: the recorder read istanbul's map form while the workflow handed it the summary form, so the
webui slice was written as four Nones for weeks while the ratchet read 74.63 from the same file
(pantau #19, 1 January 2027).

There is one reader per format now, returning counts rather than percentages: {measure: (covered,
total)}. Each caller turns counts into whatever it prints - the recorder floors to the two decimals
the page shows, the ratchet keeps full precision - so the figures cannot drift apart while the
readers agree.

Two notes that look like details and are not:

- cargo llvm-cov has no statement counter. The recorder writes statements as lines under another
  name for that format, because the page and the history have a statements column and a slice with a
  hole in it reads as an incomplete measurement. The ratchet never reads that alias for llvm-cov, so
  it is not a second measurement and must not be treated as one.
- istanbul hands us two forms. The summary form carries a "total" block of covered, total and pct;
  the map form carries statementMap, s, b and f per file. Both are read here, the summary first,
  because its total block is the same block the ratchet judges.
"""
import json
import re
import xml.etree.ElementTree as ET

MEASURES = ("statements", "branches", "functions", "lines")

JACOCO = {"INSTRUCTION": "statements", "BRANCH": "branches", "METHOD": "functions", "LINE": "lines"}
LLVM = {"lines": "lines", "branches": "branches", "functions": "functions"}


def percentages(counts):
    """{measure: percentage} from {measure: (covered, total)}, at full precision."""
    out = {}
    for measure, pair in counts.items():
        covered, total = pair
        if total:
            out[measure] = 100.0 * covered / total
    return out


def jacoco_text(text):
    """A jacoco XML report, from its text: the report-level counters, last one wins."""
    out = {}
    for kind, name in JACOCO.items():
        found = re.findall(r'<counter type="%s" missed="(\d+)" covered="(\d+)"/>' % kind, text)
        if not found:
            continue
        missed, covered = int(found[-1][0]), int(found[-1][1])
        out[name] = (covered, missed + covered)
    return out


def jacoco(path):
    """A jacoco XML report, read through the parser rather than the text."""
    root = ET.parse(path).getroot()
    out = {}
    for counter in root.findall("counter"):
        name = JACOCO.get(counter.get("type"))
        if name:
            covered = int(counter.get("covered"))
            out[name] = (covered, int(counter.get("missed")) + covered)
    return out


def llvm_cov(document):
    """cargo llvm-cov --json --summary-only."""
    data = (document or {}).get("data") or []
    totals = (data[0] or {}).get("totals") if data else None
    if not totals:
        return {}
    out = {}
    for source, name in LLVM.items():
        block = totals.get(source) or {}
        covered, count = block.get("covered"), block.get("count")
        if isinstance(covered, int) and isinstance(count, int) and count:
            out[name] = (covered, count)
    return out


def istanbul(document):
    """istanbul, in either form: the summary's total block first, then the per-file maps."""
    total = (document or {}).get("total")
    if isinstance(total, dict):
        out = {}
        for name in MEASURES:
            block = total.get(name) or {}
            covered, count = block.get("covered"), block.get("total")
            if isinstance(covered, int) and isinstance(count, int) and count:
                out[name] = (covered, count)
        if out:
            return out
    return istanbul_maps(document)


def istanbul_maps(document):
    """istanbul's coverage-final.json: one entry per file carrying statementMap, s, b and f."""
    covered = dict.fromkeys(MEASURES, 0)
    totals = dict.fromkeys(MEASURES, 0)
    seen_line = {}
    for path, entry in (document or {}).items():
        if not isinstance(entry, dict):
            continue
        for hit in (entry.get("s") or {}).values():
            totals["statements"] += 1
            covered["statements"] += 1 if hit else 0
        for hits in (entry.get("b") or {}).values():
            for hit in hits or []:
                totals["branches"] += 1
                covered["branches"] += 1 if hit else 0
        for hit in (entry.get("f") or {}).values():
            totals["functions"] += 1
            covered["functions"] += 1 if hit else 0
        for statement_id, hit in (entry.get("s") or {}).items():
            loc = ((entry.get("statementMap") or {}).get(statement_id) or {}).get("start") or {}
            number = loc.get("line")
            if isinstance(number, int):
                key = (path, number)
                seen_line[key] = seen_line.get(key, False) or bool(hit)
    if seen_line:
        covered["lines"] = sum(1 for value in seen_line.values() if value)
        totals["lines"] = len(seen_line)
    return {name: (covered[name], totals[name]) for name in MEASURES if totals[name]}


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)
