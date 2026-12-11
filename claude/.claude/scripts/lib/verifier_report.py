"""verifier_report.py: parse a plan-verifier markdown report into verdict rows, collapsing split labels."""
import re

from review_row_vocab import LEVEL_KEY, RULE_ID_KEY

NO_CRITERION = "no-criterion"
VERDICTS = ("done", "partial", "missing", "failed-check", "needs-manual", "overridden", NO_CRITERION)
VERDICT_SEVERITY = {
    "missing": 6,
    "failed-check": 5,
    "partial": 4,
    "needs-manual": 3,
    "overridden": 2,
    "done": 1,
    NO_CRITERION: 0,
}
VERDICT_HEAD = re.compile(r"^[\s*_`]*(" + "|".join(map(re.escape, VERDICTS)) + r")\b(.*)$", re.I)
NO_SIGNOFF = re.compile(r"\b(?:no\s+sign-?off|unsigned|none|missing)\b", re.I)
FILE_LINE_REF = re.compile(r"`?([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.[A-Za-z0-9]+):(\d+)(?:-\d+)?`?")
TABLE_SEP = re.compile(r"^\|?(?:\s*:?-{2,}:?\s*\|)+\s*$")
HEADING = re.compile(r"^\s*#{2,4}\s+(.+?)\s*$")
SPLIT_LABEL = re.compile(r"^([\s*_`]*)(Ticket\s*#\d+|AC\d+|Comment\s*#\d+)([a-z])(?=\b|[:.\s\)\]-])", re.I)
AC_BULLET = re.compile(r"^\s*(?:[-*]\s+)?[\*_`]*(AC\d+)[\*_`]*\s*[:\-\u2014]\s*(.+)$")
FAILED_AUTO = re.compile(r"^\s*[-*]\s+automated:\s*`([^`]+)`\s*(?:\u2192|->)\s*\u2717\s*(.*)$", re.I)
NA_MARKER = re.compile(r"\bN/A\s*(?:\u2014|--|-)\s*no\s+criteria\s+in\s+scope\b", re.I)


def _split_table_cells(line):
    stripped = line.strip()
    if not stripped.startswith("|"):
        return None
    inner = stripped[1:-1] if stripped.endswith("|") else stripped[1:]
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", inner)]


def _extract_file_line(text):
    match = FILE_LINE_REF.search(text or "")
    if not match:
        return "", 0
    return match.group(1), int(match.group(2))


def _parse_verdict_cell(raw_cell, line_no):
    match = VERDICT_HEAD.match(raw_cell.strip())
    if not match:
        raise ValueError(f"report line {line_no}: unrecognized verdict {raw_cell!r}")
    verdict = match.group(1).lower()
    tail = match.group(2).strip(" *_`()-\u2014:")
    signoff = ""
    if verdict == "overridden" and tail and not NO_SIGNOFF.search(tail):
        signoff = tail
    return verdict, signoff


def _section_lines(lines, target_title):
    in_section = False
    found = []
    for index, line in enumerate(lines, 1):
        heading = HEADING.match(line)
        if heading:
            in_section = heading.group(1).lower().startswith(target_title)
            continue
        if in_section:
            found.append((index, line))
    return found


def _parse_verdict_table(lines):
    rows = []
    for line_no, line in _section_lines(lines, "verdicts"):
        if TABLE_SEP.match(line.strip()):
            continue
        cells = _split_table_cells(line)
        if not cells or len(cells) < 2:
            continue
        if cells[0].lower() in ("source item", "item", "criterion"):
            continue
        verdict, signoff = _parse_verdict_cell(cells[1], line_no)
        evidence = " | ".join(cells[2:]).strip() if len(cells) > 2 else ""
        file_path, line_num = _extract_file_line(evidence)
        row = {"item": cells[0], "verdict": verdict, "file": file_path, "line": line_num, "evidence": evidence}
        if signoff:
            row["signoff"] = signoff
        rows.append(row)
    return rows


def _parse_ac_section(lines, covered_ids):
    rows = []
    for _line_no, line in _section_lines(lines, "acceptance criteria"):
        match = AC_BULLET.match(line)
        if not match:
            continue
        ac_id, body = match.group(1), match.group(2).strip()
        if ac_id in covered_ids:
            continue
        lower = body.lower()
        if "missing" in lower:
            verdict = "missing"
        elif lower.startswith("manual"):
            verdict = "needs-manual"
        elif lower.startswith("covered"):
            verdict = "done"
        else:
            continue
        file_path, line_num = _extract_file_line(body)
        rows.append({"item": f"{ac_id}: {body}", "verdict": verdict, "file": file_path, "line": line_num,
                     "evidence": body})
        covered_ids.add(ac_id)
    return rows


def _parse_failed_checks(lines):
    rows = []
    for _line_no, line in _section_lines(lines, "evidence"):
        match = FAILED_AUTO.match(line)
        if match:
            cmd, output = match.group(1).strip(), match.group(2).strip()
            rows.append({"item": cmd, "verdict": "failed-check", "file": "", "line": 0, "evidence": output})
    return rows


def _collapse_rank(row):
    verdict = row["verdict"]
    if verdict == "overridden" and not row.get("signoff"):
        return VERDICT_SEVERITY["missing"]
    return VERDICT_SEVERITY[verdict]


def _merge_split_rows(group, base_label):
    worst = max(group, key=_collapse_rank)
    file_path = worst.get("file") or next((r.get("file", "") for r in group if r.get("file")), "")
    line_num = worst.get("line", 0) if worst.get("file") else next((r.get("line", 0) for r in group if r.get("file")),
                                                                   0)
    evidences = [r["evidence"] for r in group if r.get("evidence")]
    merged = {
        "item": f"{base_label}: " + "; ".join(r["item"] for r in group),
        "verdict": worst["verdict"],
        "file": file_path,
        "line": line_num,
        "evidence": "; ".join(evidences),
    }
    for key in (LEVEL_KEY, RULE_ID_KEY):
        if worst.get(key):
            merged[key] = worst[key]
    if worst["verdict"] == "overridden" and all(r.get("signoff") for r in group if r["verdict"] == "overridden"):
        merged["signoff"] = worst["signoff"]
    return merged


def collapse_split_labels(rows):
    buckets = {}
    order = []
    for row in rows:
        match = SPLIT_LABEL.match(row["item"])
        if not match:
            order.append(("single", row))
            continue
        base_label = re.sub(r"\s+", " ", match.group(2).strip())
        key = base_label.lower()
        if key not in buckets:
            buckets[key] = (base_label, [])
            order.append(("group", key))
        buckets[key][1].append(row)

    collapsed = []
    for kind, value in order:
        if kind == "single":
            collapsed.append(value)
        else:
            base_label, group = buckets[value]
            collapsed.append(_merge_split_rows(group, base_label))
    return collapsed


def parse_report_rows(text):
    """Parse a plan-verifier markdown report into verdict rows. Raises ValueError on unparseable verdicts
    or when a non-N/A report contains no verdict rows."""
    lines = text.splitlines()
    rows = _parse_verdict_table(lines)
    covered_ids = set(re.findall(r"\bAC\d+\b", " ".join(r["item"] for r in rows)))
    rows += _parse_ac_section(lines, covered_ids)
    rows += _parse_failed_checks(lines)
    rows = collapse_split_labels(rows)
    if not rows and NA_MARKER.search(text):
        return []
    if not rows:
        raise ValueError("report contains no parseable verdict rows under `### Verdicts`")
    return rows
