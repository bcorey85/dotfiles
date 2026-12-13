"""Push review-reminder and refspec-expansion checks for gates/git_discipline_gate.py."""

import functools
import os

import bash_ast
import command_words
import git_destructive_calls
import git_subcommand_options
import launched_command
import review_credit
import script_utils
from command_words import flags_before_value, is_long_prefix, is_short_cluster
from git_calls import git_dir_holder
from git_subcommand_options import refspecs_without_tag_pairs

REVIEW_REMINDER_PREFIX = "[git-discipline-gate] reminder, the call still runs:"
PUSH_STALE_REMINDER = (
    f"{REVIEW_REMINDER_PREFIX} code paths changed since the last recorded review; "
    f"run {review_credit.BRANCH_CREDIT_STEP} before merge"
)
NOT_JUDGED_PUSH_REMINDER = (
    f"{REVIEW_REMINDER_PREFIX} a git merge, rebase, cherry-pick or pull runs before this "
    f"push in the same command, so the gate did not read the tree it pushes: run "
    f"{review_credit.BRANCH_CREDIT_STEP} before merge"
)

# The push options after which a push sends no checked-out branch alone: every branch, or a deletion.
NO_BRANCH_PUSH_OPTIONS = (("--all", "--al"), ("--branches", "--b"), ("--mirror", "--m"), ("--delete", "--de"))
TAGS_OPTION = ("--tags", "--ta")
REF_MOVING_COMMANDS = ("merge", "rebase", "cherry-pick", "pull")
NOT_JUDGED = object()


def repo_folder_of_call(call, directory):
    """The folder whose repo and index a call reads: the `--git-dir` holder it names, else `directory`;
    `--work-tree` does not choose the repo or index."""
    holder = git_dir_holder(call.git_dir)
    if holder is not None:
        return holder
    return directory


def opens_pull_request(command):
    """True when a step of the command runs `gh pr create`."""
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return False
    for statement in parsed.statements:
        words = list(statement.words)
        if len(words) >= 3 and os.path.basename(words[0]) == "gh" and words[1:3] == ["pr", "create"]:
            return True
    return False


def judged_push_folders(command, calls, payload_cwd):
    """The (folder, call) pairs the review reminder judges, computed once per command: each `git push` call with
    its folder, and a `gh pr create` at the hook's cwd with no call."""
    judged = [(call.directory, call) for call in calls if call.subcommand == "push"]
    if opens_pull_request(command):
        judged.append((payload_cwd, None))
    return judged


def push_sends_checked_out_branch(call, folder):
    """True for a `git push` with no refspec, or with a refspec whose source is HEAD, `@` or the branch checked out in
    `folder` (`refs/heads/`, `heads/` and a leading `+` dropped). A deletion, `--all`, `--branches`, `--mirror`, a push
    that sends only tags (`--tags` with no refspec, or `tag <name>` pairs) and another source pass. `--tags` and `tag
    <name>` do not exempt a refspec listed beside them. Limits: a `$(...)` or `$VAR` refspec, `:` (matching push) and
    a revision such as `HEAD~0` pass; the value word of an option that is not in PUSH_VALUE_OPTIONS as spelled (a
    cluster `-uo x`, an abbreviation `--push-opt x`, `--recurse-submodules check`) is read as the remote or a
    refspec."""
    words = git_destructive_calls.push_arguments(call)
    value_letters = command_words.one_letter_options(git_destructive_calls.PUSH_VALUE_OPTIONS)
    pushes_tags = False
    for word in words:
        if any(is_long_prefix(word, *option) for option in NO_BRANCH_PUSH_OPTIONS):
            return False
        if is_long_prefix(word, *TAGS_OPTION):
            pushes_tags = True
        if is_short_cluster(word) and "d" in flags_before_value(word, value_letters):
            return False
    all_refspecs = [word for word in words if not word.startswith("-")][1:]
    if not all_refspecs:
        return not pushes_tags
    refspecs = refspecs_without_tag_pairs(all_refspecs)
    branch = script_utils.current_branch(folder)
    for refspec in refspecs:
        source = refspec.partition(":")[0].lstrip("+").removeprefix("refs/heads/")
        # A branch literally named `heads/x` still matches its own plain name.
        if source and (source in ("HEAD", "@", branch) or source.removeprefix("heads/") == branch):
            return True
    return False


def earlier_ref_mover_in_repo(call, calls, folder):
    """The subcommand of an earlier ref-moving git call (`merge`, `rebase`, `cherry-pick`, `pull`, else `commit`)
    before `call` in the same command and `folder`, or None."""
    target_real = os.path.realpath(folder)
    saw_commit = False
    for earlier in calls:
        if earlier is call:
            break
        earlier_folder = repo_folder_of_call(earlier, earlier.directory)
        if os.path.realpath(earlier_folder) != target_real:
            continue
        if earlier.subcommand in REF_MOVING_COMMANDS:
            return earlier.subcommand
        if earlier.subcommand == "commit":
            saw_commit = True
    return "commit" if saw_commit else None


def judged_target(calls, call, folder):
    """The tree rule 8 judges: "HEAD", None (the work tree) when a `commit` runs earlier in the same folder, or
    NOT_JUDGED when a ref-moving command runs earlier there."""
    if call is None:
        return "HEAD"
    mover = earlier_ref_mover_in_repo(call, calls, folder)
    if mover in REF_MOVING_COMMANDS:
        return NOT_JUDGED
    if mover == "commit":
        return None
    return "HEAD"


def unrecorded_push_reminder(folder, call, target):
    if call is not None and not push_sends_checked_out_branch(call, folder):
        return None
    is_push = call is not None
    unreviewed = review_credit.unreviewed_push(folder, target=target, over_upstream=is_push)
    # An unreadable base gives no reminder: a repo with no base ref cannot be judged.
    if unreviewed.problem and unreviewed.readable:
        return f"{REVIEW_REMINDER_PREFIX} {unreviewed.problem}"
    return None


def recorded_push_reminder(folder, target, credit):
    if target is None:
        work_tree_credit = review_credit.check_credit(folder, target=None)
        if work_tree_credit.status != review_credit.CREDIT_MATCHED:
            return PUSH_STALE_REMINDER
        return None
    if credit.status == review_credit.CREDIT_CHANGED:
        return PUSH_STALE_REMINDER
    return None


def review_reminder(calls, judged_pushes):
    """Rule 8: the reminder text for a `git push` or `gh pr create` whose repo's HEAD holds code changed since the
    last credited review, or, in a repo with no credit row, code that review_credit.unreviewed_push flags on a push
    that sends the checked-out branch; None when nothing is flagged. It never blocks. `gh pr create` is judged at
    the hook's cwd, with no call, against the base rather than the tracking ref. A push chained after
    `merge`/`rebase`/`cherry-pick`/`pull` gets NOT_JUDGED_PUSH_REMINDER (the gate reads HEAD before the mover runs);
    a push chained after `commit` is judged on the working tree it will commit."""
    for directory, call in judged_pushes:
        folder = directory
        if call is not None:
            folder = repo_folder_of_call(call, directory)
        target = judged_target(calls, call, folder)
        if target is NOT_JUDGED:
            return NOT_JUDGED_PUSH_REMINDER
        credit = review_credit.check_credit(folder)
        if credit.status == review_credit.CREDIT_NO_RECORD:
            reminder = unrecorded_push_reminder(folder, call, target)
        else:
            reminder = recorded_push_reminder(folder, target, credit)
        if reminder:
            return reminder
    return None


def moved_head_before(call, calls, folder):
    """True when a placed `switch` or HEAD-moving `checkout` runs before `call` in the same command and `folder`."""
    for earlier in calls:
        if earlier is call:
            return False
        if not earlier.placed:
            continue
        earlier_folder = repo_folder_of_call(earlier, earlier.directory)
        if os.path.realpath(earlier_folder) != os.path.realpath(folder):
            continue
        names_tracked_path = functools.partial(script_utils.tracks_path, earlier_folder)
        if git_destructive_calls.moves_head(earlier, names_tracked_path):
            return True
    return False


def _node_has_shell_expansion(node):
    """True when `node` holds a `$` or backtick expansion outside single quotes and not backslash-escaped."""
    if node.kind in ("expansion", "simple_expansion", "command_substitution", "arithmetic_expansion"):
        return True
    if node.kind in ("raw_string", "ansi_c_string"):
        return False
    return any(_node_has_shell_expansion(child) for child in node.children)


def _push_positional_nodes(words, nodes):
    positionals = []
    pos = 0
    while pos < len(words):
        word = words[pos]
        if word == "--":
            positionals.extend(nodes[pos + 1 :])
            break
        if word in git_destructive_calls.PUSH_VALUE_OPTIONS:
            pos += 2
            continue
        if not word.startswith("-"):
            positionals.append(nodes[pos])
        pos += 1
    return positionals


def raw_push_has_expanding_refspec(command):
    """True when any `git push` step in `command` has a refspec word holding an unquoted shell expansion."""
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return False
    for statement in parsed.statements:
        words = list(statement.words)
        nodes = list(statement.word_nodes)
        peeled = launched_command.command_after_wrappers(words)
        if not peeled or not git_subcommand_options.is_git_word(peeled[0]):
            continue
        shift = len(words) - len(peeled)
        peeled_nodes = nodes[shift:]
        _options, index = git_subcommand_options.git_options(peeled)
        if index >= len(peeled) or peeled[index] != "push":
            continue
        positionals = _push_positional_nodes(peeled[index + 1 :], peeled_nodes[index + 1 :])
        if any(_node_has_shell_expansion(node) for node in positionals[1:]):
            return True
    return False
