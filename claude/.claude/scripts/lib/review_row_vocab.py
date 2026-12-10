"""review_row_vocab.py: the allowed values of a review finding's level, rule_id and class, the lanes and scopes a
review loop takes, and the result words of its rows. Imports only review_scope_names, the owner of the scope words.
Owner of the review-row vocabulary. Import it; never list these values again.

  review_row_vocab.py check KEY=VALUE ...   exit 0 when every value is valid, else 1 with one stderr line per bad field
"""

import pathlib
import re
import sys

from review_scope_names import SCOPE_BRANCH_EXIT, SCOPE_PHASE, SCOPE_STANDALONE

MUST_FIX = "must-fix"
SHOULD_FIX = "should-fix"
NIT = "nit"
LEVELS = (MUST_FIX, SHOULD_FIX, NIT)

FINDING_CLASSES = (
    "bug", "smell", "duplication", "complexity", "plan-drift", "test-gap", "weak-assertion", "security", "perf",
    "correctness", "docs", "other",
)

PACKS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "_shared" / "severity-packs"
CORE_SOURCE = "core"
RULE_SOURCES = (CORE_SOURCE, *sorted(pack.stem for pack in PACKS_DIR.glob("*.md")))


def defined_rules(source):
    path = PACKS_DIR.parent / "severity-core.md" if source == CORE_SOURCE else PACKS_DIR / f"{source}.md"
    pattern = rf"^- ({re.escape(source)}:(?:[MS][1-9][0-9]*|N)) "
    return re.findall(pattern, path.read_text(encoding="utf-8"), re.MULTILINE)


RULE_IDS = set().union(*(defined_rules(source) for source in RULE_SOURCES))
RULE_ID_PATTERN = "^(" + "|".join(sorted(RULE_IDS)) + ")$"


LANES = ("eng-spec", "code", "verify", "stage", "test-audit", "none")

SCOPES = (SCOPE_PHASE, SCOPE_BRANCH_EXIT, SCOPE_STANDALONE)

RESULT_NEEDS_CHANGES = "NEEDS CHANGES"
RESULT_PASS_WITH_WARNINGS = "PASS WITH WARNINGS"
RESULT_PASS = "PASS"
RESULT_NOT_DISPATCHED = "NOT DISPATCHED"

LEVEL_KEY = "level"
RULE_ID_KEY = "rule_id"
CLASS_KEY = "class"
ENUM_FIELDS = {LEVEL_KEY: LEVELS, CLASS_KEY: FINDING_CLASSES}
CHECK_FAILED = 1


def field_problem(key, value):
    """A message naming the field and its allowed form when `value` is not valid for `key`, else None."""
    if key in ENUM_FIELDS:
        allowed = ENUM_FIELDS[key]
        if value in allowed:
            return None
        return f"{key} {value!r} is not one of {', '.join(allowed)}"
    if key == RULE_ID_KEY:
        if isinstance(value, str) and value in RULE_IDS:
            return None
        return f"{key} {value!r} is not a defined rule ID"
    return f"{key} is not a field with a checked vocabulary ({LEVEL_KEY}, {RULE_ID_KEY}, {CLASS_KEY})"


def check_pairs(pairs):
    """The problem lines for the `key=value` words in `pairs`; a word with no `=` is its own problem."""
    problems = []
    for pair in pairs:
        key, separator, value = pair.partition("=")
        if not separator:
            problems.append(f"{pair!r} is not KEY=VALUE")
            continue
        problem = field_problem(key, value)
        if problem:
            problems.append(problem)
    return problems


def main(argv=None):
    words = sys.argv[1:] if argv is None else argv
    if not words or words[0] != "check" or len(words) < 2:
        print("usage: review_row_vocab.py check KEY=VALUE ...", file=sys.stderr)
        return 2
    problems = check_pairs(words[1:])
    for problem in problems:
        print(problem, file=sys.stderr)
    return CHECK_FAILED if problems else 0


if __name__ == "__main__":
    sys.exit(main())
