---
type: "Change"
change_type: "changed"
title: "review takes findings and fix is folded into it"
description: "/review takes findings= (a findings file, a /cc hand-off, Aikido or human PR comments, or pasted findings), seeds the review loop with them as /fix did, logs escape and Aikido reply rows through fix_loop_end.py after the loop, and skills/fix/ is deleted; every caller now names /review findings=."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-11T15:50:31-06:00"}
seq: 10
kind: "user-rule"
components: ["skill/review", "skill/fix", "skill/cc"]
evidence: ["user rule", "agent-evals#443"]
watches: []
test: ""
asked: "2026-12-11: fold the fix skill into the review skill as a findings input that seeds the loop, keep the pathless-file resolve step and the escape and Aikido reply logging, route the comment skill to review, and delete the fix skill"
proof: ["user ruling 2026-12-11: fold /fix into /review findings= and delete /fix", "orchestrating session ruling 2026-12-11: each seeded run gets its own findings file", "change note 2026-12-11-fix-runs-the-review-loop-from-skill-prose"]
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
queue: "443"
---

## Change

- `claude/.claude/skills/review/SKILL.md`: new `findings=` input (step 1a) writes `<run folder>/seeded-findings-<stamp>.json`, one file per run so a second seeded run in the same worktree never overwrites the first, grades by severity-core, resolves a pathless finding's file first, and seeds round 1 with no reviewer; `lane:`, `no-review` (round budget 1) and `+fast` map as /fix mapped them. New step 2a writes `<run folder>/loop-end-<stamp>.json` and runs `fix_loop_end.py escape` and `reply` with /fix's escape, Aikido and escape-ratchet rules. The seeded mode runs inline in the main session, as plain /review does.
- `claude/.claude/skills/fix/` deleted.
- Close pass: `claude/.claude/skills/review/SKILL.md` states the default-branch merge base once, in step 1, with the fallback list `review_credit.py` uses; step 1a points at it. `scripts/review/open_child_gate.py` no longer says a /review run writes a stop file.
- Rule files edited: `claude/.claude/skills/review/SKILL.md`, `claude/.claude/skills/fix/SKILL.md` (deleted), `claude/.claude/skills/cc/SKILL.md`, `claude/.claude/skills/test-audit/SKILL.md`, `claude/.claude/skills/pr-comments/SKILL.md`, `claude/.claude/skills/peer-review/SKILL.md`, `claude/.claude/skills/escape/SKILL.md`, `claude/.claude/skills/debug/SKILL.md`, `claude/.claude/skills/close-branch/SKILL.md`, `claude/.claude/skills/_shared/escape-ratchet.md`, `claude/.claude/skills/_shared/fork-runner.md`, `claude/.claude/agents/code-fork.md`, `claude/.claude/agents/test-intent-reviewer.md`.
- `claude/.claude/skills/cc/SKILL.md` hands change entries to `/review findings=`.
- `/fix` references now name `/review findings=` in `skills/test-audit`, `skills/pr-comments`, `skills/peer-review`, `skills/escape`, `skills/debug`, `skills/close-branch`, `skills/_shared/escape-ratchet.md`, `skills/_shared/fork-runner.md`, `agents/code-fork.md`, `agents/test-intent-reviewer.md` and their opencode ports.
- Script text only: `scripts/agent-model-guard.sh` deny reason names skill `code` alone; `scripts/review/deferred_push_check.py` closing line, `scripts/review/fix_loop_end.py` docstring and help, and docstrings or comments in `scripts/gates/wait_loop_gate.py`, `scripts/gates/fork_write_scope.py`, `scripts/lib/agent_names.py`, `scripts/code/code_relay.py`, `scripts/review/open_child_gate.py` and `scripts/review/review_driver.py`. `fix_loop_end.py`'s file contract is unchanged.

## Evidence

agent-evals#443, user ruling 2026-12-11. Work skill-usage since 2026-11-11: /fix 81 calls, /review 127, /cc 68. /fix's only parts /review lacked were the seeding of outside findings and the fix_loop_end.py rows.

## Result

One review entry point. /fix's fork ran the loop on Sonnet; the seeded mode now runs inline like plain /review, because a skill's fork is set per skill, the agent-model guard refuses a code-fork Agent dispatch, and forking all of /review would undo #395's inline /review for its 127 calls a month.

## Watch

/review calls with findings= and escape rows per week at work, against /fix's 81 calls per month.

## Back-out

Restore `claude/.claude/skills/fix/SKILL.md` from git, revert the `/review` steps 1a and 2a, and point /cc, /pr-comments and /test-audit back at /fix.
