"""review_loop_prompts.py: reviewer scope and fix-coder prompts used by review_driver.py."""
import json

import path_summary
import plan_format
import script_utils
from coder_report import SKIPPED_MARKER

ISSUE_CHARS = 240
MAX_LISTED_ISSUES = 50
MAX_LISTED_PATHS = 40
FIX_DIFF_LINE = (
    "Round-one fix diff (what the coder changed since the first review; read it, and review only "
    "the owned files under Review scope (this round)): "
)

FENCE = (
    'Fix only the issues listed below. Do not refactor surrounding code. Do not "improve" things you '
    "notice along the way. Do not rename, restructure, or add abstractions that aren't required by the "
    'fix itself. A focused 5-line fix is the right output, not a 50-line cleanup PR.\n'
    '\n'
    'After fixing each issue, check all callers and consumers of the changed code. If a fix changes a '
    'method signature, return type, or behavioral contract, update every caller in the same pass. Do not '
    'leave callers out of sync.\n'
    '\n'
    'If a listed issue turns out to be a false positive on inspection, skip it and report why. Do not '
    '"fix" issues that aren\'t actually broken just because the reviewer flagged them.'
)

SCOPED_TESTS = (
    "Run only the tests for the files you changed. Do not run lint suites, the full test suite or other repo-wide "
    "checks: the loop runs the full check after your pass."
)

OUT_OF_SCOPE_RULE = (
    "A change to an existing file that is outside the review's files and that no issue names may be put back "
    "after your pass."
)

RUN_NOTES_HEADING = "Run notes from the user. They bind this run; the plan stays the spec:"

TEST_STRATEGY_RULE = (
    "The plan's test strategy binds every phase. File a fix for each changed source the diff "
    "leaves without the tests it asks for:\n"
)


def review_scope_lines(repo, owned, prior_issues, open_asks=()):
    lines = [f"Repo root: {repo}", "Review scope (this round):", "  owned files:"]
    for path in owned:
        lines.append(f"    - {path}")
    if prior_issues:
        lines.append("  prior issues:")
    for item in prior_issues:
        lines.append(f"    - issue: {json.dumps(item['issue'])}")
        lines.append(f"      status: {item['status']}")
        lines.append(f"      file: {item['file']}")
        if item.get("reason"):
            lines.append(f"      reason: {json.dumps(item['reason'])}")
    if open_asks:
        lines.append("  open asks (do not re-raise):")
    for ask in open_asks:
        lines.append(f"    - {json.dumps(ask)}")
    return lines


def run_notes_block(notes):
    """The run notes block of a reviewer or coder prompt: the heading, then the text."""
    return RUN_NOTES_HEADING + "\n" + notes.strip("\n")


def listed_texts(texts, full_file, noun):
    """The lines that list `texts` in the coder prompt, overflowing long lists to `full_file`."""
    listed = texts[:MAX_LISTED_ISSUES]
    collapsed = [script_utils.one_line(text, None) for text in listed]
    shown = [text[:ISSUE_CHARS] for text in collapsed]
    lines = [f"{index}. {text}" for index, text in enumerate(shown, 1)]
    overflow = len(texts) > MAX_LISTED_ISSUES
    too_long = any(len(text) > ISSUE_CHARS for text in collapsed)
    if not (overflow or too_long):
        return lines

    full_file.parent.mkdir(parents=True, exist_ok=True)
    full_texts = [f"{index}. {text}" for index, text in enumerate(texts, 1)]
    script_utils.write_text_atomically(full_file, "\n\n".join(full_texts) + "\n")
    if overflow:
        lines.append(f"{noun.capitalize()}s {MAX_LISTED_ISSUES + 1} to {len(texts)} are only in {full_file}.")
    lines.append(f"Full text of every {noun}, in the same numbers: {full_file}. Read it before you fix.")
    return lines


def path_list(paths, list_file, in_scope=()):
    """The paths as one comma-separated line, folding lists over MAX_LISTED_PATHS into `list_file`."""
    paths = list(paths)
    entries = path_summary.collapse_paths(paths, MAX_LISTED_PATHS, in_scope)
    if entries == paths:
        return ", ".join(paths)
    list_file.parent.mkdir(parents=True, exist_ok=True)
    script_utils.write_text_atomically(list_file, "\n".join(paths) + "\n")
    return f"{', '.join(entries)} (every path is listed in {list_file})"


def coder_prompt(repo, findings, _small_items, files, list_dir, gate_env=(), run_notes=""):
    """The fix coder's brief."""
    body = [f"Repo root: {repo}", "", FENCE, "", "## Issues", ""]
    body += listed_texts(findings, list_dir / "issues.txt", "issue")
    body += [
        "",
        "For each issue you skip, write one line in your report "
        f"in the form `{SKIPPED_MARKER} <n>: <reason>`, "
        "where n is the issue's number. When you stop on a PLAN-IMPACT, write that line for each issue "
        "you left unapplied.",
        "",
        SCOPED_TESTS,
        "",
        "Files in scope: " + path_list(files, list_dir / "files-in-scope.txt"),
        "",
        OUT_OF_SCOPE_RULE,
    ]
    gate_env_text = plan_format.gate_env_text(list(gate_env))
    if gate_env_text:
        body += ["", gate_env_text]
    if run_notes:
        body += ["", run_notes_block(run_notes)]
    return "\n".join(body)
