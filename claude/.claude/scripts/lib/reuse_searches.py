"""Reuse Map searches: the search each new unit's Reuse Map line ran, rerun and compared.

A new unit's line in a plan's `## Reuse Map` reads

    - New `<name>`: <why no listed unit covers it>. Searched: `rg <args>` → <N> hits

where N is the number of lines the search prints. The check reruns the search from the repo root, with the plan file
left out, and fails a line whose count differs, whose search is not one `rg` call, or whose patterns all hold the
unit's name.
"""
import os
import pathlib
import re
import subprocess
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent)]
import script_utils
from shell_command import resolved_command_words

REUSE_MAP_HEADING = "Reuse Map"
NEW_UNIT_LINE = re.compile(r"^\s*[-*]\s+New\s+`([^`]+)`")
SEARCH_LINE = re.compile(r"Searched:\s*`([^`]+)`\s*(?:→|->)\s*(\d+)\s+hits?\b")
SEARCH_FORM = "- New `<name>`: <why>. Searched: `rg <args>` → <N> hits"
PATTERN_FLAGS = frozenset({"-e", "--regexp"})
VALUE_FLAGS = frozenset({"-g", "--glob", "--iglob", "-t", "--type", "-T", "--type-not", "-A", "-B", "-C", "-m",
                         "--max-count", "-M", "--max-columns", "-j", "--threads", "-f", "--file", "--max-depth",
                         "-d", "--sort", "--sortr", "--encoding", "-E"})
BANNED_FLAG_PREFIXES = ("--pre",)
SEARCH_TIMEOUT_SECONDS = 60


def search_patterns(words, repo_dir):
    """The pattern words of an `rg` call: every -e value, else the operands that name no existing path."""
    patterns, operands = [], []
    index = 1
    while index < len(words):
        word = words[index]
        if word in PATTERN_FLAGS and index + 1 < len(words):
            patterns.append(words[index + 1])
            index += 2
            continue
        if word in VALUE_FLAGS:
            index += 2
            continue
        if not word.startswith("-") and not (repo_dir / word).exists():
            operands.append(word)
        index += 1
    return patterns or operands


def search_hits(words, repo_dir, plan_rel):
    """The number of lines the search prints with the plan file left out, or an error text."""
    command = [words[0], f"--glob=!{plan_rel}", *words[1:]] if plan_rel else words
    try:
        finished = subprocess.run(command, cwd=repo_dir, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                  timeout=SEARCH_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError) as error:
        return f"the search did not run: {error}"
    if finished.returncode > 1:
        return f"rg failed: {finished.stderr.strip()}"
    return len([line for line in finished.stdout.splitlines() if line.strip()])


def search_failure(name, line, repo_dir, plan_rel):
    # The failure text of one new unit's line, or None when its search holds.
    search = SEARCH_LINE.search(line)
    if search is None:
        return f"New unit `{name}` has no search line. Expected form: {SEARCH_FORM}"

    command_text, claimed = search.group(1), int(search.group(2))
    commands = resolved_command_words(command_text)
    if len(commands) != 1 or not commands[0] or commands[0][0] != "rg":
        return f"New unit `{name}`: the search must be one `rg` call, not `{command_text}`."
    words = commands[0]
    if any(word.startswith(BANNED_FLAG_PREFIXES) for word in words):
        return f"New unit `{name}`: the search may not run a preprocessor (`--pre`)."
    patterns = search_patterns(words, repo_dir)
    if not patterns or all(name.lower() in pattern.lower() for pattern in patterns):
        return f"New unit `{name}`: search by what the unit does, not only by its name: `{command_text}`."

    hits = search_hits(words, repo_dir, plan_rel)
    if isinstance(hits, str):
        return f"New unit `{name}`: {hits}"
    if hits != claimed:
        return f"New unit `{name}`: the line says {claimed} hits, the rerun of `{command_text}` prints {hits}."
    return None


def search_failures(plan_lines, plan_path, repo_dir):
    """One row per new unit in the plan's Reuse Map whose search is missing, malformed or does not match its rerun."""
    repo_dir = pathlib.Path(repo_dir)
    plan_abs = pathlib.Path(plan_path).resolve()
    plan_rel = os.path.relpath(plan_abs, repo_dir.resolve()) if plan_abs.is_relative_to(repo_dir.resolve()) else ""
    rows = []
    for index in script_utils.heading_section_indexes(plan_lines, REUSE_MAP_HEADING):
        line = plan_lines[index]
        unit = NEW_UNIT_LINE.match(line)
        if unit is None:
            continue
        failure = search_failure(unit.group(1), line, repo_dir, plan_rel)
        if failure:
            rows.append(f"{plan_path}:{index + 1}: {failure}")
    return rows
