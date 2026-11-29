"""Whether a `git push` sends only notes paths (see notes_paths.py): every commit it adds to the remote-tracking
branch changes nothing but Markdown under docs/ or at a path the target's `.claude/notes-paths` lists.

Fails closed: a push this module cannot read as one plain branch push, and any git failure, answers False, and the
caller keeps its stricter check. A bad list of notes paths gives no entries, so only Markdown under docs/ counts."""
import re
import sys
from typing import NamedTuple

import git_destructive_calls
import git_raw_diff
import notes_paths
import reviewed_tree
import script_utils

ALLOWED_PUSH_FLAGS = {"-u", "--set-upstream", "-q", "--quiet"}
REMAPPING_PUSH_DEFAULTS = {"upstream", "tracking"}
HEADS_PREFIX = "refs/heads/"
REMOTE_REFS_PREFIX = "refs/remotes/"
# A remote or branch name with no mark a shell, a glob or a refspec reads: no `+`, `*`, `$`, `:` or `{`.
PLAIN_NAME = re.compile(r"[A-Za-z0-9_.][A-Za-z0-9_./-]*")
GIT_TIMEOUT_SECONDS = reviewed_tree.GIT_TIMEOUT_SECONDS


class PushedBranch(NamedTuple):
    remote: str
    branch: str


def is_plain_name(name):
    """True for a remote or branch name made of plain characters, outside `refs/` and with no `..`."""
    if PLAIN_NAME.fullmatch(name) is None:
        return False
    return not name.startswith("refs/") and ".." not in name


def has_plain_placement(call):
    """True when the call acts on the repo its folder names and takes no config that can change what git does."""
    if not call.placed or call.git_dir or call.work_tree:
        return False
    return not call.config and not call.environment_sets_config


def config_remaps_push(directory, remote):
    """True when a push with no `:<dst>` may land on another branch than its own name, or when git cannot say:
    `remote.<remote>.push` is set, or `push.default` is `upstream` or `tracking`."""
    remote_push = script_utils.configured_value(directory, f"remote.{remote}.push", timeout=GIT_TIMEOUT_SECONDS)
    push_default = script_utils.configured_value(directory, "push.default", timeout=GIT_TIMEOUT_SECONDS)
    if remote_push is None or push_default is None:
        return True
    return bool(remote_push) or push_default in REMAPPING_PUSH_DEFAULTS


def pushed_branch(call):
    """The remote and the branch the push updates, for `[-u|-q ...] <remote> <refspec>` whose refspec is `HEAD` or the
    current branch, optionally `:<branch>` or `:refs/heads/<branch>`; None for any other push, including a refspec
    with no `:<dst>` whose destination config may remap (`config_remaps_push`)."""
    words = git_destructive_calls.push_arguments(call)
    if any(word.startswith("-") and word not in ALLOWED_PUSH_FLAGS for word in words):
        return None
    operands = [word for word in words if not word.startswith("-")]
    if len(operands) != 2:
        return None
    remote, refspec = operands
    current = script_utils.current_branch(call.directory, timeout=GIT_TIMEOUT_SECONDS)
    source, has_colon, destination = refspec.partition(":")
    if source != "HEAD" and (not current or source != current):
        return None
    if not has_colon:
        if not current or config_remaps_push(call.directory, remote):
            return None
        destination = current
    destination = destination.removeprefix(HEADS_PREFIX)
    if not is_plain_name(remote) or not is_plain_name(destination):
        return None
    return PushedBranch(remote, destination)


def commits_to_push(directory, target):
    """The commits of `<target>..HEAD`, or None when git fails, the range is empty or it holds a merge commit."""
    listing = script_utils.git_output(directory, "rev-list", "--parents", f"{target}..HEAD",
                                      timeout=GIT_TIMEOUT_SECONDS)
    if not listing:
        return None
    commits = []
    for line in listing.splitlines():
        fields = line.split()
        if len(fields) > 2:
            return None
        commits.append(fields[0])
    return commits


def commit_changed_paths(directory, commit):
    """Every path the commit changes against its parent, a moved file at both paths; None when git fails."""
    raw = script_utils.git_output(directory, "diff-tree", "--raw", "-z", "-r", "--root", "--no-renames",
                                  "--ignore-submodules=none", "--no-commit-id", commit,
                                  timeout=GIT_TIMEOUT_SECONDS)
    if raw is None:
        return None
    try:
        entries = git_raw_diff.raw_entries(raw)
    except git_raw_diff.RawDiffError as error:
        print(f"[git-discipline-gate] {error}", file=sys.stderr)
        return None
    return [path for entry in entries for path in entry.paths]


def pushes_only_notes(call):
    """True when the placed `git push` call sends at least one commit, no merge, and every commit changes only notes
    paths. The list of notes paths is read at the commit the push updates, so the pushed commits grant nothing."""
    if call.subcommand != "push" or not has_plain_placement(call):
        return False
    pushed = pushed_branch(call)
    if pushed is None:
        return False
    tracking_ref = f"{REMOTE_REFS_PREFIX}{pushed.remote}/{pushed.branch}"
    target = script_utils.git_output(call.directory, "rev-parse", "--verify", "--quiet", f"{tracking_ref}^{{commit}}",
                                     timeout=GIT_TIMEOUT_SECONDS)
    if not target:
        return False
    commits = commits_to_push(call.directory, target)
    if commits is None:
        return False
    # A bad list is reported on stderr and gives no entries: docs/ Markdown still counts. A git failure is False.
    entries = notes_paths.target_notes_entries(call.directory, "git-discipline-gate", target,
                                               timeout=GIT_TIMEOUT_SECONDS)
    if entries is None:
        return False
    for commit in commits:
        paths = commit_changed_paths(call.directory, commit)
        if paths is None:
            return False
        if not all(notes_paths.is_notes_path(path, entries) for path in paths):
            return False
    return True
