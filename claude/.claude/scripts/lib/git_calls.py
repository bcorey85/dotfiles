"""The git calls a Bash command makes, and the directory each runs in.

Calls are read in command position, after git's own options (`-C <dir>`, `-c <key=value>`, `--no-pager`) and wrapper
words (env, timeout), and inside `$(...)` and backticks. Heredoc bodies, comments and quoted strings are text, not
calls, except that a `$(...)` or backtick span is still read as a call inside quotes, single or double (the shell
runs it only inside double quotes; the gate deliberately over-reads the single-quoted form). A call's
directory is its `-C` directory, taken relative to the target of an earlier `cd` in the same command, else to the
starting directory. A command with a `cd` after a `(` not preceded by `$` (SUBSHELL_CD matches such a `(` before a
`cd`, quoted or not) follows no `cd`, and a quoted, variable or
substituted target is not read: the call is marked unplaced (`placed` False), as is one that follows a `cd` the gate
does not follow (subshell, `pushd`, `popd`, `builtin cd`, `command cd`, `{ cd`, a `cd` that runs only on a
condition or in a pipeline or background, a `cd` in code-runner text), one run through an `env -C`, `env --chdir`,
`sudo -D` or `sudo --chdir` wrapper, one read from code-runner or launcher text, one with `-c core.worktree` or a
`--config-env` option, and one with a GIT_DIR, GIT_WORK_TREE, GIT_COMMON_DIR, CDPATH, HOME, GIT_CONFIG_COUNT,
GIT_CONFIG_PARAMETERS, GIT_CONFIG_GLOBAL, GIT_CONFIG_SYSTEM or GIT_CONFIG assignment anywhere in the command
(calls inside `$(...)` included).
`is_linked_worktree` reads an unplaced call as a main checkout and asks git (`rev-parse`) about a placed one.
A command that names a code runner
(`bash -c`, eval, xargs, ssh) is read as text: every `git` word in it starts a call.
"""

import os
import re
import subprocess
import sys
from typing import NamedTuple

import bash_ast
import command_words
import git_subcommand_options
import launched_command
import script_core

STACK_MOVE_WORDS = tuple(word for word in command_words.DIRECTORY_MOVE_WORDS if word != command_words.CD_WORD)
# Words in front of a statement's real command: a `cd` behind one of them is not followed.
DIRECTORY_MOVE_PREFIXES = ("{", "builtin", "command", "while", "until", "!")
CD_OPTIONS = ("-L", "-P", "-e", "-@", "--")
# Quote characters left in a raw path word: a quoted string the gate does not read. (The characters the shell expands
# are command_words.UNREAD_FOLDER's.)
UNREAD_PATH_QUOTES = ('"', "'")
# An assignment that moves the repo (`GIT_DIR=x git ...`, `env GIT_WORK_TREE=x git ...`, `export GIT_DIR=x`).
REPO_ENVIRONMENT_NAMES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR")
# An assignment that moves where a `cd` lands (CDPATH, HOME) or sets git config the gate does not read (a
# GIT_CONFIG_COUNT or GIT_CONFIG_PARAMETERS pair can set core.worktree; GIT_CONFIG_GLOBAL, GIT_CONFIG_SYSTEM and
# GIT_CONFIG name a file the command can write first): the call is unplaced, like REPO_ENVIRONMENT_NAMES.
CONFIG_ENVIRONMENT_NAMES = (
    "GIT_CONFIG_COUNT",
    "GIT_CONFIG_PARAMETERS",
    "GIT_CONFIG_GLOBAL",
    "GIT_CONFIG_SYSTEM",
    "GIT_CONFIG",
)
PLACEMENT_ENVIRONMENT_NAMES = (*REPO_ENVIRONMENT_NAMES, "CDPATH", "HOME", *CONFIG_ENVIRONMENT_NAMES)
ASSIGNMENT_WORD = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=")
REDIRECTION_WORD = re.compile(r"^(?:\d*|[&])(?:>>?|<<?[-<]?|<>|>&|<&|\|>)(.*)$")
# Compound kinds whose body runs conditionally, in a loop, or in a subshell (so a `cd` inside is not followed).
CONDITIONAL_COMPOUNDS = frozenset(
    {
        "if",
        "case",
        "case_item",
        "for",
        "select",
        "while",
        "until",
        "subshell",
        "compound_statement",
        "if_statement",
        "case_statement",
        "for_statement",
        "c_style_for_statement",
        "while_statement",
        "until_statement",
        "select_statement",
        "brace_group",
    }
)
# The path component that stands for a `-C` or `cd` target the gate cannot read.
UNREAD_DIRECTORY = "<unread>"
REV_PARSE_TIMEOUT_SECONDS = 10
# The config value of a key set by `--config-env key=VAR`: only the key is known, the value is read from the
# environment at run time. It is in no false set, so every value reader counts the key as set.
CONFIG_FROM_ENVIRONMENT = "<from-env>"


class CommandContext(NamedTuple):
    """What the command around a git call does. `environment_moves_placement` is True when it assigns a name in
    PLACEMENT_ENVIRONMENT_NAMES. `environment_sets_config` is True when it assigns a name in
    CONFIG_ENVIRONMENT_NAMES. `from_code_text` is True for words cut out of code-runner or launcher text, whose
    directory and arguments the runner may rewrite: the call is unplaced. `unfollowed_move` is True when it moves
    its directory in a way the gate does not follow (see `has_unfollowed_directory_move`): the call is unplaced."""

    environment_moves_placement: bool = False
    unfollowed_move: bool = False
    environment_sets_config: bool = False
    from_code_text: bool = False


NO_CONTEXT = CommandContext()


class GitCall(NamedTuple):
    subcommand: str
    arguments: list
    config: dict
    directory: str
    # The `--git-dir` and `--work-tree` option values, joined to the directory; None when the call has none.
    git_dir: str | None = None
    work_tree: str | None = None
    # False when the gate cannot tell which repo the call acts on: a `-C`, `cd`, `--git-dir` or `--work-tree` value it
    # cannot read, a `cd` it does not follow, an `env -C` or `sudo -D` wrapper, text read from a code runner or
    # launcher, a `cd -`, `-c core.worktree`, `--config-env`, or an assignment named in
    # PLACEMENT_ENVIRONMENT_NAMES.
    placed: bool = True
    # True when the command assigns GIT_CONFIG_COUNT, GIT_CONFIG_PARAMETERS, GIT_CONFIG_GLOBAL, GIT_CONFIG_SYSTEM or
    # GIT_CONFIG, which can set any config key.
    environment_sets_config: bool = False


def has_unread_mark(path):
    # command_words.UNREAD_FOLDER owns what the shell expands (a `~user` home and a brace included).
    return command_words.UNREAD_FOLDER.search(path) is not None or any(mark in path for mark in UNREAD_PATH_QUOTES)


def readable_directory(directory):
    """The directory with everything from the first UNREAD_DIRECTORY component on dropped: the last folder the gate
    could read, where a call with an unread target is judged for branch and commit rules."""
    parts = directory.split(os.sep)
    if UNREAD_DIRECTORY not in parts:
        return directory
    readable = os.sep.join(parts[: parts.index(UNREAD_DIRECTORY)])
    if readable:
        return readable
    return os.sep if directory.startswith(os.sep) else "."


def option_path(options, name, directory):
    """The path the last `name` option of git's own options gives, in `--name value` or `--name=value` form, joined to
    `directory`; None when there is none."""
    values = list(command_words.option_values(options, name))
    if not values:
        return None
    return os.path.join(directory, os.path.expanduser(values[-1]))


def git_dir_holder(git_dir):
    """The folder a `--git-dir` value names; a `--git-dir` ending in `.git` stands for the folder that holds it.
    None when there is no `--git-dir`."""
    if git_dir is None:
        return None
    folder = os.path.normpath(git_dir)
    if os.path.basename(folder) == ".git":
        # A relative `.git` has an empty parent: the folder is the current one.
        folder = os.path.dirname(folder) or "."
    return folder


def joined_directory(directory, target):
    """The directory `cd <target>` or `git -C <target>` moves to from `directory`; `directory` when the target is empty.
    A target the gate cannot read, or that starts with `-`, adds the UNREAD_DIRECTORY component, which
    every later join keeps, so `git_call` can tell that the repo is not placed."""
    if not target:
        return directory
    # `cd` options are stripped before this call, so a target that starts with `-` is a folder named so.
    if target.startswith("-") or has_unread_mark(target):
        return os.path.join(directory, UNREAD_DIRECTORY)
    expanded_target = os.path.expanduser(target)
    return os.path.join(directory, expanded_target)


def readable_option_words(resolved_words, blanked_words):
    """The resolved words, with each word that held a quote or an escape cut down to what the gate can read: a word
    that is not an option name becomes `""` (unread), and a quoted `--name=value` keeps its name with the value `""`."""
    words = []
    for resolved, blanked in zip(resolved_words, blanked_words, strict=True):
        if blanked == resolved:
            words.append(resolved)
            continue
        name, equals, _value = resolved.partition("=")
        if resolved.startswith("-") and equals:
            words.append(name + '=""')
        elif resolved.startswith("-"):
            words.append(resolved)
        else:
            words.append('""')
    return words


def config_env_pairs(options):
    """{lowercased key: lowercased variable name} for each `--config-env key=VAR` or `--config-env=key=VAR` option."""
    pairs = {}
    for setting in command_words.option_values(options, "--config-env"):
        key, _equals, variable = setting.partition("=")
        pairs[key.lower()] = variable.lower()
    return pairs


def _without_redirection_words(words, raw_words):
    kept = []
    skip_next = False
    for word, raw in zip(words, raw_words, strict=True):
        if skip_next:
            skip_next = False
            continue
        match = REDIRECTION_WORD.match(raw) if raw == word else None
        if match:
            skip_next = not match.group(1) and not raw.endswith(">&-") and not raw.endswith("<&-")
            continue
        kept.append(word)
    return kept


def call_is_placed(context, wrapper_moves, directory_is_unread, option_paths, config, config_env_settings):
    """True when the gate knows which folder the call runs in: nothing around it, in its wrapper words or in its
    `--git-dir`/`--work-tree` values (`option_paths`) moves or hides the folder."""
    option_values_are_unread = any(has_unread_mark(option_path or "") for option_path in option_paths)
    moves_work_tree_by_config = "core.worktree" in config or bool(config_env_settings)
    return not (
        context.environment_moves_placement
        or wrapper_moves
        or directory_is_unread
        or option_values_are_unread
        or context.from_code_text
        or context.unfollowed_move
        or moves_work_tree_by_config
    )


def git_call(words, directory=".", context=NO_CONTEXT, resolved_words=None):
    """The GitCall the words run from `directory`, once wrapper words and git's own options are dropped; None when
    they run no git subcommand. `context` is what the command around the words does (see `CommandContext`).
    `resolved_words` are the same words with the quotes and escapes removed: the wrapper, the `git`
    word, git's options, the subcommand and the arguments are read from them, so a quoted word counts; the
    `-C`, `--git-dir` and `--work-tree` values are read only when unquoted, so a quoted target stays unread."""
    if resolved_words is None:
        resolved_words = words
    wrapper_moves = launched_command.wrapper_moves_directory(resolved_words)
    argument_words = launched_command.command_after_wrappers(resolved_words)
    if not argument_words or os.path.basename(argument_words[0]).lower() != "git":
        return None
    # The wrappers drop leading words only, so the tail of the blanked words lines up with the resolved ones.
    words = words[len(words) - len(argument_words) :]

    config = {}
    options, index = git_subcommand_options.git_options(argument_words)
    for key, setting in git_subcommand_options.git_c_settings(options).items():
        config[key] = setting.lower()
    config_env_settings = config_env_pairs(options)
    for key in config_env_settings:
        config[key] = CONFIG_FROM_ENVIRONMENT
    # The option names are read from the resolved words, so a quoted or escaped `-C` counts; a quoted value stays
    # unread.
    option_words = readable_option_words(argument_words, words)
    directory_options, _directory_index = git_subcommand_options.git_options(option_words)
    for option, value in directory_options:
        if option == "-C" and value is not None:
            directory = joined_directory(directory, value)
    if index == len(argument_words):
        return None
    directory_is_unread = UNREAD_DIRECTORY in directory.split(os.sep)
    directory = readable_directory(directory)
    git_dir = option_path(directory_options, "--git-dir", directory)
    work_tree = option_path(directory_options, "--work-tree", directory)
    placed = call_is_placed(
        context, wrapper_moves, directory_is_unread, (git_dir, work_tree), config, config_env_settings
    )
    # A redirection (`> main`, `2>&1`) is no argument of the subcommand; a quoted word is never one.
    arguments = _without_redirection_words(argument_words[index + 1 :], words[index + 1 :])
    return GitCall(
        argument_words[index].lower(),
        arguments,
        config,
        directory,
        git_dir,
        work_tree,
        placed,
        context.environment_sets_config,
    )


def tracking_ref_name(remote, branch):
    return f"refs/remotes/{remote}/{branch}"


def has_tracking_ref(top, remote, branch, timeout=None):
    """True when `branch` has a `<remote>/<branch>` ref, so it has been pushed or fetched; False when git fails."""
    ref = f"{tracking_ref_name(remote, branch)}^{{commit}}"
    commit = script_core.git_output(top, "rev-parse", "--verify", "--quiet", ref, timeout=timeout)
    return commit is not None


def is_linked_git_folder(directory, git_dir=None):
    """True when `git -C <directory> [--git-dir <git_dir>]` acts on a linked worktree's git folder: its own folder and
    the common folder differ. Fails closed: a call git cannot answer (no repo, no git, a timeout) reads as a main
    checkout, and a failure to run git is named on stderr."""
    # Not script_utils.git_output: a failure to spawn git is named on stderr, and the gate reads it as a main checkout.
    command = ["git", "-C", directory]
    if git_dir:
        command.append(f"--git-dir={git_dir}")
    command += ["rev-parse", "--absolute-git-dir", "--git-common-dir"]
    try:
        finished = subprocess.run(command, capture_output=True, text=True, timeout=REV_PARSE_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError) as error:
        sys.stderr.write(f"[git_calls] {' '.join(command)} failed ({error}); reading the call as a main checkout\n")
        return False
    lines = finished.stdout.splitlines()
    if finished.returncode != 0 or len(lines) != 2:
        return False
    git_folder, common_folder = (os.path.realpath(os.path.join(directory, line)) for line in lines)
    if git_folder == common_folder:
        return False
    if os.path.basename(common_folder) != ".git":
        # In a bare-repo worktree layout every worktree is linked, so treat the default-branch
        # worktree (main/master) as a main checkout to keep destructive-command protection active.
        branch_command = ["git", "-C", directory]
        if git_dir:
            branch_command.append(f"--git-dir={git_dir}")
        branch_command += ["symbolic-ref", "--short", "-q", "HEAD"]
        try:
            branch_out = subprocess.run(
                branch_command, capture_output=True, text=True, timeout=REV_PARSE_TIMEOUT_SECONDS
            )
        except (OSError, subprocess.SubprocessError):
            return False
        if branch_out.returncode == 0 and branch_out.stdout.strip() in ("main", "master"):
            return False
    return True


def is_linked_worktree(call):
    """True when the repo the call acts on is a linked worktree. Git finds the repo from `--git-dir`, else from the
    call's directory. `--work-tree` moves the checkout: when the call names one, its folder must itself be in a linked
    worktree as well. With `--git-dir` and no `--work-tree`, git takes the call's directory as the work tree, so that
    directory must be in a linked worktree too. Fails closed: a call the gate cannot place, and a repo it cannot
    find, read as a main checkout."""
    if not call.placed:
        return False
    if not is_linked_git_folder(call.directory, call.git_dir):
        return False
    if call.work_tree:
        return is_linked_git_folder(call.work_tree)
    if call.git_dir:
        return is_linked_git_folder(call.directory)
    return True


def _statement_head(statement):
    head = list(statement.words)
    while head and head[0] in DIRECTORY_MOVE_PREFIXES:
        head = head[1:]
    return head


def _statement_is_cd(statement):
    head = _statement_head(statement)
    return bool(head and head[0] == command_words.CD_WORD)


def _has_conditional_cd(parsed):
    previous_is_cd = False
    for index, statement in enumerate(parsed.statements):
        in_block = any(
            (entry[0] if isinstance(entry, tuple) else parsed.compounds[entry].kind) in CONDITIONAL_COMPOUNDS
            for entry in statement.compound
        )
        is_cd = _statement_is_cd(statement)
        if in_block and (is_cd or command_words.CD_WORD in statement.words):
            return True
        if is_cd:
            next_piped = index + 1 < len(parsed.statements) and bash_ast.is_piped(parsed.statements[index + 1])
            in_pipeline = bash_ast.is_piped(statement) or next_piped
            same_line_after_bg = (
                statement.operator == "&"
                and index > 0
                and "\n" not in parsed.text[parsed.statements[index - 1].span.end : statement.span.start]
            )
            if (
                in_pipeline
                or same_line_after_bg
                or bash_ast.step_runs_in_background(parsed, index)
                or bash_ast.step_may_be_skipped(parsed, index)
                or (statement.operator == "&&" and not previous_is_cd)
            ):
                return True
        previous_is_cd = is_cd
    return False


def has_conditional_cd(code):
    """True when a `cd` in `code` may not run unconditionally in the main shell."""
    parsed = bash_ast.read_command(code)
    if not parsed.readable:
        return False
    return _has_conditional_cd(parsed)


def _has_unfollowed_directory_move(parsed):
    """True when any statement moves the directory in a way the gate does not follow: `pushd`/`popd`, a quoted/prefixed
    `cd`, a `cd` in a compound/pipeline/background/conditional position, or a code runner beside a `cd`."""
    has_cd = False
    has_runner = False
    for statement in parsed.statements:
        head = _statement_head(statement)
        if head and head[0] in STACK_MOVE_WORDS:
            return True
        if head and launched_command.names_code_runner(os.path.basename(head[0])):
            has_runner = True
        if _statement_is_cd(statement):
            has_cd = True
            if not statement.raw_words or statement.raw_words[0] != command_words.CD_WORD:
                return True
            cd_args = [word for word in statement.words[1:] if word not in CD_OPTIONS]
            if cd_args and cd_args[0].startswith("-"):
                return True
    if _has_conditional_cd(parsed):
        return True
    return has_runner and has_cd


def has_unfollowed_directory_move(code, follows_cds=True):
    """True when `code` moves its directory in a way the gate does not follow."""
    if not follows_cds:
        return True
    parsed = bash_ast.read_command(code)
    if not parsed.readable:
        return False
    return _has_unfollowed_directory_move(parsed)


def _environment_sets(parsed, names):
    """True when any statement assigns a variable in `names` (bare assignment, `export`, or before `git`)."""
    name_set = set(names)
    for statement in parsed.statements:
        if any(assignment.name in name_set for assignment in statement.assignments):
            return True
        words = list(statement.words)
        if words and words[0] == "export":
            for word in words[1:]:
                match = ASSIGNMENT_WORD.match(word)
                if match and match.group(1) in name_set:
                    return True
        git_positions = [idx for idx, word in enumerate(words) if os.path.basename(word).lower() == "git"]
        if git_positions:
            for word in words[: git_positions[0]]:
                match = ASSIGNMENT_WORD.match(word)
                if match and match.group(1) in name_set:
                    return True
    return False


def command_context(parsed, context):
    """`context` with what the parsed command adds: placement-moving env, config-setting env, and unfollowed moves."""
    environment_moves_placement = context.environment_moves_placement or _environment_sets(
        parsed, PLACEMENT_ENVIRONMENT_NAMES
    )
    environment_sets_config = context.environment_sets_config or _environment_sets(parsed, CONFIG_ENVIRONMENT_NAMES)
    unfollowed_move = context.unfollowed_move or _has_unfollowed_directory_move(parsed)
    return context._replace(
        environment_moves_placement=environment_moves_placement,
        unfollowed_move=unfollowed_move,
        environment_sets_config=environment_sets_config,
    )


def _rebase_exec_texts(words):
    """Return any `--exec` / `-x` command strings passed to `git rebase`."""
    if not words or os.path.basename(words[0]).lower() != "git":
        return []
    _options, index = git_subcommand_options.git_options(words)
    if index >= len(words) or words[index] != "rebase":
        return []
    texts = []
    args = words[index + 1 :]
    idx = 0
    while idx < len(args):
        arg = args[idx]
        if arg in ("--exec", "-x") and idx + 1 < len(args):
            texts.append(args[idx + 1])
            idx += 2
            continue
        if arg.startswith("--exec="):
            texts.append(arg.split("=", 1)[1])
        elif arg.startswith("-x") and len(arg) > 2:
            texts.append(arg[2:])
        idx += 1
    return texts


def _nested_git_calls(text, directory, context):
    found = git_calls(text, directory, context, quoted_only=False)
    return [] if found is bash_ast.UNREADABLE else found


def _runner_git_calls(words, directory, context):
    """Extract git calls hidden inside a code-runner, container, rebase --exec, or launcher command."""
    text_context = context._replace(from_code_text=True)
    nested = launched_command.nested_code_text(words)
    if nested is not None:
        return _nested_git_calls(nested, directory, text_context)
    docker_inner = launched_command.unwrap_docker(words)
    if docker_inner:
        return _runner_git_calls(docker_inner, directory, text_context) or (
            [call] if (call := git_call(docker_inner, directory, text_context, resolved_words=docker_inner)) else []
        )
    rebase_execs = _rebase_exec_texts(words)
    if rebase_execs:
        calls = []
        for cmd_text in rebase_execs:
            calls += _nested_git_calls(cmd_text, directory, text_context)
        return calls
    cmd_name = os.path.basename(words[0])
    if not launched_command.names_code_runner(cmd_name) and not launched_command.runs_through_launcher(words):
        return []
    calls = []
    for idx, word in enumerate(words[1:], start=1):
        if git_subcommand_options.is_git_word(word):
            call = git_call(words[idx:], directory, text_context, resolved_words=words[idx:])
            if call:
                calls.append(call)
        elif "git" in word.lower():
            calls += _nested_git_calls(word, directory, text_context)
    return calls


def _ast_git_calls(parsed, directory, context, quoted_only=False):
    """Extract git calls via `bash_ast` (tree-sitter-bash) and `launched_command.placed_statements`."""
    calls = []
    for placed in launched_command.placed_statements(parsed, directory, peel_containers=False):
        statement = placed.statement
        words = list(statement.words)
        raw_words = list(statement.raw_words)
        if not words:
            continue
        call_dir = placed.directory if placed.directory is not None else directory
        call_ctx = context if placed.directory is not None else context._replace(unfollowed_move=True)
        runner_calls = _runner_git_calls(placed.words, call_dir, call_ctx)
        if runner_calls:
            calls += runner_calls
            continue
        if quoted_only:
            continue
        call = git_call(raw_words, call_dir, call_ctx, resolved_words=words)
        if call:
            calls.append(call)
    return calls


def git_calls(command, directory=".", context=NO_CONTEXT, quoted_only=False):
    """Every GitCall the command makes in command position, those inside `$(...)`, backticks, and code runners
    included. A call runs in the directory an earlier `cd` of the command moved to, else in `directory`. With
    `quoted_only`, only calls inside code-runner or launcher arguments are returned, not top-level git calls.
    `context` holds what the code around the command already does; the command's own text adds to it. Unreadable
    text returns `[]`."""
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return bash_ast.UNREADABLE
    context = command_context(parsed, context)
    return _ast_git_calls(parsed, directory, context, quoted_only=quoted_only)
