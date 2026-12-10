"""domain_language.py: the plan's domain-language format: the form of a word ruling line, its check, and the check
of a spec's `## Domain Language` section. Both checks run only in a repo that tracks a glossary, and neither reads it.

A word ruling is one line in the plan's `## Plan Deviations` section or in `03-decisions.md` beside the plan:

    Word ruling by <who> at <YYYY-MM-DD>: use `<word>`, not `<retired>`[, `<retired>`...][ in output]
"""
import pathlib
import re

import plan_format
import script_utils
import standing_rulings

GLOSSARY_PATHSPEC = ":(icase,glob)**/glossary.md"
CONTRACT_HEADING = "Domain Language"
WORD_RULING_FORM = ("Word ruling by <who> at <YYYY-MM-DD>: use `<word>`, not `<retired>`[, `<retired>`...]"
                    "[ in output]")
WORD_RULING_START = re.compile(r"^\s*(?:[-*]\s+)?Word ruling\b")
WORD_RULING_LINE = re.compile(
    r"^\s*(?:[-*]\s+)?Word ruling by \S.*? at \d{4}-\d\d-\d\d: "
    r'use `[^`"“”]+`, not `[^`"“”]+`(?:, `[^`"“”]+`)*'
    r"(?: in output)?\s*\.?\s*$")
TABLE_SEPARATOR = re.compile(r"^\|[\s:|-]+\|?\s*$")
NONE_LINE = re.compile(r"^\s*(?:[-*]\s+)?None:\s*\S")
CONTRACT_HEADING_LINE = re.compile(rf"^#{{1,6}}\s+{CONTRACT_HEADING}\s*$")


def tracked_glossaries(repo):
    """The repo-relative paths of the glossary files `repo` tracks, as a list; [] for no repo or none."""
    if repo is None:
        return []
    listing = script_utils.git_output(repo, "ls-files", "-z", "--", GLOSSARY_PATHSPEC) or ""
    return [path for path in listing.split("\0") if path]


def ruling_line_failures(source):
    """The failure row (`<file>:<line>: ...`) of each line of `source` (standing_rulings.RulingSource) that starts
    `Word ruling` and does not match the form."""
    rows = []
    for number, line in standing_rulings.lines_starting(source.lines, WORD_RULING_START, source.indexes):
        if WORD_RULING_LINE.match(line):
            continue
        rows.append(f"{source.name}:{number}: a word ruling line reads {line.strip()[:100]!r}; expected "
                    f"`{WORD_RULING_FORM}`")
    return rows


def word_ruling_failures(plan_path):
    """The failure rows of the word ruling lines in the plan at `plan_path` and in its `03-decisions.md`; [] when the
    plan's repo tracks no glossary."""
    plan = pathlib.Path(plan_path)
    if not tracked_glossaries(plan_format.repo_root_for_plan(plan)):
        return []
    rows = []
    for source in standing_rulings.ruling_sources(plan):
        rows += ruling_line_failures(source)
    return rows


def table_blocks(lines):
    """The tables of `lines`, each a list of its rows (header first), a row being one line that starts with `|`."""
    blocks = []
    current = []
    for line in lines:
        if line.lstrip().startswith("|"):
            current.append(line.strip())
            continue
        if current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def contract_section_has_content(lines, indexes):
    """True when the section lines at `indexes` hold a table with a data row, or a `None: <reason>` line."""
    section = [lines[index] for index in indexes if not lines[index].lstrip().startswith("<!--")]
    if any(NONE_LINE.match(line) for line in section):
        return True
    for block in table_blocks(section):
        rows = [row for row in block if not TABLE_SEPARATOR.match(row)]
        if len(rows) >= 2:
            return True
    return False


def contract_heading_number(plan_lines):
    """The 1-based line of the `## Domain Language` heading, or 1 when the plan has none."""
    for index, line in enumerate(plan_lines):
        if CONTRACT_HEADING_LINE.match(line):
            return index + 1
    return 1


def contract_section_failure(plan_lines, plan_path):
    """The failure row for a spec whose `## Domain Language` section is missing or empty, or None. Only a
    `spec.md` in a repo that tracks a glossary is checked."""
    plan = pathlib.Path(plan_path)
    if plan.name != plan_format.SPEC_FILE_NAME:
        return None
    if not tracked_glossaries(plan_format.repo_root_for_plan(plan)):
        return None
    indexes = script_utils.heading_section_indexes(plan_lines, CONTRACT_HEADING)
    if contract_section_has_content(plan_lines, indexes):
        return None
    number = contract_heading_number(plan_lines)
    return (f"{plan_path}:{number}: the spec needs a `## {CONTRACT_HEADING}` section with a table row per domain "
            "concept (word, retired words, word in output, contract-bound keys) or a `None: <reason>` line")
