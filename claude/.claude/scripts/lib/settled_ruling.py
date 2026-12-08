"""The merge gate's settled-avoid check: a component's newest settled finding read through agent-evals'
`build_findings.py settled`, and whether a change note records the ruling or the newer finding that lets a branch
move onto a component settled `avoid`.

Every failure to read a component's Settled section is a SettledError that names the step, so the gate refuses and
never lets a landing pass unchecked."""
import re
import sys

import script_utils

BUILD_FINDINGS_RELATIVE = ("bin", "build_findings.py")
FINDINGS_FOLDER = "findings"
BUILD_TIMEOUT_SECONDS = 120
READ_TIMEOUT_SECONDS = 60
NO_PAGE_MARKER = ": no page;"
HEADING_PATTERN = re.compile(r"^## (Keep|Avoid|Ruled out)\s*$")
ENTRY_DATE_PATTERN = re.compile(r"^- .*\(\[(\d{4}-\d{2}-\d{2})\]\(")
ASKED_DATE_PATTERN = re.compile(r"^(\d{4}-\d{2}-\d{2}):")
FINDING_STEM_PATTERN = re.compile(r"^(\d{4}-\d{2}-\d{2})-[a-z0-9]+(-[a-z0-9]+)*$")
AVOID = "Avoid"


class SettledError(Exception):
    """The Settled section of a component could not be read; the message names the step."""


def newest_avoid_date(settled_text):
    """The date of the newest settled finding when its kind is avoid, else None. Each group lists its findings
    newest first; a date shared by an avoid and another kind counts as avoid."""
    newest_by_kind = {}
    kind = None
    for line in settled_text.splitlines():
        heading = HEADING_PATTERN.match(line)
        if heading:
            kind = heading.group(1)
            continue
        entry = ENTRY_DATE_PATTERN.match(line)
        if entry and kind and kind not in newest_by_kind:
            newest_by_kind[kind] = entry.group(1)
    avoid_date = newest_by_kind.get(AVOID)
    if avoid_date is None:
        return None
    if any(date > avoid_date for date in newest_by_kind.values()):
        return None
    return avoid_date


def run_build_findings(lane, arguments, timeout):
    """The finished `build_findings.py` run, whatever its exit code."""
    build_findings = script_utils.agent_evals_dir().joinpath(*BUILD_FINDINGS_RELATIVE)
    if not build_findings.is_file():
        raise SettledError(f"{build_findings} is missing, so the settled findings cannot be read")
    argv = [sys.executable, str(build_findings), *arguments]
    return script_utils.run_or_raise(argv, SettledError, cwd=lane, timeout=timeout)


def failed_run_error(step, finished):
    detail = script_utils.one_line((finished.stderr or finished.stdout).strip())
    return SettledError(f"{step} exited {finished.returncode}: {detail}")


def build_component_pages(lane):
    """Rebuild agent-evals' component pages, which git does not track, so they match its findings."""
    finished = run_build_findings(lane, [], BUILD_TIMEOUT_SECONDS)
    if finished.returncode != 0:
        raise failed_run_error("build_findings.py", finished)


def read_newest_avoid_date(lane, component):
    """The date of `component`'s newest settled finding when it is avoid; None when it is another kind or no finding
    names the component. Call `build_component_pages` first."""
    finished = run_build_findings(lane, ["settled", component], READ_TIMEOUT_SECONDS)
    if finished.returncode != 0 and NO_PAGE_MARKER in finished.stderr:
        return None
    if finished.returncode != 0:
        raise failed_run_error(f"build_findings.py settled {component}", finished)
    return newest_avoid_date(finished.stdout)


def finding_date(stem):
    """The date of the finding `stem` names, or None when agent-evals holds no such finding."""
    if not isinstance(stem, str):
        return None
    matched = FINDING_STEM_PATTERN.match(stem)
    if matched is None:
        return None
    finding_file = script_utils.agent_evals_dir() / FINDINGS_FOLDER / f"{stem}.md"
    if not finding_file.is_file():
        return None
    return matched.group(1)


def records_ruling_after(meta, avoid_date):
    """True when a change note's `asked` is dated after `avoid_date`, or its `proof` cites an existing finding dated
    after it."""
    asked = meta.get("asked")
    asked_date = ASKED_DATE_PATTERN.match(asked) if isinstance(asked, str) else None
    if asked_date and asked_date.group(1) > avoid_date:
        return True
    proof = meta.get("proof")
    stems = proof if isinstance(proof, list) else []
    for stem in stems:
        stem_date = finding_date(stem)
        if stem_date and stem_date > avoid_date:
            return True
    return False
