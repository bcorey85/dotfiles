"""Dry-run every Automated Verification command of a plan against the tree as it is now, and judge each result.

Usage: criteria_dry_run.py <spec.md> [--repo DIR] [--skip N ...] [--timeout SECONDS]

The commands share one wall-time budget (`--timeout`, 540 seconds by default). After it expires, each otherwise
runnable command gets a `BROKEN` line and a flag explaining that it did not run.

Prints one `CHECK` line per item in plan order. Only checks submitted to the runner include `rc=<code>` after the
verdict. A `  FLAG` line under the check reports each problem the exit code cannot show:
- a filtered test run that exits 0 while reporting no passed test is RED (the test is not written yet);
- a `pgrep -f` pattern that matches the shell running the check always finds that shell;
- a count criterion whose stated number differs from the number the plan's own code blocks give;
- an ENV verdict (the tool could not start, such as a version manager's missing version, or an unset environment
  variable or a refused connection with no runner summary) carries
  `environment failure: <the output line that shows it>`; an exit 127 that names a missing tool carries
  `environment failure: <tool> not found on PATH; fix: install <tool> or add the pyenv shims to PATH`.
A closing phase's item prints `CHECK <label> CLOSING <skill> <command or item text>` and is not run; it needs no answer.
Exit 0 when every command is RED and unflagged; exit 1 otherwise (GREEN, BROKEN, ENV or any flag need an answer before
the plan is final). `--skip N` leaves out check N (every phase's checks are numbered in one sequence) for a command that
writes."""
import argparse
import os
import pathlib
import re
import shlex
import sys
import time
from typing import NamedTuple

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SCRIPTS_DIR / "lib"), str(SCRIPTS_DIR / "code")]
import check_scope
import gate_env
import memory_cap_scope
import plan_format
import plan_verification
import script_utils
from criteria_verdict import item_verdict

# Leave headroom to report results before the harness's 600-second Bash limit.
DEFAULT_TIMEOUT_SECONDS = 540
FENCE_LINE = re.compile(r"^\s*(?:`{3,}|~{3,})")
PGREP_WORD = re.compile(r"\bpgrep\b([^|;&]*)")
BRACKET_CLASS = re.compile(r"\[[^\]]+\]")
SEARCH_PROGRAMS = {"rg", "grep", "egrep"}
SEARCH_VALUE_FLAGS = {"-e", "-g", "--glob", "--iglob", "-t", "--type", "-T", "--type-not", "-m", "--max-count", "-A",
                      "-B", "-C", "-f", "--file", "-j", "--threads", "-E", "--encoding", "--max-depth", "-d"}
COMMAND_BREAKS = {"|", "||", "&&", ";", "&"}
STATED_IN_COMMAND = re.compile(r"(?:-eq|==?)\s*[\"']?(\d+)\b")
STATED_IN_ITEM = re.compile(r"\b(?:is|are|=|==|equals?|returns?|prints?|outputs?|shows?|gives?|reports?|expects?|"
                            r"expected)\s+(?:exactly\s+)?(\d+)\b", re.IGNORECASE)


class Criterion(NamedTuple):
    label: str
    line: str
    command: str | None
    code_lines: list
    closing_skill: str | None


def self_matching_pgrep(command):
    """The pgrep pattern words when the command runs `pgrep -f` with a pattern that has no `[x]` character class, else
    None. The shell that runs the check has the pattern in its own command line, so it always matches itself."""
    match = PGREP_WORD.search(command)
    if not match:
        return None
    words = match.group(1).split()
    flags = [word for word in words if word.startswith("-")]
    full_match = any(flag == "--full" or (not flag.startswith("--") and "f" in flag) for flag in flags)
    patterns = [word for word in words if not word.startswith("-")]
    if not full_match or not patterns or BRACKET_CLASS.search(" ".join(patterns)):
        return None
    return " ".join(patterns)


def _parse_search_segment(segment):
    """(pattern, ignore_case, fixed) from the arguments of an rg/grep command segment, or None when unsupported."""
    ignore_case = fixed = False
    pattern = None
    index = 0
    while index < len(segment):
        word = segment[index]
        if word in ("-e", "--regexp") and index + 1 < len(segment):
            pattern = segment[index + 1]
            index += 2
            continue
        if word in SEARCH_VALUE_FLAGS:
            index += 2
            continue
        if word.startswith("-") and len(word) > 1:
            letters = word[1:] if not word.startswith("--") else ""
            ignore_case = ignore_case or "i" in letters or word == "--ignore-case"
            fixed = fixed or "F" in letters or word == "--fixed-strings"
            if any(unsupported in letters for unsupported in "UvwxPo") or word in ("--multiline", "--invert-match"):
                return None
        elif pattern is None:
            pattern = word
        index += 1
    return (pattern, ignore_case, fixed) if pattern else None


def search_count_pattern(command):
    """(pattern, ignore_case, fixed) of the first rg or grep in the command when it counts matching lines (`-c`,
    `--count`, or a pipe into `wc -l`), else None. None too for a form the plan's code cannot be matched against."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        words = list(lexer)
    except ValueError:
        return None
    program_index = next((index for index, word in enumerate(words) if word in SEARCH_PROGRAMS), None)
    if program_index is None:
        return None

    segment = []
    for word in words[program_index + 1:]:
        if word in COMMAND_BREAKS:
            break
        segment.append(word)
    counts = any(word == "--count" or re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", word) for word in segment)
    counts = counts or any(words[index] == "wc" and "-l" in words[index + 1:index + 2] for index in range(len(words)))
    if not counts:
        return None
    return _parse_search_segment(segment)


def stated_count(command, item_text):
    """The number the criterion says the count must be: `-eq 3` or `= 3` in the command, else a number after a word
    such as `prints` or `returns` in the item's text. None when it states none."""
    item_wording = script_utils.without_backticked_spans(item_text)
    for text, rule in ((command, STATED_IN_COMMAND), (item_wording, STATED_IN_ITEM)):
        match = rule.search(text)
        if match:
            return int(match.group(1))
    return None


def count_in_code(code_lines, pattern, ignore_case, fixed):
    """How many of the plan's code lines match the pattern, or None when the pattern is not a regex Python reads."""
    needle = re.escape(pattern) if fixed else pattern
    try:
        rule = re.compile(needle, re.IGNORECASE if ignore_case else 0)
    except re.error:
        return None
    return sum(1 for line in code_lines if rule.search(line))


def count_mismatch(command, item_text, code_lines):
    """(stated, from_code) when a count criterion states a number and the plan's code blocks hold a different, non-zero
    number of matching lines; else None. A code count of 0 says only that the counted file is not in the plan."""
    search = search_count_pattern(command)
    stated = stated_count(command, item_text)
    if search is None or stated is None:
        return None
    from_code = count_in_code(code_lines, *search)
    if not from_code or from_code == stated:
        return None
    return stated, from_code


def phase_code_lines(lines, section):
    """The lines inside fenced code blocks of one phase section, fence lines left out."""
    section_lines = lines[section["start"]:section["end"]]
    fenced = script_utils.fenced_line_indexes(section_lines)
    return [line for index, line in enumerate(section_lines)
            if index in fenced and not FENCE_LINE.match(line)]


def criteria_in_plan(lines, repo_dir, plan_name="plan"):
    """A Criterion for each Automated Verification item, in plan order; label is `<phase>.<n>` with n counting from 1
    across the whole plan. Every closing-phase item is returned, carrying its skill; it is not run, because that skill
    checks it from the session's evidence. An item in any other phase is returned only when `runs_no_command` is
    false, and its command is None only when the item names no command that can be parsed. A misworded verification
    heading raises PlanFormatError."""
    spans, _ = plan_format.phase_spans(lines)
    criteria = []
    for phase_id, section in spans:
        skill = plan_format.closing_skill(section["title"])
        section_lines = lines[section["start"]:section["end"]]
        code_lines = phase_code_lines(lines, section)
        rows = plan_format.automated_verification_rows(section_lines, plan_name, section["start"] + 1, strict=True,
                                                       phase=phase_id)
        for _, line in rows:
            label = f"{phase_id}.{len(criteria) + 1}"
            if not skill and plan_format.runs_no_command(line):
                continue
            command = plan_verification.verification_command(line, repo_dir)
            criteria.append(Criterion(label, line, command, code_lines, skill))
    return criteria


def report_result(label, line, command, code_lines, code, output):
    """Print the result of a command that ran. Return whether it needs an answer."""
    judged = item_verdict(command, line, code, output)
    verdict = judged.outcome
    print(f"CHECK {label} {verdict} rc={code} {command}")
    flags = [judged.flag] if judged.flag else []

    pgrep_pattern = self_matching_pgrep(command)
    if pgrep_pattern:
        flags.append(f"pgrep -f matches the shell running the check: pattern {pgrep_pattern!r} is in that shell's "
                     "own command line. Bracket one letter ('[x]yz') or match by name with `pgrep -x`")
    mismatch = count_mismatch(command, plan_format.automated_item_text(line), code_lines)
    if mismatch:
        flags.append(f"count criterion says {mismatch[0]} but the plan's own code blocks give {mismatch[1]}")
    if verdict == "BROKEN":
        flags.append(f"runner reported: {output[-200:]}")
    for flag_text in flags:
        print(f"  FLAG {flag_text}")
    return verdict != "RED" or bool(flags)


def dry_run(plan_path, repo_dir, skipped, timeout, *, scoped_only=False):
    """Run the plan's criteria and print the report. Returns the exit code."""
    lines = plan_path.read_text().splitlines()
    needs_answer = False
    plan_rel = os.path.relpath(plan_path, repo_dir)
    check_environment = gate_env.repo_check_env(repo_dir, plan_rel)
    try:
        criteria = criteria_in_plan(lines, repo_dir, str(plan_path))
    except plan_format.PlanFormatError as error:
        print(error)
        return 1
    deadline = time.monotonic() + timeout
    for label, line, command, code_lines, closing_skill in criteria:
        item_text = plan_format.automated_item_text(line)
        if closing_skill:
            print(f"CHECK {label} CLOSING {closing_skill} {command or item_text[:120]}")
            continue
        if command is None:
            print(f"CHECK {label} UNPARSED {item_text[:120]}")
            needs_answer = True
            continue
        if int(label.split(".")[1]) in skipped:
            print(f"CHECK {label} SKIPPED {command}")
            continue

        if scoped_only and check_scope.runs_whole_check(command, str(repo_dir)):
            print(f"CHECK {label} DEFERRED_FULL {command}")
            continue

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            print(f"CHECK {label} BROKEN {command}")
            print("  FLAG dry-run time budget exhausted; command did not run")
            needs_answer = True
            continue

        # Inside the shared capped slice where the machine has one; run_command takes a list as argv, a string as shell.
        popen_command, _ = memory_cap_scope.shell_popen_args(command)
        code, output = script_utils.run_command(popen_command, repo_dir, timeout=remaining, env=check_environment)
        needs_answer = report_result(label, line, command, code_lines, code, output) or needs_answer
    return 1 if needs_answer else 0


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("plan", type=pathlib.Path)
    parser.add_argument("--repo", type=pathlib.Path, default=pathlib.Path.cwd())
    parser.add_argument("--skip", type=int, action="append", default=[])
    parser.add_argument("--scoped-only", action="store_true",
                        help="leave whole checks to the close check, without rerunning them")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS,
                        help="total check budget in seconds")
    args = parser.parse_args(argv)
    return dry_run(args.plan, args.repo, set(args.skip), args.timeout, scoped_only=args.scoped_only)


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main(sys.argv[1:]))
