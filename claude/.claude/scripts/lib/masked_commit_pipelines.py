"""masked_commit_pipelines.py: whether a `git commit` runs only after the success of a pipeline into tail or head, with
pipefail off. The pipeline takes tail's or head's exit code, so the commit runs even when the command before the pipe
failed.
Owner of that rule. Import it; never read it a second way.

A `for`, `while`, `until` or `if` command is read as a group (shell_pipelines.command_steps), so one between the
pipeline and the commit, a commit inside one, and a pipeline that ends one with the `&&` after it are refused. An `if`
whose condition is the pipeline passes, because the `;` or newline before `then` ends the chain. A `case` command is
not read as a group: its arms are read as plain steps.
A shell-heredoc body is read with the outer command's pipefail state.

The rule fails open on text its readers cannot split, except that a `git commit` whose own arguments hold an unclosed
quote is still refused; the shell rejects such a command."""
import os

import shell_pipelines
from git_commit_calls import git_call_starts
from shell_command import git_subcommand, nested_code_text
from shell_steps import runs_only_after_success

OUTPUT_CUTTERS = frozenset({"tail", "head"})
# One limit for both recursions: the shell text a step hands on, and the text a later commit step hands on.
NESTED_CODE_DEPTH = 3


def part_commits(part, depth):
    """True when one pipe part runs `git commit`, or hands text on that does."""
    words = shell_pipelines.command_words(part)
    for start in git_call_starts(words):
        if git_subcommand(words[start:]) == "commit":
            return True
    return nested_text_commits(words, depth)


def nested_text_commits(words, depth):
    if depth <= 0:
        return False
    text = nested_code_text(words)
    if text is None:
        return False
    steps = shell_pipelines.command_steps(text)
    return any(commits(step_text, depth - 1) for _operator, step_text in steps)


def commits(step, depth):
    """True when a pipe part of the step runs `git commit`, or hands on shell text (`depth - 1` more levels) that
    does."""
    return any(part_commits(part, depth) for part in shell_pipelines.pipe_parts(step))


def ends_in_output_cutter(steps, index):
    words = shell_pipelines.last_stage_words(steps, index)
    if not words:
        return False
    return os.path.basename(words[0]) in OUTPUT_CUTTERS


def commit_hangs_on_pipeline(steps, pipeline_index, commit_indexes):
    """True when the first commit step after the pipeline runs only after its success. The chain is read from the
    pipeline on, so an `||` before it does not count; a later commit is behind the first, so it needs no check."""
    later_commits = [index for index in commit_indexes if index > pipeline_index]
    if not later_commits:
        return False
    steps_from_pipeline = steps[pipeline_index:]
    offset = later_commits[0] - pipeline_index
    return runs_only_after_success(steps_from_pipeline, 0, offset)


def pipeline_masks_commit(steps, states, depth):
    commit_indexes = [index for index, (_operator, text) in enumerate(steps) if commits(text, depth)]
    for index in range(len(steps)):
        if states[index] or not ends_in_output_cutter(steps, index):
            continue
        if commit_hangs_on_pipeline(steps, index, commit_indexes):
            return True
    return False


def nested_text_masks_commit(steps, states, depth):
    """True when shell text a step hands on holds the masked commit."""
    if depth <= 0:
        return False
    for index, (_operator, text) in enumerate(steps):
        for part in shell_pipelines.pipe_parts(text):
            words = shell_pipelines.command_words(part)
            nested = nested_code_text(words)
            if nested is None:
                continue
            start = shell_pipelines.nested_pipefail_start(words, states[index])
            if has_masked_commit(nested, start, depth - 1):
                return True
    return False


def has_masked_commit(command, pipefail=False, depth=NESTED_CODE_DEPTH):
    """True when a step whose pipeline ends in tail or head, with pipefail off, has a later `git commit` step that runs
    only after its success, in the command or in shell text it hands on (down to `depth` levels). A `for`, `while`,
    `until` or `if` command between them is a group the chain passes through."""
    steps = shell_pipelines.command_steps(command)
    states = shell_pipelines.pipefail_states(steps, pipefail)
    if pipeline_masks_commit(steps, states, depth):
        return True
    return nested_text_masks_commit(steps, states, depth)
