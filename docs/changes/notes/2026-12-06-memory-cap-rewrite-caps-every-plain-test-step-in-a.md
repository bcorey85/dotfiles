---
type: "Change"
change_type: "fixed"
title: "Memory-cap rewrite caps every plain test step in a chained command"
description: "The memory-cap hook now adds the cap in front of each plain test step of a chained, looped, piped or multi-line command, in place of denying the whole call."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T20:08:33-06:00"}
seq: 35
kind: "fix"
components: ["script/memory-cap-scope", "script/inline-interpreter-hint"]
evidence: ["transcript-replay"]
watches: []
test: "tests/scripts/test_memory_cap_scope.py::RewritableTest::test_rewritable"
---

## Change

`lib/memory_cap_scope.py` `capped_command` now walks every step of the command (outside heredoc bodies) and puts `CAPPED_PREFIX` in front of each uncapped test step that is a plain step, after any leading `do`/`then`/`else`/`if`/`elif`/`while`/`until` and literal `NAME=value` words. Steps that run no test stay as written. `is_rewritable_test_run` is now `capped_command(command) is not None`. The one-step and `cd`-then-test special cases are gone: one rule covers them. A command is still not rewritten, and gets the deny, when a test step is wrapped (`time`, `env`, a root wrapper), in a subshell or brace group, or reads input, or when the command holds a substitution or a comment, or its capped form still holds an uncapped test run (a test inside a heredoc fed to a shell).

## Evidence

transcript-replay: agent-evals #125 named five denials on 2026-12-07 (four distinct calls; one row was the orchestrator receiving a coder's report of the same deny). Each was a multi-step call: a `for ... do <runner>; done` loop, a heredoc then newline-separated steps, `cd x; <runner>; echo $?; lint; git status`, and `rm ... && <runner>; echo; tail; sed | rg`. The rewrite modelled only one step or `cd` plus one step, so the hook fell through to the deny. No second gate and no hook order was involved.

## Result

Replaying the four commands through inline_interpreter_hint, quality_check_cap and coder_gate: all four come back as an updatedInput rewrite with the prefix in front of the test step only, and the other two hooks pass. Hook order unchanged. Eight existing not-rewritable cases (piped, two lines, semicolon, runner then `&&`, runner then `;`, bare `&`, `cd $DIR`, assignment then `;`) moved to the rewritable table.

## Watch

The next hillclimb run shows no "outside a memory cap" deny on a chained plain test step.

## Back-out

Revert the commit: chained test runs are denied again.
