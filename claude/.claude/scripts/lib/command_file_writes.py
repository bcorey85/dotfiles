"""The files a simple command writes by its own words: `tee` files, the files `sed -i` and `perl -i` edit, and the
destination of `cp`, `mv` and `install`. Reads words only, never the disk."""
import os
import typing

import shell_command
import shell_options

SED_PROGRAMS = ("sed", "gsed")
SED_VALUE_OPTIONS = ("-e", "-f", "-l", "--expression", "--file", "--line-length")
SED_SCRIPT_OPTIONS = ("-e", "-f", "--expression", "--file")
PERL_VALUE_LETTERS = "IMCxF"
PERL_CODE_LETTERS = "eE"
COPY_PROGRAMS = ("cp", "mv", "install")
COPY_VALUE_OPTIONS = ("-t", "-S", "-m", "-o", "-g", "--target-directory", "--suffix", "--mode", "--owner", "--group")
COPY_TARGET_OPTIONS = ("-t", "--target-directory")
WRITING_PROGRAMS = ("tee", *SED_PROGRAMS, "perl", *COPY_PROGRAMS)


class OperandWrite(typing.NamedTuple):
    """A written file named by the operand at `position`; for a `--target-directory=DIR` word, the text after `=`.
    `source_name` is the base name a copy takes inside the destination when the destination is a folder;
    `into_folder` says the words alone make it one."""
    position: int
    source_name: str = ""
    into_folder: bool = False


def launched_program(words):
    """(program basename, the words after it) of the WRITING_PROGRAMS program a simple command runs, directly, behind
    wrapper words or through a LAUNCHER_PROGRAMS launcher; None when it runs none. The operands are a suffix of
    `words`."""
    peeled = shell_command.command_after_wrappers(list(words))
    if not peeled:
        return None
    program = os.path.basename(peeled[0])
    if program in WRITING_PROGRAMS:
        return program, peeled[1:]
    if program not in shell_options.LAUNCHER_PROGRAMS:
        return None
    for position, word in enumerate(peeled[1:], start=1):
        if os.path.basename(word) in WRITING_PROGRAMS:
            return os.path.basename(word), peeled[position + 1:]
    return None


def operand_writes(program, operands):
    """The `OperandWrite` of each file `program` writes, given the words after it."""
    if program == "tee":
        return [OperandWrite(position) for position in shell_command.tee_file_positions(operands)]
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
    positions = [position for position in _operand_positions(operands, _sed_takes_next)
                 if not _is_bsd_suffix(operands, position)]
    gives_script = any(sed_gives_script(word) for word in option_words(operands))
    return positions if gives_script else positions[1:]


def _is_bsd_suffix(operands, position):
    # BSD sed takes the word after a bare `-i` as its backup suffix: `sed -i '' s/a/b/ f`.
    return operands[position] == "" and position > 0 and operands[position - 1] == "-i"


def sed_in_place_positions(operands):
    """The positions of the files a `sed -i` edits; empty when no option edits in place."""
    if not any(sed_is_in_place(word) for word in option_words(operands)):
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
    value_letters = shell_command.one_letter_options(SED_VALUE_OPTIONS)
    for letter in word[1:]:
        if letter == "i" or letter in value_letters:
            return letter
    return None


def option_words(operands):
    return [word for word in shell_command.options_before_separator(operands) if word.startswith("-") and word != "-"]


def _sed_takes_next(word):
    # A cluster whose first value letter is its last takes the next word; an `i` before it takes the rest as suffix.
    if word in SED_VALUE_OPTIONS:
        return True
    stop = _sed_cluster_stop(word)
    return stop not in (None, "i") and word.index(stop) == len(word) - 1


def _copy_takes_next(word):
    value_letters = shell_command.one_letter_options(COPY_VALUE_OPTIONS)
    return word in COPY_VALUE_OPTIONS or shell_command.value_letter_ends_cluster(word, value_letters)


def _operand_positions(operands, takes_next):
    # The positions of the operands that are no option and no option's value; the first `--` ends the options.
    positions = []
    skip_next = False
    options_done = False
    for position, word in enumerate(operands):
        if skip_next:
            skip_next = False
            continue
        if not options_done and word == "--":
            options_done = True
            continue
        if not options_done and word.startswith("-") and word != "-":
            skip_next = takes_next(word)
            continue
        positions.append(position)
    return positions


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


def _copy_writes(program, operands):
    # A copy writes into the `-t` folder, or else into its last operand. `install -d` makes folders, no file.
    target_position = None
    for position, word in enumerate(shell_command.options_before_separator(operands)):
        if program == "install" and word.startswith("-") and not word.startswith("--") and "d" in word[1:]:
            return []
        if word in COPY_TARGET_OPTIONS and position + 1 < len(operands):
            target_position = position + 1
        elif word.partition("=")[0] == "--target-directory" and "=" in word:
            target_position = position
        elif word.startswith("-t") and len(word) > 2 and not word.startswith("--"):
            return []
    positions = _operand_positions(operands, _copy_takes_next)
    if target_position is not None:
        sources = positions
    elif len(positions) >= 2:
        target_position, sources = positions[-1], positions[:-1]
    else:
        return []
    into_folder = target_position not in positions or len(sources) > 1
    return [OperandWrite(target_position, os.path.basename(operands[source].rstrip("/")), into_folder)
            for source in sources]
