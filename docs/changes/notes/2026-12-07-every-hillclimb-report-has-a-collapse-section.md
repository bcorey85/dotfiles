---
type: "Change"
change_type: "added"
title: "Every hillclimb report has a Collapse section"
description: "hillclimb hands the tao_scoreboard collapse candidates to its readers, which save a collapse moment for each one the session ran, was blocked by or edited; the report names the open collapse item or queues one, or writes Collapse: none touched."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T07:12:59-06:00"}
seq: 4
kind: "user-rule"
components: ["skill/hillclimb"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-06: the user asked that every hillclimb run answer whether the session touched any collapse candidate"
proof: ["hillclimb run d624bb0a7e29 (2026-12-07): report has the Collapse section, 3 touched files, queued #197"]
---

## Change

- `skills/hillclimb/SKILL.md` step 3 runs `~/agent-evals/bin/tao_scoreboard.py --json` and puts every `collapse_candidates` path, in its live `~/.claude/` or `~/agent-evals/` form, in each reader's one-line prompt. A repo the scoreboard cannot read gives `Collapse: unknown, scoreboard could not read <repo>`.
- `skills/hillclimb/reader-brief.md`: a reader saves a `collapse` moment the first time a page runs, is blocked by or edits one of those files, under any home, repo or worktree copy.
- The report gets a `Collapse` section before the log. Each touched file shows its fix count and the open collapse item that `gh_queue.py prior` finds. When there is none, the item `gh_queue.py new --kind method --direction convergent` queues is named. With no touched file the section reads `Collapse: none touched`. `collapse` moments stay out of the waste check and the log.

## Evidence

User rule.

## Result

Procedure rule (a report section and a command), so no meter run. Proof is one real hillclimb report that shows the section.

## Watch

-

## Back-out

Revert the commit.
