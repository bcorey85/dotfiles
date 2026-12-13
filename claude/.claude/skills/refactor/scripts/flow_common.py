"""What the refactor flow's modes share: RefactorFlowError and the base-error types, git calls, the base and merge
base, the target file listing, the line count of what a finder reads and the `Run row:` line each prep verb prints.
`refactor_flow` and `simplify_flow` import from here, so neither imports the other."""

import functools
import os
import re
from pathlib import Path

import script_utils
import source_text
import untracked_listing

CLAUDE = Path(os.environ.get("REFACTOR_CLAUDE_DIR", Path(__file__).resolve().parents[3]))
BRANCH_BASE = os.environ.get("BRANCH_BASE_SCRIPT") or str(CLAUDE / "scripts" / "tools" / "branch-base")

NO_HISTORY_STOP = "STOP: {base} and {head} share no history; ask the user for --base."
RUN_ROW_WRITER = "~/.claude/skills/review/log-review-finding"


class RefactorFlowError(Exception):
    """Bad input or a failed git call: print it, exit 1."""


class NoSharedHistoryError(RefactorFlowError):
    """The base and the head have no merge base (orphan branch, shallow clone)."""


class NoBaseError(RefactorFlowError):
    """The branch-base helper found no base; the message is its `STOP:` line."""


run = functools.partial(script_utils.run_or_raise, error_type=RefactorFlowError, check=True)


def git(*args, check=True):
    return run(["git", *args], check=check)


def require_repo():
    root = script_utils.repo_root(".")
    if root is None:
        raise RefactorFlowError("not inside a git repository")
    return str(root)


def ref_exists(ref):
    return git("rev-parse", "--verify", "--quiet", ref + "^{commit}", check=False).returncode == 0


def pick_base(requested, head=None):
    """Returns (ref, where the ref came from). The branch-base helper owns the order of candidates."""
    if requested:
        if not ref_exists(requested):
            raise RefactorFlowError(f"--base {requested} is not a commit")
        return requested, "--base"

    command = ["bash", BRANCH_BASE, *(["--head", head] if head else [])]
    done = run(command, check=False)
    if done.returncode == 1 and done.stderr.startswith("STOP:"):
        raise NoBaseError(done.stderr.strip())
    if done.returncode != 0:
        raise RefactorFlowError(f"`{' '.join(command)}` failed: {done.stderr.strip() or done.stdout.strip()}")

    ref, _, source = done.stdout.strip().partition(" ")
    if not ref or not source:
        raise RefactorFlowError(f"`{' '.join(command)}` printed {done.stdout.strip()!r}; expected `<ref> <source>`")
    return ref, source


def diff_output(span, *args, pathspecs=()):
    """Run `git diff` over a span with source_text.DIFF_COMMAND_ARGS."""
    limit = ["--", *pathspecs] if pathspecs else []
    done = git(*source_text.DIFF_COMMAND_ARGS, *args, span, *limit, check=False)
    if done.returncode == 0:
        return done.stdout
    if "no merge base" in done.stderr:
        base, _, head = span.partition("...")
        raise NoSharedHistoryError(NO_HISTORY_STOP.format(base=base, head=head))
    raise RefactorFlowError(f"`git diff {span}` failed: {done.stderr.strip()}")


def work_tree_merge_base(base):
    """The commit the work-tree span starts from: where HEAD left `base`."""
    done = git("merge-base", base, "HEAD", check=False)
    if done.returncode == 1 and not done.stderr.strip():
        raise NoSharedHistoryError(NO_HISTORY_STOP.format(base=base, head="HEAD"))
    if done.returncode != 0:
        raise RefactorFlowError(f"`git merge-base {base} HEAD` failed: {done.stderr.strip()}")
    return done.stdout.strip()


def next_line(text):
    return f"NEXT: {text}"


def run_row_line(scope, gate, diff_loc):
    """The `Run row:` line of a prep verb: the writer command with the measured size of what the finder reads."""
    return f"Run row: {RUN_ROW_WRITER} kind=run scope={scope} iter=0 gate={gate} diff_loc={diff_loc}"


def ls_files(targets, *flags):
    """Files under the target paths (relative to the cwd) that `git ls-files` lists for the flags.

    Ignored files are left out.
    """
    done = git("--literal-pathspecs", "ls-files", "-z", *flags, "--exclude-standard", "--", *targets, check=False)
    if done.returncode != 0:
        raise RefactorFlowError(f"git ls-files failed for {targets}: {done.stderr.strip()}")
    return [name for name in done.stdout.split("\0") if name]


def target_files(target):
    """Tracked and untracked (not ignored) files under the target paths, relative to the cwd."""
    return ls_files(target, "--cached", "--others")


def empty_tree():
    """The empty tree id in this repo's hash algorithm (SHA-1 or SHA-256)."""
    return git("hash-object", "-t", "tree", "/dev/null").stdout.strip()


def untracked_line_count(live_targets):
    """Lines in the untracked (not ignored) text files under the targets; `git diff` never sees them."""
    total = 0
    for name in ls_files(live_targets, "--others"):
        total += len(untracked_listing.classify_untracked(".", name).added_lines)
    return total


def target_line_count(targets):
    """The line count of the work-tree files the finder gets under the targets: tracked files plus untracked text
    files. A target that matches no file adds nothing."""
    live = [target for target in targets if target_files([target])]
    if not live:
        return 0
    stat = diff_output(empty_tree(), "--shortstat", pathspecs=live)
    tracked_lines = sum(int(count) for count in re.findall(r"(\d+) insertion", stat))
    return tracked_lines + untracked_line_count(live)
