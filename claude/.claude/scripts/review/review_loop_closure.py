"""The review loop's class-closure check: the per-path stats of what the fix coder changed, and the model call that
asks whether each fixed finding's class is closed."""

import dataclasses
import pathlib
import re
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib")]
import finding_record
import handback
import script_utils
import source_paths
from reply_json import list_after_last_key
from review_loop_findings import reply_with_one_retry

NO_CLOSURE = "n/a - fixed[] empty"
NO_CLASS_TO_CLOSE = "none - every fixed finding is a comment, docstring, formatting, or test-only change"
TEST_GAP_CLASS = "test-gap"
TEST_GAP_UNCLOSED_REASON = "test-gap finding marked fixed with no test file in the fix diff"
BEHAVIOR_CLASSES = frozenset({
    "bug", "correctness", "security", "perf", handback.PLAN_DRIFT_CLASS, TEST_GAP_CLASS, "weak-assertion",
})
NON_BEHAVIOR_NIT = re.compile(
    r"\b(?:docstring|docstrings|comment|comments|blank[- ]line|blank[- ]lines|"
    r"line[- ]length|line[- ]too[- ]long|whitespace|trailing[- ]space|"
    r"list[- ]separator|separator|formatting|nit)\b",
    re.I,
)


@dataclasses.dataclass
class ClosureState:
    """What the class-closure pass leaves for the outcome builder to read."""

    receipt: str = NO_CLOSURE
    open_classes: list = dataclasses.field(default_factory=list)  # the members the repair pass left unfixed
    left_alone: list = dataclasses.field(default_factory=list)  # members that read the value for another purpose


OPEN_KEY = re.compile(r'"open"\s*:\s*(?=\[)')
LEFT_ALONE_KEY = re.compile(r'"left_alone"\s*:\s*(?=\[)')
RECEIPT_KEY = re.compile(r'^"receipt"\s*:\s*')

CLOSURE_RULES = (
    'For each finding in fixed[], ask whether it is class-shaped: one member of an enumerable set of '
    'ways the same mistake can occur. Two shapes qualify:\n'
    '- Enumerable exit/branch space: the fix touched one of N exits, cases, or branches, and the other '
    'N-1 were never re-read. Close it by re-enumerating them and stating where each one lands.\n'
    '- Proxy predicate: the fix removed a cheap check standing in for the property actually needed. '
    'Close it by naming the other members that proxy was covering for.\n'
    'Before you call a member open, say what it reads the value for, next to what the fixed line reads it for. '
    'A member that reads the value for a different purpose than the fixed line is not in the class: leave it, and '
    'list it under left_alone with that purpose. Never list it as open.\n'
    'Work from the fix diff files; read a repo file only to see a member the diff does not show. If a fixed finding '
    'is class-shaped and the class is NOT closed (some member still has the defect), list those members '
    'as open findings, each with file and line and the one correction. You may not edit files.'
)

# One entry per path a coder call changed: {"path", "added", "removed", "diff_file"}. Feeds the class-closure check,
# which names the diff files in its prompt and never inlines their text.
FIX_DIFF_STATS = []
# Folders whose files a tool regenerates: a closure call has no reason to read their diffs.
GENERATED_DIRS = ("generated",)


def is_generated_path(path):
    """Whether the path sits under a folder a tool regenerates."""
    return any(part in GENERATED_DIRS for part in pathlib.PurePosixPath(path).parts[:-1])


def diff_stat_lines(stats):
    """One line per changed path: its path, lines added and removed, and the file holding its diff."""
    lines = []
    for stat in stats:
        counts = f"+{stat['added']} -{stat['removed']}"
        if is_generated_path(stat["path"]):
            lines.append(f"- {stat['path']} ({counts}): regenerated, do not read")
        else:
            lines.append(f"- {stat['path']} ({counts}): {stat['diff_file']}")
    return lines


def held_clause(held_texts, ruled_texts):
    """The receipt's tail naming the class members skipped because another session holds their file, and those skipped
    because the user ruled their file out of scope; empty when none."""
    clause = ""
    if held_texts:
        clause += "; skipped, held by another session: " + "; ".join(held_texts)
    if ruled_texts:
        clause += "; skipped, ruled out of scope by the user: " + "; ".join(ruled_texts)
    return clause


def reverted_clause(reverted_texts):
    """The receipt's tail naming the class members whose fix was an approval-only edit the loop reverted; empty when
    none."""
    if not reverted_texts:
        return ""
    return ("; filed as an approval ask unless it repeats one the session rejected, their fix was an approval-only "
            "edit the loop reverted: "
            + "; ".join(reverted_texts))


def receipt_after_class_repair(closed_members, held_texts, ruled_texts, reverted_texts=()):
    """The closure receipt once the class-fix coder changed a file, or when every member it was sent was reverted.
    It names only the members sent to the coder, so members skipped as held or ruled out are not claimed fixed, and
    it claims no fix when every sent member was reverted. It replaces the check's receipt, whose prose still calls
    the sent members open."""
    if not closed_members:
        return ("the class repair fixed none of the class members the closure check found open"
                + held_clause(held_texts, ruled_texts) + reverted_clause(reverted_texts))
    return ("the class repair fixed these class members the closure check found open: " + "; ".join(closed_members)
            + held_clause(held_texts, ruled_texts) + reverted_clause(reverted_texts))


def receipt_all_held(held_texts, ruled_texts):
    """The closure receipt when every open class member is in a held or ruled-out file, so no coder ran."""
    return ("every open class member is in a file another session holds or the user ruled out of scope, so none went "
            "to a coder" + held_clause(held_texts, ruled_texts))


def receipt_still_open(open_texts, held_texts, ruled_texts, reverted_texts=()):
    """The closure receipt when the class repair changed nothing. The check's receipt names the skipped members as
    open, so it is rebuilt from the members that stay open. With none left open, every sent member was reverted."""
    if not open_texts:
        return receipt_after_class_repair([], held_texts, ruled_texts, reverted_texts)
    return ("class members still open, the class repair changed nothing: " + "; ".join(open_texts)
            + held_clause(held_texts, ruled_texts) + reverted_clause(reverted_texts))


def is_test_gap(finding):
    """Whether any part of a parsed finding is tagged test-gap."""
    return any(part.finding_class == TEST_GAP_CLASS for part in finding.each_part)


def is_non_behavior_part(part, diff_has_test_file):
    """Whether one finding part has no behavior-code class to close: docs, a test-only path, a test-gap satisfied by
    a test file in the fix diff, or a comment/docstring/formatting nit not tagged as a behavior defect."""
    if part.finding_class == handback.DOCS_CLASS:
        return True
    if part.path and source_paths.is_test_path(part.path):
        return True
    if part.finding_class == TEST_GAP_CLASS and diff_has_test_file:
        return True
    return part.finding_class not in BEHAVIOR_CLASSES and bool(NON_BEHAVIOR_NIT.search(part.text))


def is_non_behavior_finding(finding, diff_has_test_file):
    """Whether every part of a parsed finding is non-behavior."""
    return all(is_non_behavior_part(part, diff_has_test_file) for part in finding.each_part)


def closure_check(repo, out, fixed, claude_call):
    """The closure call's receipt, open findings and the members it left alone. `claude_call` is the loop's model
    step."""
    if not fixed:
        return {"receipt": NO_CLOSURE, "open": [], "left_alone": []}
    diff_has_test_file = any(source_paths.is_test_path(stat["path"]) for stat in FIX_DIFF_STATS)
    parsed_fixed = [finding_record.parse_finding(text) for text in fixed]
    unclosed = [
        f"{finding.text} - {TEST_GAP_UNCLOSED_REASON}"
        for finding in parsed_fixed
        if is_test_gap(finding) and not diff_has_test_file
    ]
    needs_closure = [
        finding.text
        for finding in parsed_fixed
        if not (is_test_gap(finding) and not diff_has_test_file)
        and not is_non_behavior_finding(finding, diff_has_test_file)
    ]
    if not needs_closure:
        receipt = TEST_GAP_UNCLOSED_REASON if unclosed else NO_CLASS_TO_CLOSE
        return {"receipt": receipt, "open": unclosed, "left_alone": []}
    prompt = (
        f"Repo root: {repo}\n\n{CLOSURE_RULES}\n\nfixed[]:\n" + "\n".join(f"- {item}" for item in needs_closure)
        + f"\n\nWhat the coder changed, one diff file per path under {out / 'fix-diffs'} (path, lines added and "
        "removed, diff file). Read only the diff files for paths a fixed[] finding names; never read a path marked "
        "regenerated.\n" + "\n".join(diff_stat_lines(FIX_DIFF_STATS))
        + '\n\nEnd your reply with one JSON object: {"receipt": "<the enumeration, or none plus each fixed finding '
        'and why it fits neither shape>", "open": ["<file:line - defect - correction>", ...], '
        '"left_alone": ["<file:line - what it reads the value for>", ...]}. "open" is empty when every class is '
        'closed; "left_alone" is empty when no member was left alone. It must parse as JSON: escape every double '
        'quote inside the receipt as \\".'
    )
    parsed = reply_with_one_retry(claude_call, "class-closure", prompt, repo, out, ("open",),
                                  '{"receipt": .., "open": [..], "left_alone": [..]}', recover=closure_from_open_list,
                                  problem=repaired_closure_problem, model="sonnet", tools="Read,Grep")
    return {"receipt": str(parsed.get("receipt", "")), "open": unclosed + parsed["open"],
            "left_alone": parsed.get("left_alone", [])}


FILE_KEYS = ("file", "path")
PURPOSE_KEYS = ("purpose", "reason", "reads", "why", "what")


def member_object_text(member):
    """One string from an object a reply gave for a class member: `<file>[:<line>] - <details>` when the object
    names a file, the details alone when it does not. The purpose is the first of PURPOSE_KEYS the object holds;
    every other key follows as `key: value`."""
    file_key = next((key for key in FILE_KEYS if key in member), None)
    purpose_key = next((key for key in PURPOSE_KEYS if key in member), None)
    location = str(member[file_key]) if file_key else ""
    if location and "line" in member:
        location += f":{member['line']}"
    used = {file_key, purpose_key}
    if location:
        used.add("line")
    details = [str(member[purpose_key])] if purpose_key else []
    details += [f"{key}: {value}" for key, value in member.items() if key not in used]
    if not location:
        return "; ".join(details)
    return f"{location} - {'; '.join(details)}" if details else location


def repair_member_objects(parsed):
    """Replace, in place, each object entry of `left_alone`, and each object entry of `open` that has a `file` key,
    with its one-string form. Any other entry stays as the reply gave it, for repaired_closure_problem to judge."""
    for key, needs_file in (("left_alone", False), ("open", True)):
        members = parsed.get(key)
        if not isinstance(members, list):
            continue
        for index, member in enumerate(members):
            if isinstance(member, dict) and (not needs_file or "file" in member):
                members[index] = member_object_text(member)


def repaired_closure_problem(parsed):
    """Repairs `parsed` in place, then judges it: a sentence naming the first of `open` and `left_alone` that the
    reply holds and that is not a list of non-blank strings; None when both are fine."""
    repair_member_objects(parsed)
    entry_shapes = {"open": "<file>:<line> - <defect> - <correction>", "left_alone": "<file>:<line> - <purpose>"}
    for key, shape in entry_shapes.items():
        if key in parsed and not script_utils.is_nonblank_string_list(parsed[key]):
            return f"'{key}' must be a list of non-blank strings, each one string \"{shape}\""
    return None


def closure_from_open_list(reply):
    """The receipt, open list and left-alone list of a closure reply whose object does not decode, as when the
    receipt holds a raw double quote: decodes the lists after the last `"open": [` and the last `"left_alone": [`,
    and keeps the text after the `"receipt":` key, without its wrapping quotes, as the receipt. The left-alone
    list is empty when its key is absent. The receipt text stops at whichever of the last `open` key and the last
    `left_alone` key comes first after it. None when no open list decodes or the left-alone list is present and
    does not decode."""
    open_found, parsed_open, open_key_start = list_after_last_key(reply, OPEN_KEY)
    if not open_found or parsed_open is None:
        return None

    left_alone_found, left_alone, left_alone_key_start = list_after_last_key(reply, LEFT_ALONE_KEY)
    if left_alone_found and left_alone is None:
        return None

    receipt_start = reply.rfind('"receipt"', 0, open_key_start)
    receipt_end = open_key_start
    if left_alone_found and receipt_start < left_alone_key_start < open_key_start:
        receipt_end = left_alone_key_start
    receipt_text = RECEIPT_KEY.sub("", reply[receipt_start:receipt_end]) if receipt_start >= 0 else ""
    receipt = receipt_text.strip().rstrip(",").strip()
    if len(receipt) > 1 and receipt.startswith('"') and receipt.endswith('"'):
        receipt = receipt[1:-1]

    return {"receipt": receipt, "open": parsed_open, "left_alone": left_alone if left_alone_found else []}
