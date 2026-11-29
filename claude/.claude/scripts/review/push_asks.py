"""What the unruled phase asks of the checked-out branch of a repo mean for a push of it: nothing, a denial, or a
note. git_discipline_gate.py rule 8 reads it at a `git push` of the checked-out branch."""
import contextlib
import io
import os
import pathlib
import sys
from typing import NamedTuple

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib")]
import ask_outcome_words
import handback_store
import review_asks
import script_utils

GATE_TAG = "[git-discipline-gate]"


class PushAsks(NamedTuple):
    """What stands against a push. `denial` and `note` are texts, or None; at most one is set."""
    denial: str | None
    note: str | None


NOTHING = PushAsks(None, None)


def read_open_row(repo):
    """The unruled open row of `repo`, or None. An entry the store read skips is named on stderr behind GATE_TAG.
    Raises OSError for a store directory that cannot be listed, and what unruled_phase_asks raises."""
    try:
        os.listdir(handback_store.store_dir())
    except FileNotFoundError:
        return None
    captured = io.StringIO()
    try:
        with contextlib.redirect_stderr(captured):
            return handback_store.unruled_phase_asks(repo)
    finally:
        for line in captured.getvalue().splitlines():
            print(f"{GATE_TAG} {line}", file=sys.stderr)


def row_value_problem(open_row):
    """What the checks of handback_store do not cover and this module reads: a context that is no object or whose
    branch is no string, and criteria that are no list of strings. A text naming the bad value, or None."""
    for context in open_row["contexts"]:
        if not isinstance(context, dict):
            return f"a context is no object: {context!r}"
        branch = context.get("branch")
        if branch is not None and not isinstance(branch, str):
            return f"a context branch is no string: {branch!r}"
    for item in open_row["asks"]:
        criteria = item.get(ask_outcome_words.CRITERIA_KEY)
        if criteria is None:
            continue
        if not isinstance(criteria, list) or not all(isinstance(entry, str) for entry in criteria):
            return f"an ask's criteria are no list of strings: {criteria!r}"
    return None


def report_not_read(repo, problem):
    print(f"{GATE_TAG} phase asks of {repo} not read, the push is not checked against them: {problem}",
          file=sys.stderr)


def asks_against_push(folder):
    """The PushAsks for a push of the checked-out branch of `folder`'s repo. Nothing when the folder is in no repo,
    the repo has no unruled open row, or no ask of the row was made on the checked-out branch. A batch that holds a
    user-only ask gives a note, because a session cannot accept it and a denial could leave a lane stuck; any other
    batch gives a denial.
    Fails open on purpose: a store directory that cannot be listed, or a damaged row of this repo, prints a line
    naming the gate on stderr and gives nothing. An entry or line the store read skips is named on stderr, and the
    rest is still judged."""
    repo = script_utils.repo_root(folder)
    if repo is None:
        return NOTHING
    try:
        open_row = read_open_row(str(repo))
    except (handback_store.PhaseAskRowError, OSError) as error:
        report_not_read(repo, error)
        return NOTHING
    if open_row is None:
        return NOTHING
    problem = row_value_problem(open_row)
    if problem:
        report_not_read(repo, problem)
        return NOTHING
    branch = script_utils.branch_or_placeholder(repo)
    on_branch = sum(1 for context in open_row["contexts"] if context.get("branch") == branch)
    if not on_branch:
        return NOTHING

    asks = open_row["asks"]
    user_only = ask_outcome_words.user_only_numbers(asks)
    if user_only:
        return PushAsks(None, note_text(asks, user_only, branch, repo))
    ask_count = len(asks)
    denial = denial_text(ask_count, on_branch, branch, repo)
    return PushAsks(denial, None)


def denial_text(count, on_branch, branch, repo):
    return (f"{GATE_TAG} {count} unruled phase review ask(s) are open in {repo}, {on_branch} of them made on branch "
            f"{branch}. Run `{ask_outcome_words.LIST_COMMAND}` in {repo} and rule each ask; the push passes once "
            "each ask is ruled.")


def note_text(asks, user_only, branch, repo):
    listed = ", ".join(f"{number} ({ask_outcome_words.user_only_reason(asks[number - 1])})" for number in user_only)
    text = (f"{GATE_TAG} note: phase review ask(s) {listed} of the open batch of {repo}, which holds an ask made on "
            f"branch {branch}, are for the user to rule, so the push is not denied. Run "
            f"`{ask_outcome_words.LIST_COMMAND}` in {repo}, hand those asks to the user, and record an outcome as "
            "the user's only after the user gave it.")
    if review_asks.may_reject_wanted(asks):
        text += f" Note: {ask_outcome_words.SESSION_MAY_REJECT_WANTED}."
    return text
