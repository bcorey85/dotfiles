"""Step relations over a `ParsedCommand`: which statement may be skipped, runs in the background, surely ran, or sits in
a pipeline. `bash_ast` re-exports every name here, so callers import them from `bash_ast`."""
import itertools

from bash_ast_words import SUBSTITUTION_KINDS

PIPE_OPERATORS = ("|", "|&")
CHAIN_OPERATORS = ("&&", "|", "|&")
SETUP_WORDS = ("cd", "source", ".", "export")


def is_piped(statement):
    """True when the statement's own operator is `|` or `|&`."""
    return statement.operator in PIPE_OPERATORS


def list_operator(statement):
    """The statement's operator with a newline read as `;`."""
    return ";" if statement.operator == "\n" else statement.operator


def _foreign(parsed, anchor, other):
    own = {number for _kind, _part, number in parsed.statements[anchor].compound}
    for kind, _part, number in parsed.statements[other].compound:
        if kind in SUBSTITUTION_KINDS and number not in own:
            return True
    return False


def _visible(parsed, anchor, low, high):
    """The statement positions in low..high that are no part of a substitution inside another statement."""
    high = min(high, len(parsed.statements) - 1)
    return [position for position in range(low, high + 1) if not _foreign(parsed, anchor, position)]


def step_may_be_skipped(parsed, index):
    """True when an `||` before the statement, in the same list (after the last `;`, newline or `&`), can skip it."""
    for position in reversed(_visible(parsed, index, 0, index)):
        operator = parsed.statements[position].operator
        if operator in (";", "&", "\n"):
            return False
        if operator == "||":
            return True
    return False


def _inside_entered_group(parsed, earlier, position):
    own = {number for _kind, _part, number in parsed.statements[earlier].compound}
    entered = [number for _kind, _part, number in parsed.statements[position].compound if number not in own]
    if not entered:
        return False
    return position != parsed.compounds[entered[0]].first


def runs_only_after_success(parsed, earlier, later):
    """True when statement `later` comes after statement `earlier`, which itself is not skipped by an `||`, and runs
    only if `earlier` succeeded. The statement right after `earlier` must be joined by `&&`; after that `&&` and `|`
    keep the chain. A `;`, newline, `||` or `&` ends it, except inside a group that the chain entered."""
    if later <= earlier or step_may_be_skipped(parsed, earlier):
        return False
    for number, position in enumerate(_visible(parsed, earlier, earlier + 1, later)):
        operator = parsed.statements[position].operator
        if number == 0 and operator != "&&":
            return False
        if _inside_entered_group(parsed, earlier, position):
            continue
        if operator not in CHAIN_OPERATORS:
            return False
    return True


def step_runs_in_background(parsed, index):
    """True when the `&&`/`||`/`|` list holding the statement is ended by a lone `&`."""
    return parsed.statements[index].background


def _is_setup_step(statement):
    if statement.words:
        return statement.words[0] in SETUP_WORDS
    return bool(statement.assignments)


def step_surely_ran(parsed, index, succeeded):
    """True when the statement must have run, given only whether the whole command succeeded. After a success every
    `&&` statement ran, but one behind `||` may have been skipped. After a failure the command stopped somewhere
    unknown, so a statement behind `&&` or `||` may never have started, unless every statement before that operator
    only sets up the shell (cd, source, export, a bare assignment). A backgrounded statement never counts."""
    if step_runs_in_background(parsed, index):
        return False
    skipping = ("||",) if succeeded else ("&&", "||")
    positions = _visible(parsed, index, 0, index)
    for earlier, position in itertools.pairwise(positions):
        if parsed.statements[position].operator not in skipping:
            continue
        if succeeded or not _is_setup_step(parsed.statements[earlier]):
            return False
    return True


def pipeline_of(parsed, index):
    """The statements of the pipeline holding statement `index`, in order."""
    positions = _visible(parsed, index, 0, len(parsed.statements) - 1)
    low = positions.index(index)
    high = low
    while low > 0 and is_piped(parsed.statements[positions[low]]):
        low -= 1
    while high + 1 < len(positions) and is_piped(parsed.statements[positions[high + 1]]):
        high += 1
    return tuple(parsed.statements[position] for position in positions[low:high + 1])


def next_in_pipeline(parsed, index):
    """The statement right after statement `index` whose operator is `|` or `|&`, else None."""
    following = _visible(parsed, index, index + 1, len(parsed.statements) - 1)
    if following and is_piped(parsed.statements[following[0]]):
        return parsed.statements[following[0]]
    return None


def last_stage(parsed, index):
    """The statement at `index` when it is the last stage of a pipeline of two or more, else None."""
    statement = parsed.statements[index]
    if is_piped(statement) and next_in_pipeline(parsed, index) is None:
        return statement
    return None
