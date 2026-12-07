"""review_loop_plan.py: the files a scripted review loop reviews, the lines its change adds, and which reviewers go
out in each round."""
import json
import pathlib
from collections import Counter

import change_removal
import fix_churn
import numstat
import path_summary
import plan_format
import script_utils
import source_paths
import worktree_snapshot
from coder_report import SKIPPED_MARKER

LARGE_ADDED_LINES = source_paths.LARGE_ADDED_LINES
LENS_SPLIT_MIN_LINES = 10
LENS_A = ("Own state and lifecycle: UI state while an action is pending, after close or cancel, and on re-open; "
          "stale async results arriving late; cache invalidation after writes. Trace each changed handler through "
          "every state it can be entered from.")
LENS_B = ("Own inputs and surfaces: edge inputs (empty, zero, huge, malformed, duplicate); layout, CSS and "
          "accessibility of every changed element; contracts with unchanged code the change reuses or sits next to. "
          "Read the whole enclosing function and every unchanged helper the change calls.")
BACKEND_LENS_A = ("Own callers, state and failure paths: state transitions across retries, partial writes, or "
                  "cancellation; stale async or cached results; error handling and resource cleanup. Trace each "
                  "changed handler or function through every caller and failure path it can be entered from.")
BACKEND_LENS_B = ("Own inputs, data and contracts: edge inputs (empty, zero, huge, malformed, duplicate); "
                  "data-shape, schema and boundary assumptions; contracts with unchanged code the change reuses "
                  "or sits next to. Read the whole enclosing function and every unchanged helper the change calls.")
# The [added, status] of a named file that has no change in the review's range.
UNCHANGED_ENTRY = (0, "M")


def scope(repo):
    """{path: [added, status]} for the working tree against HEAD, untracked files included."""
    files = {}
    for path, change in worktree_snapshot.working_tree_changes(repo).items():
        status = change["code"].strip()
        files[path] = [change["added"], "??" if status == "??" else status[0]]
    return files


def base_scope(repo, base):
    """{path: [added, status]} for the working tree against the base commit, commits since it and untracked files
    included."""
    numstat_text = script_utils.git_output(repo, "diff", "--numstat", "-z", "--no-renames", base)
    status_text = script_utils.git_output(repo, "diff", "--name-status", "-z", "--no-renames", base)
    if numstat_text is None or status_text is None:
        raise RuntimeError(f"`git diff {base}` failed in {repo}")

    counts = numstat.changed_lines_by_path(numstat_text)
    fields = status_text.split("\0")
    files = {}
    for status, path in zip(fields[0::2], fields[1::2], strict=False):
        if path:
            files[path] = [counts.get(path, (0, 0))[0], status[0]]
    for path, entry in scope(repo).items():
        if entry[1] == "??":
            files[path] = entry
    return files


def changed_files_since(repo, start):
    """(files, origins, base) for the working tree against the commit `start`: the changed files, the rename origin of
    each, and the revision the lines are measured against. A HEAD still at `start`, or a `start` of None, diffs against
    HEAD with renames followed; a HEAD that moved diffs against `start` itself."""
    head = script_utils.head_commit(repo)
    if start is None or head == start:
        return scope(repo), worktree_snapshot.status_entries(repo)[1], "HEAD"
    return base_scope(repo, start), {}, start


def counted_texts(repo, paths):
    """{path: text of the file now} for each of `paths` that counts toward size; a missing file reads as empty."""
    texts = {}
    for path in paths:
        if not source_paths.counts_toward_size(path):
            continue

        target = pathlib.Path(repo) / path
        texts[path] = target.read_text(errors="replace") if target.is_file() else ""
    return texts


def lines_added_since(repo, changes):
    """{path: Counter of the source lines the working tree adds to the base of `changes`} (the result of
    `changed_files_since`), for the files that count toward size. A HEAD that moved diffs against the loop's start
    commit, so lines committed since then still count as added."""
    files, origins, base = changes

    added_by_file = {}
    for path, tree_text in counted_texts(repo, files).items():
        base_path = origins.get(path, path)
        base_text = script_utils.git_output(repo, "show", f"{base}:{base_path}") or ""
        added = change_removal.added_lines(base_text, tree_text, path)
        if added:
            added_by_file[path] = added
    return added_by_file


class ChangeUnderReview:
    """The lines the working tree adds when the loop starts, measured against the commit HEAD names then. The loop
    reads `removal` after every coder pass; a commit made while the loop runs leaves that base where it was."""

    def __init__(self, repo):
        self.repo = repo
        self.start = script_utils.head_commit(repo)
        changes = changed_files_since(repo, self.start)
        self.added = lines_added_since(repo, changes)
        self.start_texts = counted_texts(repo, changes[0])

    @classmethod
    def from_saved(cls, repo, start, added, start_texts):
        """The change as a loop measured it at its start and saved it, read back without measuring again."""
        change = cls.__new__(cls)
        change.repo = repo
        change.start = start
        change.added = added
        change.start_texts = start_texts
        return change

    def start_text(self, path):
        """The text `path` held when the loop started; a file the start commit lacks reads as empty."""
        before_text = self.start_texts.get(path)
        if before_text is not None:
            return before_text
        return script_utils.git_output(self.repo, "show", f"{self.start}:{path}") or ""

    def fix_line_changes(self, changes):
        """({path: Counter} of the source lines the tree holds now that it did not hold when the loop started,
        Counter of the source lines it held then and no longer holds, over all files)."""
        added_by_file = {}
        dropped = Counter()
        # A file a pass put back to the base drops out of the changed files, so the files of the start count too.
        files = changes[0].keys() | self.start_texts.keys()
        for path, now_text in counted_texts(self.repo, sorted(files)).items():
            before_text = self.start_text(path)
            dropped += change_removal.added_lines(now_text, before_text, path)
            added = change_removal.added_lines(before_text, now_text, path)
            if added:
                added_by_file[path] = added
        return added_by_file, dropped

    def removal(self):
        """Returns (removed, written). `removed` is {path: count} of the added lines the tree no longer adds.
        `written` is the number of those lines the fix passes wrote again as near copies, and is 0 while the raw
        removal is below the gutted threshold. A line a
        fix pass added to any file, even one that already held the same line, is kept. A line a pass moved
        unchanged, a rename included, is not a new line."""
        changes = changed_files_since(self.repo, self.start)
        now_added = lines_added_since(self.repo, changes)
        fix_added, dropped = self.fix_line_changes(changes)
        lost_by_file = change_removal.lost_lines_by_file(self.added, now_added, fix_added)
        removed = change_removal.lost_counts(lost_by_file)
        if not change_removal.is_gutted(self.added, removed):
            return removed, 0
        lost_lines = sum(lost_by_file.values(), Counter())
        all_fix_added = sum(fix_added.values(), Counter())
        written = all_fix_added - dropped
        return removed, change_removal.rewritten_count(lost_lines, written)


def review_files(repo, base="", only=()):
    """The files under review: the working tree against HEAD, or against `base` when one is given. With `only`, just
    those paths, each with its entry in that range or UNCHANGED_ENTRY."""
    files = base_scope(repo, base) if base else scope(repo)
    if not only:
        return files
    return {path: files.get(path, list(UNCHANGED_ENTRY)) for path in only}


class LensOwned(list):
    """The files a reviewer owns, plus the one lens line its dispatch prompt carries."""

    def __init__(self, paths, lens):
        super().__init__(paths)
        self.lens = lens


def should_split_lenses(files, code_owned, added):
    """Whether round one splits code review across two lensed reviewers: multiple files, at least
    LENS_SPLIT_MIN_LINES added counted source lines, and not a docs-only diff."""
    if len(files) <= 1 or len(code_owned) <= 1:
        return False
    if added < LENS_SPLIT_MIN_LINES:
        return False
    return not all(source_paths.is_doc_path(path) for path in code_owned)


def lens_kind(paths):
    """`ui`, `backend` or `mixed`, read from the counted non-doc paths; with none, from every path."""
    deciding = [path for path in paths if source_paths.counts_toward_size(path) and not source_paths.is_doc_path(path)]
    deciding = deciding or paths
    kinds = {"ui" if source_paths.is_ui_path(path) else "backend" for path in deciding}
    if len(kinds) > 1:
        return "mixed"
    return kinds.pop()


def lenses_for_paths(paths):
    """The two code-reviewer lenses for `paths`, by their `lens_kind`. On a mixed diff each lens names the UI files,
    so every file gets its own kind's lens."""
    kind = lens_kind(paths)
    if kind == "backend":
        return BACKEND_LENS_A, BACKEND_LENS_B
    if kind == "ui":
        return LENS_A, LENS_B
    ui_list = ", ".join(path for path in paths if source_paths.is_ui_path(path))
    pairs = ((LENS_A, BACKEND_LENS_A), (LENS_B, BACKEND_LENS_B))
    return tuple(f"On {ui_list}: {ui_lens}\nOn every other file: {backend_lens}" for ui_lens, backend_lens in pairs)


def first_round_plan(files, structure_pass_skipped=False):
    """Which reviewers go out in the first round, and who owns which files."""
    source = [path for path in files if not source_paths.is_test_path(path)]
    tests = [path for path in files if source_paths.is_test_path(path)]
    added = sum(files[path][0] for path in files if source_paths.counts_toward_size(path))
    new_paths = [path for path in source if files[path][1] in ("??", "A")]
    large = source_paths.is_large_change(added, new_paths)

    dispatches = []
    if large and tests:
        dispatches.append(("code-reviewer", source))
        dispatches.append(("test-reviewer", tests))
    else:
        dispatches.append(("code-reviewer", list(files)))
    if large and not structure_pass_skipped:
        dispatches.append(("smell-reviewer", list(files)))
    code_owned = dispatches[0][1]
    if should_split_lenses(files, code_owned, added):
        lens_a, lens_b = lenses_for_paths(code_owned)
        dispatches[0] = ("code-reviewer", LensOwned(code_owned, lens_a))
        dispatches.insert(1, ("code-reviewer", LensOwned(code_owned, lens_b)))
    return dispatches


def owns_in_round_two(agent, path, round_one_owned, test_reviewed):
    """A reviewer re-reads the files of its kind, and a test file it owned in round one that no test reviewer read."""
    if source_paths.is_test_path(path) == (agent == "test-reviewer"):
        return True
    return path in round_one_owned and path not in test_reviewed


def second_round_plan(round_fix, changed, skipped_findings, coder_diffs):
    """Which reviewers go out in round two, and who owns which files. round_fix holds (agent, owned, fixes) per
    round-one dispatch."""
    smell_runs = added_source_lines(coder_diffs) >= LARGE_ADDED_LINES
    test_reviewed = {path for agent, owned, _fixes in round_fix if agent == "test-reviewer" for path in owned}
    dispatches = []
    for agent, round_one_owned, fixes in round_fix:
        if not fixes:
            continue
        skipped_paths = [fix.path for fix in fixes if any(fix.text in item.text for item in skipped_findings)]
        owned = [path for path in dict.fromkeys(changed + skipped_paths)
                 if path and owns_in_round_two(agent, path, round_one_owned, test_reviewed)]
        if agent == "smell-reviewer" and not smell_runs:
            continue
        if not owned:
            continue
        dispatches.append((agent, owned))
    return dispatches


def added_source_lines(diffs):
    """Lines the given unified diffs add to files that count toward the size bar (`source_paths.counts_toward_size`)."""
    total, source = 0, False
    for diff in diffs:
        for line in diff.splitlines():
            if line.startswith("+++ b/"):
                source = source_paths.counts_toward_size(line[6:])
            elif line.startswith("+") and source:
                total += 1
    return total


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


def review_scope_lines(repo, owned, prior_issues):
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
    return lines


def churn_block(repo, files):
    """The churn lines of the files under review, "" when none has a fix commit in the window, or a not-read line."""
    counts = fix_churn.fix_commit_counts(repo, paths=files)
    if counts is None:
        return "Churn: not read, git could not read the log."
    return "\n".join(fix_churn.churn_summary(counts))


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


def coder_prompt(repo, findings, files, list_dir, gate_env=(), run_notes=""):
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
