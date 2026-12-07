---
type: "Change"
change_type: "fixed"
title: "Coder gate refuses a coder's sed -i, cp and inline Python write into the repo"
description: "coder_gate.py bash-hook also refuses a coder's sed -i, perl -i, cp, mv or install into the work tree, and an inline Python program that opens a work-tree path for writing."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T12:49:54-06:00"}
seq: 16
kind: "fix"
components: ["script/coder-gate"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_coder_gate.py::CommandCheckScopeTests.test_the_bash_hook_refuses_a_coders_shell_write_into_a_repo_file_and_not_the_main_sessions"
queue: "coder-writes-repo-files-with-sed-i-cp-and-inline"
---

## Change

The shell-write check of `coder_gate.py bash-hook` now also reads three more kinds of write, through the same `bash_ast.ast_file_writes` walk and the same `repo_file_writes` judgment (no new hook): the files `sed -i`/`gsed -i` and `perl -i` edit; the destination of `cp`, `mv` and `install` (`-t`, `--target-directory=`, a folder destination taking the source's name; `install -d` and `git mv` pass); and the literal paths an inline Python program (`python -c CODE`, or a heredoc into `python`/`python -`) opens for writing, read from its Python syntax tree (`open(p, 'w')` with `p` a literal or a name only ever bound to one, `Path(p).write_text`/`.write_bytes`/`.open('w')`). The reason now also names git mv. Only agent type `coder` is judged.

New owners: `lib/command_file_writes.py` (the word grammar of tee, sed, perl, cp, mv and install; `bash_opened_paths` now reads sed's in-place and script options from it) and `lib/inline_python_writes.py`. `shell_command.launched_command` finds the program behind a launcher for both `launched_arguments` and the new grammar. `lib/python_calls.py` holds the called-name helper that `single_caller_census` also uses. `bash_ast._command_words` joins two argument nodes that touch: tree-sitter-bash splits `$S/run$n.db` after its second `$`, which made `n.db` a repo path.

## Evidence

Census of agent-ledger coder transcripts since 2026-11-01 (dotfiles, agent-evals and bench sessions left out): 12222 Bash calls. Precise recount of inline interpreter writes: 46 calls run inline Python that opens a work-tree path for writing (the rough text match said 78; the rest write scratch paths, run a script file, or open for reading). No node, ruby or php inline writes.

## Result

Replay of all 12222 calls through `repo_file_writes` in fresh stand-in repos: 72 denied before, 262 after (190 added, 0 lost). Added by mechanism: sed/perl -i 135 calls, cp/mv/install 12, inline Python 46 (some calls hold several). False denies: 0 after the word-join fix (one, `cp $S/capture.db $S/run$n.db`, was found and fixed). Not denied, by design: 8 writes whose target sits behind a variable set earlier in the command (`f=src/x.rs && sed -i ... $f`), about 24 runs of an edit script written to the scratchpad, 1 inline write through a function parameter; queued as a follow-up. The main session passes every call. Hook median over 60 sampled calls: 60 ms for a coder, 55 ms for the main session (no parse).

## Watch

`shell-write-deny` rows per week in `coder-gate.jsonl`.

## Back-out

Revert the commit; the hook entry in settings.json is unchanged.
