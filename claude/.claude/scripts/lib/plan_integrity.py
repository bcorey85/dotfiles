"""plan_integrity.py: deterministic, harness-agnostic checks for plan sign-off records and cited `path:line` spans."""
import datetime
import re

import iso_time
import plan_format
import script_utils
import signoff_lines

# Passive-consent or pending-approval phrasing that never counts as an explicit user sign-off.
UNCONFIRMED_APPROVAL = re.compile(
    r"\b(?:unopposed|(?:raised\s+)?no\s+objection|by\s+silence|from\s+silence|assumed|defaulted"
    r"|awaiting\s+(?:the\s+)?user(?:'s|\u2019s)?(?:\s+(?:sign-?off|yes|approval|answer|reply))?"
    r"|pending\s+(?:the\s+)?user(?:'s|\u2019s)?(?:\s+(?:sign-?off|yes|approval|answer|reply))?"
    r"|(?:still\s+)?needs\s+(?:the\s+)?user(?:'s|\u2019s)?\s+(?:yes|sign-?off|approval|answer))\b",
    re.I,
)
USER_DECISION_HEADING = re.compile(r"^\s*#{2,6}\s+.*[\(;]\s*(?:user|owner)\b", re.I)
OPEN_CHECKBOX = re.compile(r"^\s*-\s+\[\s\]\s+")
ISO_DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
CRITERIA_REF = re.compile(r"\b(?:AC\d+|Ticket\s*#\d+|criteri(?:on|a))\b", re.I)
# Backticked repo-relative `dir/file.ext:N` or `dir/file.ext:N-M` span (requires a slash and extension).
PATH_LINE_CITATION = re.compile(r"`([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.[A-Za-z0-9]+):(\d+)(?:-(\d+))?`")


def _unconfirmed_signoff_rows(lines, name, scope):
    disagreements = signoff_lines.disagreement_indexes(lines)
    rows = []
    for index in sorted(scope - disagreements):
        line = lines[index]
        claims_user = (
            (signoff_lines.is_ruler_marker(line) and not signoff_lines.is_session_ruled(line))
            or bool(USER_DECISION_HEADING.match(line))
        )
        if not claims_user:
            continue
        match = UNCONFIRMED_APPROVAL.search(line)
        if match:
            rows.append(
                f"{name}:{index + 1}: records a user ruling as unconfirmed ({match.group(0)!r}); "
                "get explicit user approval before logging it as theirs"
            )
    return rows


def _open_decision_rows(lines, name):
    fenced = script_utils.fenced_line_indexes(lines)
    rows = []
    for index, line in enumerate(lines):
        if index not in fenced and OPEN_CHECKBOX.match(line):
            rows.append(f"{name}:{index + 1}: unresolved decision item in {plan_format.DECISION_LOG_NAME} on --final")
    return rows


def _signoff_after_criteria_rows(lines, name, scope, criteria_date, require_criteria_ref):
    rows = []
    for index in sorted(scope):
        line = lines[index]
        if not signoff_lines.is_ruler_marker(line):
            continue
        if require_criteria_ref and not CRITERIA_REF.search(line):
            continue
        for raw_date in ISO_DATE.findall(line):
            try:
                signed_on = iso_time.parse_iso_timestamp(raw_date).date()
            except iso_time.IsoTimestampError:
                continue
            if signed_on > criteria_date:
                rows.append(
                    f"{name}:{index + 1}: sign-off dated {signed_on} is after {plan_format.CRITERIA_FILE_NAME}'s "
                    f"last edit ({criteria_date}); criteria must not be edited before the sign-off"
                )
    return rows


def decision_log_failures(plan_lines, plan_path, final=False):
    """Deterministic sign-off and decision-log checks over `03-decisions.md`, `## Plan Deviations`, and
    `acceptance-criteria.md` beside `plan_path`."""
    rows = []
    plan_name = str(plan_path)
    dev_scope = set(script_utils.heading_section_indexes(plan_lines, plan_format.DEVIATIONS_HEADING))
    rows += _unconfirmed_signoff_rows(plan_lines, plan_name, dev_scope)

    decisions_path = plan_path.with_name(plan_format.DECISION_LOG_NAME)
    decisions_lines = decisions_path.read_text().splitlines() if decisions_path.is_file() else []
    if decisions_lines:
        dec_scope = set(range(len(decisions_lines)))
        rows += _unconfirmed_signoff_rows(decisions_lines, str(decisions_path), dec_scope)
        if final:
            rows += _open_decision_rows(decisions_lines, str(decisions_path))

    criteria_path = plan_path.with_name(plan_format.CRITERIA_FILE_NAME)
    if criteria_path.is_file():
        criteria_date = datetime.datetime.fromtimestamp(
            criteria_path.stat().st_mtime, tz=datetime.timezone.utc,
        ).date()
        rows += _signoff_after_criteria_rows(plan_lines, plan_name, dev_scope, criteria_date, require_criteria_ref=True)
        if decisions_lines:
            rows += _signoff_after_criteria_rows(
                decisions_lines, str(decisions_path), set(range(len(decisions_lines))), criteria_date,
                require_criteria_ref=True,
            )
        crit_lines = criteria_path.read_text().splitlines()
        rows += _signoff_after_criteria_rows(
            crit_lines, str(criteria_path), set(range(len(crit_lines))), criteria_date, require_criteria_ref=False,
        )
    return rows


def _check_citation(repo_dir, rel_path, start, end, line_counts):
    top_dir = rel_path.split("/", 1)[0]
    if top_dir in ("node_modules", ".", ".."):
        return None
    target = repo_dir / rel_path
    if target.is_file():
        count = line_counts.get(target)
        if count is None:
            count = len(target.read_text(errors="replace").splitlines())
            line_counts[target] = count
        if start < 1 or end < start or end > count:
            return f"is out of range ({rel_path} has {count} lines)"
        return None
    if (repo_dir / top_dir).is_dir():
        return f"does not exist in {repo_dir.name}"
    return None


def citation_failures(plan_lines, plan_path, repo_dir):
    """One row for each backticked `path:line` or `path:start-end` citation in `plan_lines` (outside fenced blocks)
    whose target file is missing under an existing repo top-level directory or whose line number exceeds the file."""
    fenced = script_utils.fenced_line_indexes(plan_lines)
    line_counts = {}
    rows = []
    for index, line in enumerate(plan_lines):
        if index in fenced:
            continue
        for match in PATH_LINE_CITATION.finditer(line):
            rel_path, start_s, end_s = match.group(1), match.group(2), match.group(3)
            start = int(start_s)
            end = int(end_s) if end_s else start
            problem = _check_citation(repo_dir, rel_path, start, end, line_counts)
            if problem:
                span = f"{start_s}-{end_s}" if end_s else start_s
                rows.append(f"{plan_path}:{index + 1}: cited `{rel_path}:{span}` {problem}")
    return rows


def integrity_failures(plan_lines, plan_path, repo_dir, final=False):
    """All deterministic decision-log and citation integrity rows for `plan_path`."""
    return (
        decision_log_failures(plan_lines, plan_path, final=final)
        + citation_failures(plan_lines, plan_path, repo_dir)
    )
