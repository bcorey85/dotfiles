---
type: "Change"
change_type: "changed"
title: "Every push runs push_branch.py"
description: "The global CLAUDE.md push line names push_branch.py in place of the pull --autostash && push pair."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T00:13:22-06:00"}
seq: 1
kind: "user-rule"
components: ["rule/global-claude-md"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-06: the user approved replacing the push line with the push_branch.py line (push-gate lane, agent-evals #146)"
proof: []
unmeasured: "The line names the one command that git-discipline-gate now allows for a push (collapse/push-gate, 12ba771); the gate enforces it, so a meter run grades nothing the gate does not."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

The global CLAUDE.md push line now reads: every push runs `python3 ~/.claude/scripts/tools/push_branch.py <repo>`, which pulls first, checks review credit, then pushes. The old line chained `git pull --rebase=merges --autostash` with `git push`.

## Evidence

The gate refused the old chained line, because it read HEAD before the pull ran. On 2026-12-06 an autostash pull in agent-evals put back a stale stash that undid merge 791e9df6 (agent-evals #146).

## Result

Sessions hand one push command, and it is the one the gate allows. No session runs an autostash pull.

## Watch

None.

## Back-out

Restore the old line in claude/.claude/CLAUDE.md.
