#!/usr/bin/env python3
"""Stray-file gate of the review loop: a fix pass that changed existing lines outside the review scope is kept whole
when the check shows the fix needs them, and put back whole otherwise."""

import os
import pathlib
import subprocess
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in ("../lib",)]
import numstat
import script_utils
import worktree_snapshot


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


def save_tree_diff(state, state_path, from_tree, to_tree, kind):
    """Saves the diff from `from_tree` to `to_tree` beside the state as `<state>.round<N>-<kind>.diff`, binary
    changes included and ending in one newline. Returns the diff path."""
    diff_text = core_git(state["repo"], "diff", "--binary", from_tree, to_tree)
    if diff_text and not diff_text.endswith("\n"):
        diff_text += "\n"
    diff_path = f"{os.path.abspath(state_path)}.round{state['round']}-{kind}.diff"
    script_utils.write_text_atomically(diff_path, diff_text)
    return diff_path


def put_back(repo, base_commit, rel_paths):
    for rel_path in rel_paths:
        core_git(repo, "checkout", base_commit, "--", rel_path)


def read_pass_bytes(repo, rel_paths):
    """Each path's bytes as the pass left them; None for a file the pass deleted."""
    saved = {}
    for rel_path in rel_paths:
        abs_path = os.path.join(repo, rel_path)
        if not os.path.isfile(abs_path):
            saved[rel_path] = None
            continue
        with open(abs_path, "rb") as handle:
            saved[rel_path] = handle.read()
    return saved


def restore_pass_bytes(repo, saved, rel_paths):
    for rel_path in rel_paths:
        abs_path = os.path.join(repo, rel_path)
        if saved[rel_path] is None:
            if os.path.exists(abs_path):
                os.remove(abs_path)
            continue
        script_utils.write_text_atomically(abs_path, saved[rel_path])


def stray_text(strays, reason, diff_path):
    pronoun = "it" if len(strays) == 1 else "them"
    return (
        f"the fix pass changed existing lines of {', '.join(strays)} outside the review scope and "
        f"{reason.format(it=pronoun)}; the loop put the work tree back to the last tree a verify accepted, "
        f"and the undone diff is in {diff_path}"
    )


def check_passes(repo, check_cmd):
    return run_check_cmd(repo, check_cmd, 0)["exit_code"] == 0


def paths_differing_from_head(repo, head, *diff_options):
    """The paths whose work tree text differs from `head`, a deleted file and both sides of a rename included."""
    if head is None:
        return set()
    listing = script_utils.git_output(repo, "diff", "--name-only", "-z", "--no-renames", *diff_options, head)
    if listing is None:
        raise script_utils.GitCallError(f"scope guard: `git diff {head}` failed in {repo}")
    return {path for path in listing.split("\0") if path}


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


def stray_files(repo, base_commit, allowed_files):
    """The existing files outside the scope whose lines the pass changed or deleted."""
    changed = paths_differing_from_head(repo, base_commit, "--diff-filter=MDT")
    return sorted(changed - allowed_files)


def stray_put_back_reason(repo, base_commit, strays, check_cmd):
    """None when the check shows the fix needs the strays as one unit: it fails with them put back and passes with
    the pass whole. Otherwise why the whole pass goes back."""
    if not check_cmd:
        return "no gate ran to show that the fix needs {it}"
    saved = read_pass_bytes(repo, strays)
    put_back(repo, base_commit, strays)
    passes_without = check_passes(repo, check_cmd)
    restore_pass_bytes(repo, saved, strays)
    if passes_without:
        return "the gate passes without {it}"
    if not check_passes(repo, check_cmd):
        return "the gate fails with {it} and without {it}"
    return None


def accepted_tree(state):
    return state.get("accepted_tree") or state["review_tree"]


def changed_paths(repo, from_tree, to_tree):
    paths = script_utils.diff_paths(repo, from_tree, to_tree)
    if paths is None:
        raise script_utils.GitCallError(f"git diff {from_tree} {to_tree} failed in {repo}")
    return sorted(paths)


def put_back_pass(state, state_path):
    """Puts the work tree back to the last tree a verify accepted: every file changed since then, new files removed.
    Saves the diff it undoes beside the state. Returns (the paths put back, the diff path)."""
    repo = state["repo"]
    accepted = accepted_tree(state)
    now_tree = worktree_snapshot.work_tree_tree(repo)
    diff_path = save_tree_diff(state, state_path, accepted, now_tree, "put-back")
    touched = changed_paths(repo, accepted, now_tree)
    if not touched:
        return [], diff_path
    core_git(repo, "--literal-pathspecs", "reset", "-q", "--", *touched)
    tree_listing = core_git(repo, "--literal-pathspecs", "ls-tree", "-r", "-z", "--name-only", accepted, "--", *touched)
    in_accepted = [path for path in tree_listing.split("\0") if path]
    if in_accepted:
        core_git(repo, "--literal-pathspecs", "restore", f"--source={accepted}", "--worktree", "--", *in_accepted)
    for rel_path in sorted(set(touched) - set(in_accepted)):
        abs_path = os.path.join(repo, rel_path)
        if os.path.lexists(abs_path):
            os.remove(abs_path)
    return touched, diff_path


def guard_outside_writes(state, state_path, allowed_files):
    """Live /review's stray-file gate. A pass that changed existing lines outside the scope is kept whole when the
    check shows the fix needs those files, and put back whole otherwise, so the loop never ends on a tree whose
    in-scope edits call code the put-back removed. Returns (the verify output fields, the stop text or None)."""
    repo, base_commit = state["repo"], state["base_commit"]
    strays = stray_files(repo, base_commit, allowed_files)
    reason = stray_put_back_reason(repo, base_commit, strays, state.get("check_cmd")) if strays else None
    if reason is None:
        return {"reverted_outside_scope": [], "kept_outside_scope": strays, "put_back_pass": []}, None
    touched, diff_path = put_back_pass(state, state_path)
    out = {"reverted_outside_scope": strays, "kept_outside_scope": [], "put_back_pass": touched}
    return out, stray_text(strays, reason, diff_path)
