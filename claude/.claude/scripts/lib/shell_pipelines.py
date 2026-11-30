"""shell_pipelines.py: the steps of a shell command with each group closer joined to the step before it (a `for`,
`while`, `until`, `select` or `if` command read as a group; each `|&` made a `|` step), the last stage of a
pipeline, and whether pipefail is on at a step. Knows shell steps only: no git, no tail.
Owner of the pipefail option names and of a pipeline's last stage. Import it; never read either a second way."""
import itertools
import os
import re

from shell_command import (
    shell_code_argument,
    split_command_steps,
    step_words,
    without_process_substitutions,
    without_substitutions,
)
from shell_statements import shell_code, split_on_pipe_both
from shell_steps import TRAILING_BRACES, group_closes, step_parts

CLOSER_START = re.compile(r"[ \t\n]*[})]")
# Reserved words at a step's start, where the step splitter has already left quoted text out.
LOOP_OR_IF_START = re.compile(r"([ \t\n({]*)(?:for|while|until|select|if)(?=[ \t\n(]|$)")
BODY_START = re.compile(r"[ \t\n]*(?:do|then|else|elif)(?=[ \t\n(]|$)")
END_WORD_START = re.compile(r"[ \t\n]*(?:done|fi)(?=[ \t\n;&|<>)}]|$)")
# A flag word that ends in `o`: `-o`, `+o`, `-eo`, `-euo`. The next word names the option.
OPTION_FLAG = re.compile(r"[-+][A-Za-z]*o$")
PIPEFAIL_NAME = "pipefail"
SETTERS_BY_OPTION_WORDS = ("set", "emulate")


def command_steps(command):
    """The (operator, text) steps of a command, group closers joined to the step before them. Substitutions are
    replaced, so a pipeline inside `$(...)`, `<(...)` or `>(...)` is not read. Process substitutions are read after
    `$(...)` is gone, so one inside a `$(...)` is already out of the text."""
    code = shell_code(command)
    without_command_spans = without_substitutions(code)
    without_spans = without_process_substitutions(without_command_spans)
    steps = split_command_steps(without_spans)
    joined = with_closers_joined(steps)
    grouped = compound_commands_as_groups(joined)
    return with_pipe_both_split(grouped)


def compound_commands_as_groups(steps):
    """The steps with each `for`, `while`, `until`, `select` and `if` command read as a `{ ... }` group, by what a
    step starts with, one step at a time: a leading `do`, `then`, `else` or `elif` is cut; then a leading end word
    (`done`, `fi`) becomes ` }` after the text that follows it, in the same step, and a `;` step of that kind is
    joined to the step before it, so `done > log && C` keeps the chain; else a leading keyword becomes `{ `. Nothing is
    matched across steps, so an unpaired keyword or end word still counts as a brace. Left unread: a `case` command,
    a keyword after `!`, `time` or `|&`, a second end word in a step, and a zsh short form (`for f (a b) cmd`)."""
    grouped = []
    for operator, text in steps:
        body = BODY_START.match(text)
        if body:
            text = text[body.end():]
        end_word = END_WORD_START.match(text)
        if end_word:
            rest = text[end_word.end():]
            if operator == ";" and grouped:
                join_end_word_to_step_before(grouped, rest)
            else:
                grouped.append((operator, (rest + " }").lstrip()))
            continue
        opener = LOOP_OR_IF_START.match(text)
        if opener:
            text = "{ " + opener.group(1) + text[opener.end():]
        grouped.append((operator, text))
    return grouped


def with_closers_joined(steps):
    """The steps with each `;` step that opens on a `}` or `)` appended to the step before it as
    `previous + " " + closer`, so `{ a | tail; } && b` has the pipeline's last stage and the group's end in one step.
    Blank `;` steps right before the closer are dropped first, never the first step. A closer behind `&`, or with no
    step before it, stays as it is."""
    joined = []
    for operator, text in steps:
        if operator != ";" or not CLOSER_START.match(text) or not joined:
            joined.append((operator, text))
            continue
        join_to_step_before(joined, text)
    return joined


def drop_blank_steps_at_end(steps):
    while len(steps) > 1 and steps[-1][0] == ";" and not steps[-1][1].strip():
        steps.pop()


def join_to_step_before(steps, closer):
    """Append the closer to the last step as `previous + " " + closer`, after dropping the blank `;` steps at the
    end."""
    drop_blank_steps_at_end(steps)
    previous_operator, previous_text = steps[-1]
    steps[-1] = (previous_operator, previous_text + " " + closer)


def join_end_word_to_step_before(steps, rest):
    """Join an end word and the text after it to the last step as ` }` after that text. The text goes before the
    closing braces already at the end of the step, so they stay together where the brace count reads them."""
    drop_blank_steps_at_end(steps)
    previous_operator, previous_text = steps[-1]
    trailing = TRAILING_BRACES.search(previous_text)
    if trailing is None or not rest.strip():
        join_to_step_before(steps, (rest + " }").lstrip())
        return
    core = previous_text[:trailing.start()]
    steps[-1] = (previous_operator, core + " " + rest.strip() + " " + trailing.group().strip() + " }")


def with_pipe_both_split(steps):
    """The steps with each `|&` in a step made a `|` step of its own, so a pipeline stage is always a step: the first
    part keeps the step's operator."""
    split = []
    for operator, text in steps:
        parts = split_on_pipe_both(text)
        split.append((operator, parts[0]))
        split.extend(("|", part) for part in parts[1:])
    return split


def command_words(text):
    """The words of the command a piece of text runs, wrapper words dropped."""
    commands = step_words(text)
    if not commands:
        return []
    return commands[0]


def pipes_into_next(steps, index):
    """True when a `|` joins the step at `index` to the step after it."""
    return index + 1 < len(steps) and steps[index + 1][0] == "|"


def is_pipeline_member(steps, index):
    """True when the step is a stage of a pipeline: a `|` joins it to the step before or after it."""
    return steps[index][0] == "|" or pipes_into_next(steps, index)


def last_stage_words(steps, index):
    """The words of the last stage of the pipeline that ends at the step at `index`; None when a `|` follows the step
    or the step is no pipeline."""
    if pipes_into_next(steps, index):
        return None
    if not is_pipeline_member(steps, index):
        return None
    return command_words(step_parts(steps[index][1])[0])


def pipefail_value(word):
    """True for the option name `pipefail`, False for `nopipefail`, None for any other word. Names compare in lower
    case without `_`, so `PIPE_FAIL` and `NO_PIPE_FAIL` read as the same two names."""
    name = word.lower().replace("_", "")
    if name == PIPEFAIL_NAME:
        return True
    if name == "no" + PIPEFAIL_NAME:
        return False
    return None


def pipefail_option(words):
    """True, False or None from each `-o <name>` or `+o <name>` pair in the words (`-eo`, `-euo` too) that names
    pipefail: `-` gives the name's value, `+` the opposite. The last pair wins."""
    state = None
    for flag, name in itertools.pairwise(words):
        if not OPTION_FLAG.match(flag):
            continue
        value = pipefail_value(name)
        if value is None:
            continue
        state = value if flag[0] == "-" else not value
    return state


def last_pipefail_name(words):
    """The value of the last word that names pipefail, None when none does."""
    values = [pipefail_value(word) for word in words]
    named = [value for value in values if value is not None]
    if not named:
        return None
    return named[-1]


def shopt_setting(arguments):
    """The state `shopt` sets: only `-s` or `-u` together with `-o` count, over the letters of all its `-` words."""
    letters = "".join(word[1:] for word in arguments if word.startswith("-"))
    if "o" not in letters or not ("s" in letters or "u" in letters):
        return None
    value = last_pipefail_name([word for word in arguments if not word.startswith("-")])
    if value is None:
        return None
    if "s" in letters:
        return value
    return not value


def pipefail_setting(words):
    """The pipefail state a simple command sets (`set`, `emulate`, `setopt`, `unsetopt`, `shopt`), None when it sets
    none."""
    if not words:
        return None
    command = words[0]
    arguments = words[1:]
    if command in SETTERS_BY_OPTION_WORDS:
        return pipefail_option(arguments)
    if command == "setopt":
        return last_pipefail_name(arguments)
    if command == "unsetopt":
        value = last_pipefail_name(arguments)
        return None if value is None else not value
    if command == "shopt":
        return shopt_setting(arguments)
    return None


def nested_pipefail_start(words, outer_state):
    """The pipefail state the text a step hands on starts with: a shell's `-c` code has that shell's own option, ssh
    text has a new remote shell with it off, and `eval` text keeps the outer state."""
    if shell_code_argument(words) is not None:
        return bool(pipefail_option(words))
    if os.path.basename(words[0]) == "ssh":
        return False
    return outer_state


def pipefail_states(steps, start):
    """One bool per step: whether pipefail is on as that step runs, from `start`. A step in a pipeline is read as
    setting nothing: bash runs it in a subshell, and zsh's last stage, which runs in the current shell, is not told
    apart. The state is saved for each `( )` group a step opens and restored for each it closes,
    after the step's own state is recorded. Braces do not save. A shell-heredoc body is read with the outer shell's
    pipefail state: `bash -o pipefail <<EOF` leaves it off and `set -o pipefail` before a `bash <<EOF` leaves it on."""
    states = []
    saved = []
    current = start
    for index, (_operator, text) in enumerate(steps):
        states.append(current)
        opened, closed = group_closes(text)
        saved.extend([current] * opened)
        if not is_pipeline_member(steps, index):
            core, _tail = step_parts(text)
            setting = pipefail_setting(command_words(core))
            if setting is not None:
                current = setting
        for _group in range(closed):
            if saved:
                current = saved.pop()
    return states
