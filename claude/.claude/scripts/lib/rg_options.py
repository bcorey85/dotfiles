"""The one owner of ripgrep's option facts: which options take a value, which give the pattern, which run another
program, and the walk that splits an `rg` call's arguments into options and operands."""

from typing import NamedTuple

# rg options that take a value; `--opt=value` is one word and needs no entry.
VALUE_SHORT_OPTIONS = set("efEmjgdtTABCMr")
VALUE_LONG_OPTIONS = {
    "--regexp",
    "--file",
    "--encoding",
    "--max-count",
    "--threads",
    "--glob",
    "--max-depth",
    "--type",
    "--type-not",
    "--after-context",
    "--before-context",
    "--context",
    "--max-columns",
    "--replace",
    "--pre",
    "--pre-glob",
    "--dfa-size-limit",
    "--engine",
    "--regex-size-limit",
    "--iglob",
    "--ignore-file",
    "--max-filesize",
    "--type-add",
    "--type-clear",
    "--color",
    "--colors",
    "--context-separator",
    "--field-context-separator",
    "--field-match-separator",
    "--hostname-bin",
    "--hyperlink-format",
    "--path-separator",
    "--sort",
    "--sortr",
    "--generate",
}
REGEXP_OPTIONS = frozenset({"-e", "--regexp"})
FILE_OPTIONS = frozenset({"-f", "--file"})
PATTERN_OPTIONS = REGEXP_OPTIONS | FILE_OPTIONS
# Options that make rg run another program: a preprocessor, a hostname command or a decompressor.
PROGRAM_OPTIONS = frozenset({"--pre", "--pre-glob", "--hostname-bin", "--search-zip", "-z"})


class RgOption(NamedTuple):
    name: str  # "--glob" or "-e", dashes included, never with a value
    value: str | None  # None for a flag, or for a value option that ends the call


class RgArguments(NamedTuple):
    options: list
    operands: list


def long_option(word, arguments, index):
    """(the option, the index of the next word) for a `--name` or `--name=value` word."""
    name, separator, attached = word.partition("=")
    if separator:
        return RgOption(name, attached), index
    if name not in VALUE_LONG_OPTIONS:
        return RgOption(name, None), index
    if index >= len(arguments):
        return RgOption(name, None), index
    return RgOption(name, arguments[index]), index + 1


def short_cluster_options(word, arguments, index):
    """(the options, the index of the next word) for a `-abc` cluster; a value option takes the rest of the cluster
    or else the next word, and ends the cluster."""
    options = []
    for position, letter in enumerate(word[1:], start=1):
        name = f"-{letter}"
        if letter not in VALUE_SHORT_OPTIONS:
            options.append(RgOption(name, None))
            continue
        attached = word[position + 1 :]
        if attached:
            options.append(RgOption(name, attached))
            return options, index
        if index >= len(arguments):
            options.append(RgOption(name, None))
            return options, index
        options.append(RgOption(name, arguments[index]))
        return options, index + 1
    return options, index


def parse_rg_arguments(arguments):
    """Split the words after `rg` into options (with their values) and operands. Words after `--` are operands."""
    options = []
    operands = []
    index = 0
    while index < len(arguments):
        word = arguments[index]
        index += 1
        if word == "--":
            operands.extend(arguments[index:])
            break
        if word.startswith("--"):
            option, index = long_option(word, arguments, index)
            options.append(option)
            continue
        if word.startswith("-") and len(word) > 1:
            cluster, index = short_cluster_options(word, arguments, index)
            options.extend(cluster)
            continue
        operands.append(word)
    return RgArguments(options, operands)
