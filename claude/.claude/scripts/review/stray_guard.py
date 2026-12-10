#!/usr/bin/env python3
"""Fix-round guard of the review loop. A fix round may change the review scope and the files its accepted findings
name, and may add files or lines anywhere. A pass that changes other existing files has those files put back and is
kept only when the check passes without them; otherwise, or with no check, it is put back whole, so the loop never ends
on a tree whose kept edits call code the put-back removed. A pass that removes a transaction or a lock is put back
whole and stops for a person: a suite whose runner wraps each test in a transaction passes with the transaction gone.
A pass run after HEAD took in a merge or left the run's start commit puts nothing back and stops."""

import os
import pathlib
import re
import subprocess
import sys
from collections import Counter

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib", "../code")]
import change_removal
import finding_paths
import full_check_receipt
import numstat
import review_loop_plan
import script_utils
import source_paths
import source_text
import worktree_snapshot

STRAY_FILES = "stray_files"
GUARD_REMOVED = "fix_removed_guard"
HEAD_MOVED = "head_moved"

# Transaction control and SQL lock forms. A `transaction` that is not called is left out: it is a common model name.
GUARD_PHRASE = re.compile(
    r"transaction\.(?:non_atomic_requests|on_commit|commit|rollback|savepoint\w*|begin\w*)"
    r"|(?-i:(?<![\w$])\$?transaction(?=\s*\(|\s+do\b))|\.begin\(\)|^begin(?: transaction)?;"
    r"|for_update|for update|savepoint|begin_nested|begintx",
    re.IGNORECASE,
)
IDENTIFIER = re.compile(r"[A-Za-z_$][\w$]*")
WORD_PART = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+")
# A whole identifier in GUARD_NAMES, or one whose last word is in LOCK_WORDS (`_lock`, `RLock`, `db_mutex`), names
# a guard; `lockedInvoices`, `unlock` and `block` do not.
GUARD_NAMES = {"atomic", "transactional", "synchronized"}
LOCK_WORDS = {"lock", "mutex", "semaphore", "flock"}
SQL_LOCK_FORM = re.compile(r"for update|savepoint", re.IGNORECASE)
IMPORT_LINE = re.compile(r"(?:import|from\s+\S+\s+import)\s")


def core_git(repo, *args):
    output = script_utils.git_output(repo, *args)
    if output is None:
        raise script_utils.GitCallError(f"git {' '.join(args)} failed in {repo}")
    return output


def run_check_cmd(repo, check_cmd, round_num, log_path=None):
    """The check's result with the end of its output as `tail`. With `log_path`, the whole output is saved there and
    the result names it as `log`."""
    if not check_cmd:
        return None
    proc = subprocess.run(check_cmd, cwd=repo, shell=True, capture_output=True, text=True)
    output = (proc.stdout + "\n" + proc.stderr).strip()
    result = {"round": round_num, "cmd": check_cmd, "exit_code": proc.returncode, "tail": output[-1000:]}
    if log_path:
        script_utils.write_text_atomically(log_path, output + "\n")
        result["log"] = log_path
    return result


def save_tree_diff(state, state_path, from_tree, to_tree, kind, paths=()):
    """Saves the diff from `from_tree` to `to_tree` beside the state as `<state>.round<N>-<kind>.diff`, binary
    changes included and ending in one newline; with `paths`, only those paths. Returns the diff path."""
    pathspec = ["--", *paths] if paths else []
    diff_text = core_git(state["repo"], "--literal-pathspecs", "diff", "--binary", from_tree, to_tree, *pathspec)
    if diff_text and not diff_text.endswith("\n"):
        diff_text += "\n"
    diff_path = f"{os.path.abspath(state_path)}.round{state['round']}-{kind}.diff"
    script_utils.write_text_atomically(diff_path, diff_text)
    return diff_path


def finding_targets(repo, findings):
    """Each finding's file and every repo file its text or its ruling names, such as the owner module a move finding
    sends code to."""
    if not findings:
        return set()
    known_paths = script_utils.repo_file_paths_or_raise(repo)
    texts = [review_loop_plan.finding_text(f) for f in findings]
    named = finding_paths.named_repo_files(texts, repo, known_paths)
    return {f["file"] for f in findings} | named


def changed_paths(repo, *diff_arguments):
    """The paths `git diff` names, a deleted file and both sides of a rename included."""
    paths = script_utils.diff_paths(repo, *diff_arguments)
    if paths is None:
        raise script_utils.GitCallError(f"git diff {' '.join(diff_arguments)} failed in {repo}")
    return sorted(paths)


def grown_paths(repo, base_commit):
    """The files new or grown by added lines only against the base commit, untracked ones included: they are kept
    and join the scope."""
    numstat_text = script_utils.git_output(
        repo, "diff", "--numstat", "-z", "--no-renames", "--diff-filter=AM", base_commit
    )
    if numstat_text is None:
        raise script_utils.GitCallError(f"scope guard: `git diff --numstat {base_commit}` failed in {repo}")
    counts = numstat.changed_lines_by_path(numstat_text)
    grown = {path for path, (added_lines, deleted) in counts.items() if added_lines > 0 and deleted == 0}
    untracked = script_utils.untracked_paths(repo)
    if untracked is None:
        raise script_utils.GitCallError(f"scope guard: `git ls-files --others` failed in {repo}")
    grown.update(untracked)
    return grown


def guard_words(line):
    words = Counter(match.group(0).lower().removeprefix("transaction.") for match in GUARD_PHRASE.finditer(line))
    for name in IDENTIFIER.findall(line):
        parts = WORD_PART.findall(name)
        if name.lower() in GUARD_NAMES:
            words[name.lower()] += 1
        elif parts and parts[-1].lower() in LOCK_WORDS:
            words[parts[-1].lower()] += 1
    return words


def prose_lines(text, rel_path):
    """The stripped comment and triple-quoted lines of a source file. A Python triple-quoted line with an SQL row lock
    is left out: it can be a query."""
    style = source_text.comment_style_of(rel_path)
    if style is None:
        return set()
    lines = text.splitlines()
    numbers = source_text.comment_line_numbers(lines, style)
    prose = {lines[number - 1].strip() for number in numbers}
    if style != "hash_triple":
        return prose
    return {line for line in prose if line.startswith("#") or not SQL_LOCK_FORM.search(line)}


def removed_guards(repo, from_tree, to_tree):
    """The (path, line) source lines of `from_tree` that `to_tree` no longer holds and that name a transaction or
    a lock, tests left out. A word the pass also wrote in a code line, in any file, is a move or a rewrite, and is
    not counted."""
    removed_lines = []
    written_words = Counter()
    for rel_path in changed_paths(repo, from_tree, to_tree):
        if source_paths.is_test_path(rel_path) or not source_paths.counts_toward_size(rel_path):
            continue
        before_text = script_utils.git_output(repo, "show", f"{from_tree}:{rel_path}") or ""
        after_text = script_utils.git_output(repo, "show", f"{to_tree}:{rel_path}") or ""
        added_prose = prose_lines(after_text, rel_path)
        for line in change_removal.added_lines(before_text, after_text, rel_path).elements():
            if line not in added_prose:
                written_words += guard_words(line)
        removed_prose = prose_lines(before_text, rel_path)
        for line in change_removal.added_lines(after_text, before_text, rel_path).elements():
            if line not in removed_prose and not IMPORT_LINE.match(line):
                removed_lines.append((rel_path, line))

    guards = []
    for rel_path, line in removed_lines:
        words = guard_words(line)
        rewritten = words & written_words
        written_words -= rewritten
        if words - rewritten:
            guards.append((rel_path, line))
    return guards


def put_back_paths(repo, accepted, touched):
    """Puts `touched` back to their content in the tree `accepted`, unstaged; a path `accepted` lacks is removed."""
    if not touched:
        return
    core_git(repo, "--literal-pathspecs", "reset", "-q", "--", *touched)
    tree_listing = core_git(repo, "--literal-pathspecs", "ls-tree", "-r", "-z", "--name-only", accepted, "--", *touched)
    in_accepted = [path for path in tree_listing.split("\0") if path]
    if in_accepted:
        core_git(repo, "--literal-pathspecs", "restore", f"--source={accepted}", "--worktree", "--", *in_accepted)
    for rel_path in sorted(set(touched) - set(in_accepted)):
        abs_path = os.path.join(repo, rel_path)
        if os.path.lexists(abs_path):
            os.remove(abs_path)


def put_back_pass(state, state_path, pass_tree=None):
    """Puts the work tree back to the last tree a verify accepted: every file changed since then, new files removed.
    Saves the diff it undoes, from the accepted tree to `pass_tree` (default: the work tree now), beside the state.
    Returns (the paths put back, the diff path)."""
    repo = state["repo"]
    accepted = state["accepted_tree"]
    now_tree = worktree_snapshot.work_tree_tree(repo)
    undone_tree = pass_tree or now_tree
    diff_path = save_tree_diff(state, state_path, accepted, undone_tree, "put-back")
    undone_paths = changed_paths(repo, accepted, undone_tree)
    left_paths = changed_paths(repo, accepted, now_tree)
    touched = sorted(set(undone_paths) | set(left_paths))
    put_back_paths(repo, accepted, touched)
    return touched, diff_path


def put_back_strays(state, state_path, strays, check_log, pass_tree):
    """Saves the stray diff as `<state>.round<N>-stray-put-back.diff`, puts back only the stray files and runs the check
    on the rest. When it passes, and is not a full_check.py run that was skipped, unsatisfied or ran no test step, the
    rest of the pass is kept. Otherwise, or with no check command (no stray diff then), the whole pass goes back as
    `put_back_pass` does. Returns (the check result or None, the stray diff path or None, the paths of a whole
    put-back, the whole put-back's diff path or None)."""
    repo = state["repo"]
    accepted = state["accepted_tree"]
    check_result = None
    stray_diff = None
    tested = None
    if state.get("check_cmd"):
        run_id_before = full_check_receipt.latest_run_id(repo)
        targeted_before = full_check_receipt.latest_targeted_evidence(repo).get("run_id")
        # Saved first: a killed or crashed check must not lose the edits the put-back removes.
        stray_diff = save_tree_diff(state, state_path, accepted, pass_tree, "stray-put-back", strays)
        put_back_paths(repo, accepted, strays)
        check_result = run_check_cmd(repo, state["check_cmd"], state["round"], check_log)
        tested = full_check_receipt.run_tested_tree(repo, run_id_before)
        if tested is None and state.get("review_scope"):
            tested = full_check_receipt.targeted_tested_tree(repo, targeted_before)
    test_evidence = tested if state.get("review_scope") else tested is not False
    if check_result is not None and check_result["exit_code"] == 0 and test_evidence:
        return check_result, stray_diff, [], None
    touched, diff_path = put_back_pass(state, state_path, pass_tree)
    return check_result, None, touched, diff_path


def foreign_head(repo, start_head):
    """HEAD's commit when HEAD no longer descends from `start_head` (no shared history included), took in a merge
    since, or git cannot tell; None when it is `start_head`, when only plain commits followed it, or when the state
    predates `start_head`."""
    if not start_head:
        return None
    head = core_git(repo, "rev-parse", "HEAD").strip()
    if head == start_head:
        return None
    if not script_utils.is_ancestor(repo, start_head, head):
        return head
    merges = script_utils.git_output(repo, "rev-list", "--merges", f"{start_head}..{head}")
    if merges is None or merges.strip():
        return head
    return None


def guard_pass(state, state_path, allowed_files, check_log=None):
    """Guards a fix pass. A pass that changed existing lines of files outside `allowed_files` has those files put
    back; the rest is kept when the check passes without them, else the whole pass goes back. A pass that removed a
    transaction or a lock goes back whole. Returns (the verify output fields, the stop reason, the stop text); no
    stop gives (fields, None, None). `check` in the fields holds the check result a stray put-back ran; it is None when
    no check ran and on a removed-guard stop. A HEAD that took in a merge or moved off the run's start puts nothing
    back and stops: the put-back would undo what the merge brought."""
    repo = state["repo"]
    out = {"reverted_outside_scope": [], "put_back_pass": [], "stray_put_back_diff": None, "check": None}
    moved_to = foreign_head(repo, state.get("start_head"))
    if moved_to is not None:
        return out, HEAD_MOVED, (
            f"HEAD moved from {state['start_head']} to {moved_to} during the run by a merge, reset or switch, so the "
            "files that move changed differ from the tree the run started on; the loop put nothing back. Start a new "
            "review from the new HEAD"
        )
    changed = changed_paths(repo, "--diff-filter=MDT", state["base_commit"])
    strays = sorted(set(changed) - allowed_files)
    out["reverted_outside_scope"] = strays
    pass_tree = worktree_snapshot.work_tree_tree(repo)
    guards = removed_guards(repo, state["accepted_tree"], pass_tree)
    if strays and not guards:
        out["check"], out["stray_put_back_diff"], out["put_back_pass"], diff_path = put_back_strays(
            state, state_path, strays, check_log, pass_tree
        )
        if diff_path is not None:
            return out, STRAY_FILES, (
                f"the fix pass changed existing lines of {', '.join(strays)}, which no accepted finding names and the "
                f"review scope does not hold, and the check did not pass, or ran no test, with only those files put "
                f"back; the loop put the work tree back to the last tree a verify accepted, and the undone diff is in "
                f"{diff_path}"
            )
        # A guard the pass moved into a stray file is gone only once that file is put back.
        kept_tree = worktree_snapshot.work_tree_tree(repo)
        guards = removed_guards(repo, state["accepted_tree"], kept_tree)
    if not guards:
        return out, None, None
    out["check"] = None
    out["put_back_pass"], diff_path = put_back_pass(state, state_path, pass_tree)
    named = "; ".join(f"{rel_path}: `{line}`" for rel_path, line in guards)
    return out, GUARD_REMOVED, (
        f"the fix pass removed a transaction or a lock ({named}). The code it wrapped may need it, and a suite whose "
        "runner wraps each test in a transaction passes without it. The loop put the work tree back to the last "
        f"tree a verify accepted, and the undone diff is in {diff_path}. Remove the block only by hand, after a "
        "test that runs outside the test transaction passes without it"
    )
