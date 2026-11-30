"""The words of an `rg` call: its option table and the walk over its arguments. Standard library only.

Owner of which `rg` options take a value, which give the pattern and which search no input. The rg path gate and the
plan ban check both read a call through `read_rg_words`."""
from typing import NamedTuple

# rg options that take a value. The walk needs no entry for `--opt=value`; the ban check allows that form only for a
# name listed here.
VALUE_SHORT_OPTIONS = set("efEmjgdtTABCMr")
VALUE_LONG_OPTIONS = {
    "--regexp", "--file", "--encoding", "--max-count", "--threads", "--glob", "--max-depth", "--type", "--type-not",
    "--after-context", "--before-context", "--context", "--max-columns", "--replace", "--pre", "--pre-glob",
    "--dfa-size-limit", "--engine", "--regex-size-limit", "--iglob", "--ignore-file", "--max-filesize",
    "--type-add", "--type-clear", "--color", "--colors", "--context-separator", "--field-context-separator",
    "--field-match-separator", "--hostname-bin", "--hyperlink-format", "--path-separator", "--sort", "--sortr",
    "--generate",
}
PATTERN_SHORT_OPTIONS = set("ef")
PATTERN_LONG_OPTIONS = {"--regexp", "--file"}
# Options after which rg searches no input at all, or the working directory.
NO_SEARCH_OPTIONS = {"--files", "--type-list", "--help", "-h", "--version", "-V", "--generate", "--pcre2-version"}


class RgWords(NamedTuple):
    options: list        # (name, value or None) in order; a cluster is split into single letters
    option_words: list   # option words as written, without values given as a separate word
    positionals: list
    dangling: bool       # the last option lacks its value


def is_rg(word):
    return word == "rg" or word.endswith("/rg")


def _short_cluster(word, arguments, index):
    """(options, whether a value is missing, index after the words this cluster took) for a `-abc` word. The first
    letter that takes a value takes the rest of the word as its value, with one leading `=` cut, else the next word."""
    options = []
    for position, letter in enumerate(word[1:], start=1):
        name = f"-{letter}"
        if letter not in VALUE_SHORT_OPTIONS:
            options.append((name, None))
            continue
        attached = word[position + 1:]
        if attached:
            options.append((name, attached.removeprefix("=")))
            return options, False, index
        if index < len(arguments):
            options.append((name, arguments[index]))
            return options, False, index + 1
        options.append((name, None))
        return options, True, index
    return options, False, index


def _long_option(word, arguments, index):
    """((name, value or None), whether a value is missing, index after the words this option took)."""
    name, equals, value = word.partition("=")
    if equals:
        return (name, value), False, index
    if name not in VALUE_LONG_OPTIONS:
        return (name, None), False, index
    if index < len(arguments):
        return (name, arguments[index]), False, index + 1
    return (name, None), True, index


def read_rg_words(arguments):
    """The options, option words and positional words of the arguments after `rg`. A word after `--` is positional."""
    options = []
    option_words = []
    positionals = []
    dangling = False
    index = 0
    while index < len(arguments):
        word = arguments[index]
        index += 1
        if word == "--":
            positionals.extend(arguments[index:])
            break
        if word.startswith("--"):
            option, lacks_value, index = _long_option(word, arguments, index)
            options.append(option)
            option_words.append(word)
            dangling = dangling or lacks_value
        elif word.startswith("-") and len(word) > 1:
            found, lacks_value, index = _short_cluster(word, arguments, index)
            options.extend(found)
            option_words.append(word)
            dangling = dangling or lacks_value
        else:
            positionals.append(word)
    return RgWords(options, option_words, positionals, dangling)


def gives_pattern(name):
    if name in PATTERN_LONG_OPTIONS:
        return True
    return not name.startswith("--") and name[1:] in PATTERN_SHORT_OPTIONS


def takes_value(name):
    if name.startswith("--"):
        return name in VALUE_LONG_OPTIONS
    return name[1:] in VALUE_SHORT_OPTIONS


def option_arguments(options):
    """The argument words of (name, value or None) pairs: a long value as `--name=value`, a short one as two words."""
    words = []
    for name, value in options:
        if value is None:
            words.append(name)
        elif name.startswith("--"):
            words.append(f"{name}={value}")
        else:
            words.extend([name, value])
    return words


def positional_count_and_flags(arguments):
    """(positional words, whether -e/-f/--regexp/--file gave the pattern, whether a no-search option is present)."""
    words = read_rg_words(arguments)
    has_pattern_option = any(gives_pattern(name) for name, _value in words.options)
    has_no_search = any(word.split("=", 1)[0] in NO_SEARCH_OPTIONS for word in words.option_words)
    return words.positionals, has_pattern_option, has_no_search
