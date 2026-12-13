"""The files a simple command writes by its own words: `tee` files, the files `sed -i` and `perl -i` edit, and the
destination of `cp`, `mv` and `install`. Reads words only, never the disk."""

import os
import typing

import command_words
import launched_command

SED_PROGRAMS = ("sed", "gsed")
SED_VALUE_OPTIONS = ("-e", "-f", "-l", "--expression", "--file", "--line-length")
SED_SCRIPT_OPTIONS = ("-e", "-f", "--expression", "--file")
SED_CLUSTER_STOPS = (*SED_VALUE_OPTIONS, "-i")
PERL_VALUE_LETTERS = "IMCxF"
PERL_CODE_LETTERS = "eE"
COPY_PROGRAMS = ("cp", "mv", "install")
COPY_VALUE_OPTIONS = ("-t", "-S", "-m", "-o", "-g", "--target-directory", "--suffix", "--mode", "--owner", "--group")
WRITING_PROGRAMS = ("tee", *SED_PROGRAMS, "perl", *COPY_PROGRAMS)


class OperandWrite(typing.NamedTuple):
    """A written file named by the operand at `position`, past its first `prefix_length` characters
    (`--target-directory=DIR`, `-tDIR`). `source_name` is the base name a copy takes inside the destination when the
    destination is a folder; `into_folder` says the words alone make it one."""

    position: int
    source_name: str = ""
    into_folder: bool = False
    prefix_length: int = 0


def launched_program(words):
    """(program basename, the words after it) of the WRITING_PROGRAMS program a simple command runs, directly, behind
    wrapper words or through a LAUNCHER_PROGRAMS launcher; None when it runs none. The operands are a suffix of
    `words`."""
    peeled = launched_command.command_after_wrappers(list(words))
    if not peeled:
        return None
    program = os.path.basename(peeled[0])
    if program in WRITING_PROGRAMS:
        return program, peeled[1:]
    if program not in launched_command.LAUNCHER_PROGRAMS:
        return None
    return launched_command.launched_command(peeled[1:], WRITING_PROGRAMS)


def operand_writes(program, operands):
    """The `OperandWrite` of each file `program` writes, given the words after it."""
    if program == "tee":
        return [OperandWrite(position) for position in command_words.tee_file_positions(operands)]
    if program in SED_PROGRAMS:
        return [OperandWrite(position) for position in sed_in_place_positions(operands)]
    if program == "perl":
        return [OperandWrite(position) for position in _perl_in_place_positions(operands)]
    return _copy_writes(program, operands)


def sed_is_in_place(word):
    """True for a sed option word that edits in place: `--in-place[=SUFFIX]`, or `i` in a short cluster before any
    letter that takes a value."""
    if word.startswith("--"):
        return word.partition("=")[0] == "--in-place"
    return _sed_cluster_stop(word) == "i"


def sed_file_positions(operands):
    """The positions of the files sed reads among the words after it: every operand but an option, an option's value
    and, when no `-e`/`-f` gives the script, the first operand (the script)."""
    positions = [
        position
        for position in command_words.operand_positions(operands, _sed_takes_next)
        if not _is_bsd_suffix(operands, position)
    ]
    gives_script = any(sed_gives_script(word) for word in command_words.option_words(operands))
    return positions if gives_script else positions[1:]


def _is_bsd_suffix(operands, position):
    # BSD sed takes the word after a bare `-i` as its backup suffix: `sed -i '' s/a/b/ f`.
    return operands[position] == "" and position > 0 and operands[position - 1] == "-i"


def sed_in_place_positions(operands):
    """The positions of the files a `sed -i` edits; empty when no option edits in place."""
    if not any(sed_is_in_place(word) for word in command_words.option_words(operands)):
        return []
    return sed_file_positions(operands)


def sed_gives_script(word):
    """True for a sed option word that gives the script: `--expression` or `--file` (with or without `=`), or a short
    cluster whose first value letter is `e` or `f`."""
    if word.startswith("--"):
        return word.partition("=")[0] in SED_SCRIPT_OPTIONS
    return _sed_cluster_stop(word) in ("e", "f")


def _sed_cluster_stop(word):
    # The first letter of a short sed cluster that takes the rest of the word or the next one: `i` (its backup
    # suffix) or a value letter; None when none does.
    return command_words.first_value_letter(word, SED_CLUSTER_STOPS)


def _sed_takes_next(word):
    # A cluster whose first value letter is its last takes the next word; an `i` before it takes the rest as suffix.
    if word in SED_VALUE_OPTIONS:
        return True
    stop = _sed_cluster_stop(word)
    return stop not in (None, "i") and word.index(stop) == len(word) - 1


def _copy_takes_next(word):
    value_letters = command_words.one_letter_options(COPY_VALUE_OPTIONS)
    if word in COPY_VALUE_OPTIONS or _is_long_target_option(word):
        return True
    return command_words.value_letter_ends_cluster(word, value_letters)


def _perl_in_place_positions(operands):
    # perl reads its options up to the first operand. `-i` takes the rest of its cluster as a backup suffix; `-e`
    # and `-E` take the next word as code, which leaves no operand for a script file.
    in_place = False
    gives_code = False
    position = 0
    while position < len(operands) and operands[position].startswith("-") and operands[position] != "-":
        word = operands[position]
        position += 1
        if word == "--":
            break
        letter = _perl_cluster_stop(word)
        if letter == "i":
            in_place = True
            continue
        if letter is None or letter not in PERL_CODE_LETTERS:
            continue
        gives_code = True
        if word.endswith(letter):
            position += 1
    if not in_place:
        return []
    files = list(range(position, len(operands)))
    return files if gives_code else files[1:]


def _perl_cluster_stop(word):
    # The first letter of a perl option cluster that ends it: `i`, a code letter or a value letter; None when none
    # does.
    if word.startswith("--"):
        return None
    for letter in word[1:]:
        if letter == "i" or letter in PERL_CODE_LETTERS or letter in PERL_VALUE_LETTERS:
            return letter
    return None


def _is_long_target_option(name):
    return command_words.is_long_prefix(name, "--target-directory", "--t")


def _target_prefix_length(word):
    # For an option word that names the target folder: how many of its characters come before the folder, or 0 when
    # the folder is the next word. None for any other word.
    if word.startswith("--"):
        name, equals, _folder = word.partition("=")
        if not _is_long_target_option(name):
            return None
        return len(name) + 1 if equals else 0
    if command_words.first_value_letter(word, COPY_VALUE_OPTIONS) != "t":
        return None
    prefix_length = word.index("t") + 1
    return prefix_length if prefix_length < len(word) else 0


def _makes_folders(word):
    if not command_words.is_short_cluster(word):
        return False
    value_letters = command_words.one_letter_options(COPY_VALUE_OPTIONS)
    return "d" in command_words.flags_before_value(word, value_letters)


def _copy_writes(program, operands):
    # A copy writes into the `-t` folder, or else into its last operand. `install -d` makes folders, no file.
    target_position = None
    target_prefix_length = 0
    for position, word in enumerate(command_words.options_before_separator(operands)):
        if program == "install" and _makes_folders(word):
            return []
        prefix_length = _target_prefix_length(word)
        if prefix_length is None:
            continue
        if prefix_length:
            target_position, target_prefix_length = position, prefix_length
        elif position + 1 < len(operands):
            target_position = position + 1
    positions = command_words.operand_positions(operands, _copy_takes_next)
    if target_position is not None:
        sources = positions
    elif len(positions) >= 2:
        target_position, sources = positions[-1], positions[:-1]
    else:
        return []
    into_folder = target_position not in positions or len(sources) > 1
    return [
        OperandWrite(target_position, os.path.basename(operands[source].rstrip("/")), into_folder, target_prefix_length)
        for source in sources
    ]
