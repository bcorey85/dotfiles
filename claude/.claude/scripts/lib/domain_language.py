"""domain_language.py: the plan's domain-language format: the form of a word ruling line, its check, and the check
of a spec's `## Domain Language` section. Both checks run only in a repo that tracks a glossary, and neither reads it.

    python3 ~/.claude/scripts/lib/domain_language.py <plan>

Print the plan's domain language and word rulings for a coder, or nothing when neither exists.

A word ruling is one line in the plan's `## Plan Deviations` section or in `03-decisions.md` beside the plan:

    Word ruling by <who> at <YYYY-MM-DD>: use `<word>`[, not `<retired>`[, `<retired>`...]][ in output]
"""
import pathlib
import re

import plan_format
import script_utils
import standing_rulings
from markdown_tables import TABLE_SEPARATOR, table_blocks

GLOSSARY_PATHSPEC = ":(icase,glob)**/glossary.md"
CONTRACT_HEADING = "Domain Language"
WORD_RULING_FORM = ("Word ruling by <who> at <YYYY-MM-DD>: use `<word>`[, not `<retired>`[, `<retired>`...]]"
                    "[ in output]")
WORD_RULING_START = re.compile(r"^\s*(?:[-*]\s+)?Word ruling\b")
WORD_RULING_LINE = re.compile(
    r"^\s*(?:[-*]\s+)?Word ruling by \S.*? at \d{4}-\d\d-\d\d: "
    r'use `[^`"“”]+`(?:, not `[^`"“”]+`(?:, `[^`"“”]+`)*)?'
    r"(?: in output)?\s*\.?\s*$")
NONE_LINE = re.compile(r"^\s*(?:[-*]\s+)?None:\s*\S")


def tracked_glossaries(repo):
    """The repo-relative paths of the glossary files `repo` tracks, as a list; [] for no repo or none."""
    if repo is None:
        return []
    listing = script_utils.git_output(repo, "ls-files", "-z", "--", GLOSSARY_PATHSPEC) or ""
    return [path for path in listing.split("\0") if path]


def word_rulings(source):
    """Return the word rulings and format errors in one ruling source, excluding fenced examples."""
    rulings = []
    failures = []
    fenced = script_utils.fenced_line_indexes(source.lines)
    for number, line in source.lines_starting(WORD_RULING_START):
        if number - 1 in fenced:
            continue
        if WORD_RULING_LINE.match(line):
            rulings.append(f"{pathlib.Path(source.name).name}:{number}: {line.strip()}")
        else:
            failures.append(f"{source.name}:{number}: a word ruling line reads {line.strip()[:100]!r}; expected "
                            f"`{WORD_RULING_FORM}`")
    return rulings, failures


def contract_lines(lines):
    """The same plan section for the plan check and coder, without fenced examples or template comments."""
    indexes = script_utils.heading_section_indexes(lines, CONTRACT_HEADING)
    fenced = script_utils.fenced_line_indexes(lines)
    return [lines[i] for i in indexes if i not in fenced and not lines[i].lstrip().startswith("<!--")]


def contract_section_has_content(section):
    """True for a table with a data row or a `None: <reason>` line."""
    if any(NONE_LINE.match(line) for line in section):
        return True
    for block in table_blocks(section):
        rows = [row for row in block if not TABLE_SEPARATOR.match(row)]
        if len(rows) >= 2:
            return True
    return False


def contract_heading_number(plan_lines):
    """The 1-based line of the `## Domain Language` heading, or 1 when the plan has none."""
    fenced = script_utils.fenced_line_indexes(plan_lines)
    for index, line in enumerate(plan_lines):
        if index in fenced:
            continue
        heading = script_utils.MARKDOWN_HEADING.match(line)
        if heading and heading.group(2).strip() == CONTRACT_HEADING:
            return index + 1
    return 1


def contract_section_failure(plan_lines, plan):
    """The failure row for a spec whose `## Domain Language` section is missing or empty, or None."""
    if plan.name != plan_format.SPEC_FILE_NAME:
        return None
    if contract_section_has_content(contract_lines(plan_lines)):
        return None
    number = contract_heading_number(plan_lines)
    return (f"{plan}:{number}: the spec needs a `## {CONTRACT_HEADING}` section with a table row per domain "
            "concept (Concept, Use, Retired, Output word, Contract-bound keys) or a `None: <reason>` line")


def coder_requirements(plan):
    """The same terms for every phase, including later rulings but not the rest of the decision log."""
    if not plan.is_file():
        raise plan_format.PlanFormatError(f"{plan}: expected a plan file")
    sources = standing_rulings.ruling_sources(plan)
    terms = contract_lines(sources[0].lines)
    for source in reversed(sources):  # Decision log first, then any deviations made during implementation.
        rulings, failures = word_rulings(source)
        if failures:
            raise plan_format.PlanFormatError("\n".join(failures))
        terms.extend(rulings)
    text = "\n".join(terms).strip()
    return f"{CONTRACT_HEADING} (binding terms, not commands):\n{text}" if text else ""


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Print the plan's domain language and word rulings for the coder.")
    parser.add_argument("plan", type=pathlib.Path)
    args = parser.parse_args()
    try:
        requirements = coder_requirements(plan_format.plan_file_of(args.plan))
    except (OSError, plan_format.PlanFormatError) as error:
        parser.error(str(error))
    if requirements:
        print(requirements)
