"""Option facts for git: git's own options before the subcommand (`git_options`, `git_subcommand`,
`git_c_directory`), false config values, the protected branch names, how `checkout`, `switch` and `restore` options
take their values, and `--pathspec-from-file` (shared by checkout, restore and commit), and the
`refspecs_without_tag_pairs` push helper. The git discipline gate (which imports the refspec helper) and
git_destructive_calls.py import them from here. Imports command_words only."""

import os
import posixpath
import re

from command_words import (
    UNREAD_FOLDER,
    command_options,
    flags_before_value,
    is_long_prefix,
    is_short_cluster,
    option_values,
    path_word,
    path_word_is_absolute,
)

# A remote or branch name with no mark a shell, a glob or a refspec reads: no `+`, `*`, `$`, `:` or `{`.
PLAIN_NAME = re.compile(r"[A-Za-z0-9_.][A-Za-z0-9_./-]*")

PROTECTED_BRANCHES = {"main", "master"}
# Every value git reads as false for a boolean setting; the config values are already lowercased.
GIT_FALSE_VALUES = {"false", "no", "off", "0", ""}
# git accepts `--c` as `--conflict` on checkout; on switch `--c` is ambiguous and git refuses it, so the wider match
# only blocks calls git would reject.
CONFLICT_SHORTEST = "--c"
# `restore -s<tree>` and `-U<n>` take a value, so the letters after them are not flags.
RESTORE_VALUE_LETTERS = "sU"
# `checkout -b|-B` and `switch -c|-C` take the new branch name, so the letters after them are not flags.
SWITCH_VALUE_LETTERS = {"checkout": "bB", "switch": "cC"}


def is_pathspec_from_file(argument):
    """True when the argument, with or without a `=value`, is `--pathspec-from-file` or an accepted abbreviation."""
    return is_long_prefix(argument.split("=")[0], "--pathspec-from-file", "--pathspec-fr")


def restore_stages(argument):
    """True when one `restore` option is `--staged` (or an abbreviation) or a short cluster holding `S`."""
    if is_short_cluster(argument):
        return "S" in flags_before_value(argument, RESTORE_VALUE_LETTERS)
    return is_long_prefix(argument, "--staged", "--st")


def restore_restores_worktree(argument):
    """True when one `restore` option is `--worktree` (or an abbreviation) or a short cluster holding `W`."""
    if is_short_cluster(argument):
        return "W" in flags_before_value(argument, RESTORE_VALUE_LETTERS)
    return is_long_prefix(argument, "--worktree", "--w")


def discards_on_switch(argument, value_letters):
    """True for `-f`, `--force` and `--discard-changes`, which reset the index to the target branch. value_letters are
    the cluster letters that take the branch name."""
    if is_short_cluster(argument):
        return "f" in flags_before_value(argument, value_letters)
    return is_long_prefix(argument, "--force", "--f") or is_long_prefix(argument, "--discard-changes", "--di")


def is_orphan_option(argument):
    """True for `--orphan`, its abbreviations, and `--orphan=<branch>`."""
    option_name = argument.split("=")[0]
    return is_long_prefix(option_name, "--orphan", "--or")


def takes_separate_value(argument):
    # `--conflict <style>`, `--pathspec-from-file <file>`, `--unified <n>`, `--inter-hunk-context <n>` and a short
    # cluster ending in `U` (`-U <n>`, `-pU <n>`) carry their value in the next word.
    if is_short_cluster(argument):
        return argument.endswith("U")
    if is_long_prefix(argument, "--conflict", CONFLICT_SHORTEST):
        return True
    if is_long_prefix(argument, "--unified", "--u"):
        return True
    if is_long_prefix(argument, "--inter-hunk-context", "--in"):
        return True
    return "=" not in argument and is_pathspec_from_file(argument)


def refspecs_without_tag_pairs(refspecs):
    """The refspecs with each `tag` word and the tag name after it dropped, so `tag tag HEAD` keeps HEAD."""
    kept = []
    index = 0
    while index < len(refspecs):
        if refspecs[index] == "tag":
            index += 2
            continue
        kept.append(refspecs[index])
        index += 1
    return kept


def is_plain_name(name):
    """True for a remote or branch name made of plain characters, outside `refs/` and with no `..`."""
    if PLAIN_NAME.fullmatch(name) is None:
        return False
    return not name.startswith("refs/") and ".." not in name


# git's own options that take the next word as their value.
GIT_VALUE_OPTIONS = {
    "-C",
    "-c",
    "--git-dir",
    "--work-tree",
    "--namespace",
    "--config-env",
    "--super-prefix",
    "--attr-source",
}
GIT_GLOBAL_FLAGS = (
    "-p",
    "--paginate",
    "-P",
    "--no-pager",
    "--bare",
    "--no-replace-objects",
    "--literal-pathspecs",
    "--glob-pathspecs",
    "--noglob-pathspecs",
    "--icase-pathspecs",
    "--no-optional-locks",
    "--no-lazy-fetch",
    "--no-advice",
    "--exec-path",
)
# Options that take a value in the `--name=value` form; --exec-path takes one only in this form.
GIT_EQUALS_OPTIONS = GIT_VALUE_OPTIONS | {"--exec-path"}
# The `-c` settings that move no directory, in lower case: git reads section and key names without case.
DIRECTORY_FREE_CONFIG = ("alias.", "core.editor=", "sequence.editor=", "user.name=", "user.email=")


def is_known_git_global_option(option):
    name, has_value, _ = option.partition("=")
    return option in GIT_GLOBAL_FLAGS or (bool(has_value) and name in GIT_EQUALS_OPTIONS)


def git_c_settings(options):
    """The `-c key=value` settings in git_options output, as {lowercased key: raw value}; the last one wins. A bare
    `-c key` is read by git as true, so it is stored as "true"; `-c key=` stays empty."""
    settings = {}
    for option, value in options:
        if option == "-c" and value is not None:
            key, equals, setting = value.partition("=")
            settings[key.lower()] = setting if equals else "true"
    return settings


def git_options(words):
    """The (option, value) pairs of git's own options in the words of a git call, and the index of the first word
    after them; a flag's value is None."""
    return command_options(words, GIT_VALUE_OPTIONS)


def is_git_word(word):
    """True when the word's base name is `git`, so a path to git counts."""
    return posixpath.basename(word) == "git"


def git_subcommand(words):
    """The subcommand of the git call in the words, after git's own options; None when it names none."""
    _options, index = git_options(words)
    if index == len(words):
        return None
    return words[index]


def git_c_directory(words, directory):
    """The directory a git call in `words` runs in, from `directory`, moved by each `-C <dir>` before the subcommand
    (`~` expanded; a `-c alias.<name>=<value>`, `-c core.editor=<value>`, `-c sequence.editor=<value>`,
    `-c user.name=<value>` or `-c user.email=<value>` moves nothing). None when git's options are ones the gate does
    not follow: `--git-dir`, `--work-tree`, `--config-env`, any other `-c`, a `-C` with no or an empty value or a
    value the shell expands (`$X`, a substitution, a glob, a `~user` home, a brace), or an option git
    is not known to have."""
    options, _index = git_options(words)
    for option, value in options:
        if option == "-C":
            if not value or UNREAD_FOLDER.search(value):
                return None
            directory = os.path.normpath(os.path.join(directory, path_word(value)))
            continue
        if option == "-c" and (value or "").lower().startswith(DIRECTORY_FREE_CONFIG):
            continue  # moves no directory; the caller reads what an alias expands to
        if not is_known_git_global_option(option) or option.startswith(("--git-dir", "--work-tree", "--config-env")):
            return None
    return directory


def git_c_is_absolute(words):
    """True when a `-C` value of the git call in `words` is an absolute path once quotes are dropped and `~`
    is expanded (see `command_words.path_word_is_absolute`)."""
    options, _index = git_options(words)
    return any(path_word_is_absolute(value) for value in option_values(options, "-C"))
