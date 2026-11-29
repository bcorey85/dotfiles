---
type: "Change"
change_type: "added"
title: "git-discipline gate refuses a commit a pipeline into tail guards"
description: "The git-discipline gate denies a Bash command where a git commit runs only after the success of a pipeline that ends in tail or head with pipefail off, because the pipeline takes tail's exit code and the commit runs after a failed check. The approved form and pipefail pass."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T02:24:16-06:00"}
seq: 1
kind: "fix"
components: ["script/git-discipline-gate"]
evidence: ["incident"]
watches: []
test: "tests/scripts/test_git_discipline_gate.py::MaskedCommitGateTest::test_a_commit_after_a_pipeline_into_tail_is_denied"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

Rule 13 of the gate calls `masked_commit_pipelines.has_masked_commit`. A new `shell_pipelines.py` reads the steps of a command (group closers joined to the step before them), a pipeline's last stage and the pipefail state at each step. The rule denies a `git commit` that follows `&&` any number of steps after a pipeline into tail or head, in plain, paren and brace form and in nested shell text. A `for`, `while`, `until`, `select` or `if` command is read as a group, so one between the pipeline and the commit, a commit inside one, and a pipeline that ends one with the `&&` after it are denied; a `case` command is not read as a group: its arms are read as plain steps. The deny text names `cmd > log; rc=$?; tail log; [ $rc -eq 0 ] && git commit` as the approved form. `set -o pipefail` and `setopt pipefail` pass, and so do `emulate -o`, `shopt -so` and a shell's own `-o pipefail` before `-c`. `set -opipefail`, `zsh --pipefail -c` and `options[pipefail]=on` stay refused.

A pipeline inside `$(...)`, backticks, `<(...)` or `>(...)` is not read, so `x=$(check | tail) && git commit` and `diff <(a | head) b && git commit` pass. For `$(...)` that is 2 past commands, both informational pipelines (`f=$(ls | head -1) && git add "$f" && git commit`), where reading it would deny a commit after no check. No history count was run for `<(...)` or `>(...)`.

Known limits, 0 in past commands each: `if x; then a | tail; else b; fi && git commit` and the `elif` form pass; a `for`, `while`, `until`, `select` or `if` after `!`, `time` or `|&`, a second end word in one step, a zsh short form, and a `${...}` redirect target after an end word that holds a `;` or a blank before its `}` are read wrongly; a shell-heredoc body is read with the outer shell's pipefail state; a chain with `||` after the pipeline and a commit in a shell-heredoc body opened after the `&&` pass; pipefail set inside `eval '...'` is not seen, and pipefail set in a `( )` group is lost after a `case` arm's `)`, so both are refused; `bash -c 'a | tail && git commit' -o pipefail` is a false pass, because words after the `-c` code are read as options. Refused wrongly: an unquoted `|tail` or `|head` in a `[[ =~ ]]`, in a case pattern (`case $x in a|tail) y && git commit;; esac`) or in a glob (`ls *|head`), `a | tail && { x; } > log; git commit` and `a | tail && y |& { z; } > log; git commit` (a `}` with a redirection is not seen as a group end). Also passed: an `if`, `while` or `until` whose condition is the pipeline (no history count was run for it), `bash -c "a | tail" && git commit` (the commit is not in the quoted code), a tail, a commit or a `bash -c` text behind `systemd-run` (0 in 627,864 past commands), or behind `flock`, `xargs`, `parallel`, `watch`, `npx`, `mise exec`, `direnv exec`, `script -c` or `su -c` (no history count was run), pipefail set where the shell does not run it, behind a failed `&&`, after `true ||` or in a function that is not called (`false && set -o pipefail; a | tail && git commit`), and a `||` inside `[[ ]]` ends the chain (`a | tail && [[ p || q ]] && git commit` passes). A commit inside `$(...)`, backticks or `<(...)` after the pipeline also passes (substitution text is not read for commits); no history count was run for it.

`scripts/CLAUDE.md` names `shell_pipelines.py` and `masked_commit_pipelines.py` as owners.

## Evidence

Incident: three sightings of a commit that ran after a failed check piped into tail. A sweep of 631,221 distinct Bash commands from all transcripts read all of them without an exception and found 626 that the rule denies, about 50 of them informational pipelines.

## Result

Before the change the gate tests for the rule fail (5 errors in the deny test, 2 corpus rows allowed that must deny). With only the `check_masked_commit` call removed, the finished tests give 8 errors in 3 tests. After it the rule, reader, gate and replay tests pass.

## Watch

None.

## Back-out

Revert the commit.
