---
type: "Change"
change_type: "fixed"
title: "rg path gate rewrites a chain whose last rg step has no path"
description: "A chain of plain read-only steps whose last step is a no-path rg now runs with the dot path on that step alone, instead of costing the agent a denied call and a re-send."
generated: {"by": "opencode/glm-5.3", "at": "2026-12-04T18:21:50-06:00"}
seq: 11
kind: "fix"
components: ["script/rg-path-gate"]
evidence: ["queue: rg-path-gate-rewrites-a-chained-rg-call-that-has"]
watches: []
test: "tests/scripts/test_rg_path_gate.py::RgPathGateTest::test_a_chain_whose_last_rg_step_has_no_path_is_allowed_with_the_dot_on_that_step_alone"
asked: ""
unmeasured: "Each hit cost one denied call and one re-sent call; 55 denials over 13 lane transcripts of 2026-11-29, no logged rate."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `gates/rg_path_gate.py`: a command whose steps are all one plain, redirect-free call, joined only by `;` or `&&`, whose last step is a plain `rg` with no path and whose other steps are read-only calls, is allowed with `updatedInput.command` set to the raw command plus ` .`, so the dot lands on the rg step alone.
- The read-only sibling words are `cat`, `grep`, `head`, `ls`, `rg`, `sed`, `tail` and `wc`, each as the step's exact first word with no expansion or substitution anywhere in the chain; a `sed` sibling may carry reading flags only (`-n`, `-e`, `-E`, `-z`, `-s` and their long forms), so an in-place edit is never covered by the allow.
- Everything else keeps the shipped deny: any pipe, any redirection, any assignment or expanding word, any comment or heredoc (the raw text no longer matches the parsed steps), a background or trailing operator, a subshell step, a non-rg last step, and a dangling option the appended dot would not fix.
- `is_plain_rg_call` keeps its behavior through the new shared `plain_step_words`, which every step of a chain must pass.

## Evidence

queue: rg-path-gate-rewrites-a-chained-rg-call-that-has — 55 rg-path-gate denials in 54 agents over 13 lane transcripts of 2026-11-29, after the one-step rewrite shipped; the samples read are chains (`sed -n ... file; rg -n "<words>" -g '!docs/plans'`) and piped calls, which stay denied.

## Result

A chained search such as `sed -n '5p' file; rg -n "words" -g '!docs/plans'` now runs with the dot appended instead of costing one denied call and one re-send. Hook wall time, median of 30 runs: chain allow 25.2 ms, one-step allow 24.2 ms, pass-through 23.9 ms, bare python start 7.8 ms — about 16 ms over a bare start, the chain parse adding about 1 ms over the one-step path. The new tests fail before the change and pass after; every deny the shipped tests pinned still denies.

## Watch

None.

## Back-out

Revert the commit.
