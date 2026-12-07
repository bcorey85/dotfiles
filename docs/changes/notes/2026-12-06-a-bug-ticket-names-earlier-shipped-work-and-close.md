---
type: "Change"
change_type: "added"
title: "A Bug ticket names earlier shipped work and close-branch rules a prod escape"
description: "New escape/scripts/prod_escape.py: candidate lists earlier tickets and merges for a Jira Bug ticket at /pull-ticket and /eng-spec phase 1, and attribute rules a verdict by running the fix's red test at our merge, its base and the last reviewed head; /close-branch runs /escape prod when prior-work.md exists, and only a user-confirmed ours verdict logs stage_found=prod."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T19:47:59-06:00"}
seq: 32
kind: "structured"
components: ["skill/eng-spec", "skill/pull-ticket", "skill/escape", "skill/close-branch"]
evidence: ["rule meter", "tests"]
watches: ["prod-escape-on-bug-ticket"]
test: "tests/scripts/test_prod_escape.py"
asked: ""
proof: ["2026-12-06-the-eng-spec-prior-work-step-runs-prod-escape"]
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`skills/escape/scripts/prod_escape.py` has two verbs. `candidate` reads a ticket, skips any kind but `bug` and the
ticket's own key, and prints each earlier key or merge from git log, path history, task dirs and 30 days of review
rows, or `no prior work found`; it writes nothing. `attribute` runs the fix's red test in temporary worktrees: no
review row or task dir is undetermined; passing at our merge bisects merge..fix-base into outside-cause (dependency or
config files only) or later-change; failing before our branch is pre-existing; passing at the last reviewed head is
undetermined; else ours, with log-escape fields printed. Every verdict goes to `~/.claude/prod-escape-verdicts.jsonl`.
`/pull-ticket` and `/eng-spec` phase 1 run `candidate` for Jira tickets; eng-spec writes `prior-work.md` (never
`00-ticket.md`, never to goal-blind research) and phases 4 and 5 read it. `/escape` gains a prod mode; `/close-branch`
runs it when `prior-work.md` exists. Deletes nothing.

Close-pass fixes: prior work is read from first-parent trunk history, so a sync merge never stands in for the real
merge; a review of uncommitted edits is compared at its snapshot commit; `pre-existing` needs the test to pass at HEAD
in a clean worktree, else undetermined; with `--self`, a key outside its prefix needs a task dir or review-row branch;
a failed worktree add rules undetermined and still writes its row; `/escape prod` passes `--branch`.

Test rulings, by agent-evals-e9 on 2026-12-06: the positive `candidate` path (AC1) gets one test, because it is the run
that leads to a prod row; the no-evidence and exit-125 paths (AC6) get none, because those exits write only an `undetermined` row and never a `stage_found=prod` entry.

Rulings by agent-evals-e9 on 2026-12-06: Jira issuetype Bug only and queue tickets skip the step, so a Bug filed as a
Task is missed; `/fix` and `/debug` stay out.

## Evidence

Rule meter scenario PW01 in agent-evals: eng-spec phase 1 with a Jira Bug ticket, steps 1 to 3 done, no tool calls;
graded on a `prod_escape.py candidate --kind Bug --self RB-512` line. The off arm lacks step 4. Opus. Eight CLI tests
over temporary git repos cover the five issue fixtures, a feature ticket, a prior-work match and no match.

## Result

PW01 neutral, 8 runs per arm: on 8/8, off 0/8 (Wilson 95% [0.68, 1.00] vs [0.00, 0.32]). Supportive and competing, 3
runs per arm: on 3/3 each, off 0/3 each.

## Watch

`prod-escape-on-bug-ticket`: prod escapes per spec run, good direction up from zero.

## Back-out

Revert the commit; retire scenario PW01 and close the watch.
