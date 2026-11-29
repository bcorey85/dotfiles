"""lane_push.py: whether a `git push` is a lane pushing its own branch with the suites-on-GitHub setting on, and the
sole-step test that push rule 8 shares with its notes-only exemption. Fails closed: any error refuses the exemption
and names the gate on stderr."""
import sys

import git_calls
import git_commit_calls
import git_subcommand_options
import lane_entries
import notes_only_push
import script_utils
import shell_command
import shell_statements
import shell_steps
import suites_on_github

REMOTE = "origin"


class LanePushError(Exception):
    """A git failure while the push was judged."""


def is_sole_git_command(command, payload_cwd):
    """True when `command` runs exactly one command besides `cd`/`pushd`/`popd` steps, and that command is a plain
    `git` call: no env assignment or wrapper before it (`GIT_DIR=`, `GIT_INDEX_FILE=`, `env`) and no command or
    process substitution, so nothing can change the index or the target clone between the hook's read and the
    commit or push. A `cd` the gate cannot read is not a sole step: the commit or push lands in a folder the hook's
    cwd does not name.
    Reads the same strip_stored_heredocs text as git_commit_dirs, so the lines of a body that cat or tee writes to a
    file, or that a script run reads, are not read as steps; a command that stores one, such as `cat > f <<EOF`, is
    still a step, and so is a `git commit -F - <<EOF` body line.
    Raises ValueError on a command the step reader cannot parse."""
    placed = git_commit_calls.commit_read_steps(command, payload_cwd)
    if len(placed) != 1:
        return False
    only = placed[0]
    if only.simple_command != only.words or only.words[0] != "git":
        return False
    if only.directory is None:
        return False
    has_substitution = bool(shell_command.substitution_bounds(only.step))
    has_process_substitution = bool(shell_command.process_substitution_bounds(only.step))
    return not has_substitution and not has_process_substitution


def is_sole_push_step(command, payload_cwd):
    """True when the command is one plain `git` call besides a `cd` the gate follows, with no substitution and no
    step without a command word. A command the step reader rejects answers False and is named on stderr, so the
    caller keeps its stricter check."""
    code = shell_statements.shell_code(command)
    if shell_statements.code_spans(code):
        return False
    try:
        is_sole = is_sole_git_command(code, payload_cwd)
        has_wordless_step = shell_steps.has_wordless_command(code)
    except ValueError as error:
        # Fails closed: a command the step reader rejects keeps the whole-tree check.
        print(f"[git-discipline-gate] push step not read: {error}", file=sys.stderr)
        return False
    return is_sole and not has_wordless_step


def own_lane_branch(call):
    """The branch a plain push of this call sends, when it is the lane's own: `origin`, the checked-out branch's own
    name, in a linked worktree whose lane entry names that branch, all in the same case, as git reads a ref name. None
    for any other push."""
    if not git_calls.is_linked_worktree(call) or not notes_only_push.has_plain_placement(call):
        return None
    pushed = notes_only_push.pushed_branch(call)
    if pushed is None or pushed.remote != REMOTE:
        return None
    current = script_utils.current_branch(call.directory)
    if not current or pushed.branch != current:
        return None
    lane = lane_entries.entry_containing(call.directory)
    if lane is None or lane["branch"] != current:
        return None
    return current


def is_exempt_branch(branch, call, setting):
    """False for main, master, origin's default branch (unknown refuses) and a never-exempt branch, in any case."""
    name = branch.lower()
    if name in git_subcommand_options.PROTECTED_BRANCHES or name in setting.never_exempt:
        return False
    default = script_utils.remote_default_branch(call.directory, LanePushError)
    if default is None:
        return False
    default_name = default.removeprefix(f"{REMOTE}/")
    return name != default_name.lower()


def lane_may_push(command, call, payload_cwd, source=suites_on_github.DEFAULT_SOURCE):
    """True when the setting is on and the push is the sole git command, a plain push of the lane's own branch that is
    no protected, default or never-exempt branch. It records nothing as reviewed. Every error refuses."""
    try:
        setting = suites_on_github.read_setting(source)
        if not setting.on or not is_sole_push_step(command, payload_cwd):
            return False
        branch = own_lane_branch(call)
        if branch is None:
            return False
        return is_exempt_branch(branch, call, setting)
    except (LanePushError, lane_entries.LaneFileError, ValueError, OSError, KeyError, TypeError) as error:
        print(f"[git-discipline-gate] lane push not judged: {error}", file=sys.stderr)
        return False
