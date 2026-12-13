#!/usr/bin/env python3
"""Stop and UserPromptSubmit hook: format only the files a turn changed, once, at turn end.

UserPromptSubmit snapshots the dirty set with content hashes. Stop formats files new
to that set or whose hash moved, so untouched hand edits are left alone. Always exits 0.
UserPromptSubmit also prints code_context's systemMessage when a /code start finds the main context over its limit;
it prints nothing else.
Stop formats nothing while a merge, squash merge, cherry-pick, revert or rebase is unfinished: the files the other
side brought in are in the dirty set, and reformatting them leaves unstaged edits behind the commit.
A commit or reset deletes the message files git leaves for a squash merge or `cherry-pick -n`, so formatting resumes
then.
Files under docs/plans/ are never formatted: a plan's later Edits and its review shards quote its text exactly, and a
reflow between turns makes them miss. Prompt markdown (format_files.is_prompt_markdown: .md under .claude or
.config/opencode/, and CLAUDE.md, CLAUDE.local.md and AGENTS.md) is never formatted either: a model reads it literally.
A file that the top-level `exclude:` of the repo's .pre-commit-config.yaml matches is never formatted: pre-commit
skips it too.
CLAUDE_SKIP_HOOKS or CLAUDE_FORMAT_HOOK_OFF set to any non-empty value exits 0: the scripted review loop sets
CLAUDE_FORMAT_HOOK_OFF in every child session it starts, so no reflow lands between a coder pass and a review.
Snapshots live in ~/.claude/state/format-changed and snapshots older than 2 days are deleted on every run.
"""

import contextlib
import locale
import os
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib")]
import code_context
import format_files
import hook_input
import script_utils

OPERATION_MARKERS = (
    "MERGE_HEAD",
    "CHERRY_PICK_HEAD",
    "REVERT_HEAD",
    "rebase-merge",
    "rebase-apply",
    "SQUASH_MSG",
    "MERGE_MSG",
)


def event_field(documents, key):
    """`jq -r '.key // ""'` over every document, as a shell variable holds it. Raises JqError on a non-object."""
    pieces = [hook_input.jq_str(hook_input.index(document, key)) for document in documents]
    return "\n".join(pieces).rstrip("\n")


def collation_key(path):
    try:
        return (locale.strxfrm(path), path)
    except (ValueError, OSError):
        return (path, path)


def dirty_hashes():
    """Lines of "<hash> <path>" for every existing file in the dirty set, sorted like `sort -u`."""
    names = set()
    for arguments in (
        ["diff", "--name-only", "--diff-filter=d", "HEAD"],
        ["ls-files", "--others", "--exclude-standard"],
    ):
        output = script_utils.git_output(".", *arguments) or ""
        for line in output.split("\n"):
            if line != "":
                names.add(line)
    existing = [name for name in sorted(names, key=collation_key) if os.path.isfile(name)]
    if not existing:
        return []

    hash_output = script_utils.git_output(".", "hash-object", "--", *existing)
    hashes = hash_output.split("\n") if hash_output else []
    lines = []
    for position in range(max(len(hashes), len(existing))):
        digest = hashes[position] if position < len(hashes) else ""
        name = existing[position] if position < len(existing) else ""
        lines.append(f"{digest} {name}")
    return lines


def operation_in_progress(git_dir):
    """True while the repo's git dir holds a merge, cherry-pick, revert or rebase marker."""
    return any(os.path.lexists(os.path.join(git_dir, marker)) for marker in OPERATION_MARKERS)


def snapshot_difference(snapshot_lines):
    known = set(snapshot_lines)
    paths = []
    for line in dirty_hashes():
        if line in known:
            continue
        paths.append(line.split(" ", 1)[1] if " " in line else line)
    return paths


def parse_hook_event():
    try:
        text = sys.stdin.buffer.read().decode("utf-8", "replace").rstrip("\n")
        documents = hook_input.parse_documents(text)
        return (
            event_field(documents, "hook_event_name"),
            event_field(documents, "session_id"),
            event_field(documents, "cwd"),
            event_field(documents, "prompt"),
            event_field(documents, "transcript_path"),
        )
    except (ValueError, hook_input.JqError):
        return None


def enter_repo_and_state_dir(cwd):
    repo_dirs = script_utils.git_output(".", "-C", cwd, "rev-parse", "--show-toplevel", "--absolute-git-dir")
    if repo_dirs is None:
        return None
    root, _, git_dir = repo_dirs.rpartition("\n")
    try:
        os.chdir(root)
    except OSError:
        return None

    state_dir = os.path.join(os.environ.get("HOME", ""), ".claude", "state", "format-changed")
    try:
        os.makedirs(state_dir, exist_ok=True)
    except OSError:
        return None
    hook_input.prune_old_state_files(state_dir)
    return root, git_dir, state_dir


def format_changed_files(git_dir, snapshot):
    if operation_in_progress(git_dir) or not os.path.isfile(snapshot):
        return
    try:
        with open(snapshot, encoding="utf-8", errors="surrogateescape") as handle:
            snapshot_lines = handle.read().split("\n")
    except OSError:
        return
    if snapshot_lines and snapshot_lines[-1] == "":
        snapshot_lines.pop()
    format_files.run_formatters(".", snapshot_difference(snapshot_lines), include_python=True, require_web_config=True)


def main():
    if os.environ.get("CLAUDE_SKIP_HOOKS") or os.environ.get("CLAUDE_FORMAT_HOOK_OFF"):
        return 0
    parsed = parse_hook_event()
    if parsed is None:
        return 0
    event, session, cwd, prompt, transcript_path = parsed
    if event == "UserPromptSubmit":
        warning = code_context.code_start_warning(prompt, transcript_path)
        if warning is not None:
            sys.stdout.write(warning)
    if session == "":
        return 0
    if cwd == "":
        cwd = os.environ.get("PWD") or os.getcwd()

    with contextlib.suppress(locale.Error):
        locale.setlocale(locale.LC_COLLATE, "")

    entered = enter_repo_and_state_dir(cwd)
    if entered is None:
        return 0
    root, git_dir, state_dir = entered
    root_checksum = hook_input.cksum(os.fsencode(root))
    snapshot = f"{state_dir}/{session}-{root_checksum}"

    if event == "UserPromptSubmit":
        lines = dirty_hashes()
        with contextlib.suppress(OSError):
            script_utils.write_text_atomically(
                snapshot, "".join(line + "\n" for line in lines).encode("utf-8", "surrogateescape")
            )
        return 0
    if event == "Stop":
        format_changed_files(git_dir, snapshot)
    return 0


if __name__ == "__main__":
    sys.exit(main())
