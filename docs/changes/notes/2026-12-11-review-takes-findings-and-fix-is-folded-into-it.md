---
type: "Change"
change_type: "changed"
title: "review takes findings and fix is folded into it"
description: "/review takes findings= (a findings file, a /cc hand-off, Aikido or human PR comments, or pasted findings), hands them to a Sonnet code-fork that seeds the review loop as /fix did, logs escape and Aikido reply rows through fix_loop_end.py after the loop, and skills/fix/ is deleted; every caller now names /review findings=."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-11T15:50:31-06:00"}
seq: 10
kind: "user-rule"
components: ["skill/review", "skill/review-findings", "skill/fix", "skill/cc"]
evidence: ["user rule", "agent-evals#443"]
watches: []
test: ""
asked: "2026-12-11: fold the fix skill into the review skill as a findings input that seeds the loop, keep the pathless-file resolve step and the escape and Aikido reply logging, route the comment skill to review, and delete the fix skill"
proof: ["user ruling 2026-12-11: fold /fix into /review findings= and delete /fix", "orchestrating session rulings 2026-12-11: each findings= run gets its own findings file; the Opus main session stays out of the fix passes of a findings= run; escape and Aikido rows only for seeded findings; every caller puts findings= first", "change note 2026-12-11-fix-runs-the-review-loop-from-skill-prose"]
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
queue: "443"
---

## Change

- `claude/.claude/skills/review/SKILL.md` step 0: args that start with `findings=` go to the `review-findings` skill, with `findings=` moved to the front when modifiers came first, through the Skill tool, and main relays its stop with `code_relay.py`. Plain /review is unchanged and still runs inline.
- `claude/.claude/skills/review-findings/SKILL.md` (new, `user-invocable: false`, `context: fork`, `agent: code-fork`, `model: sonnet`): /fix's steps under a new name. It writes `<run folder>/seeded-findings-<stamp>.json` and `<run folder>/loop-end-<stamp>.json`, one pair per run, so a second findings= run in the same worktree never overwrites the first; grades by severity-core; resolves a pathless finding's file first; seeds round 1 with no reviewer; maps `lane:`, `no-review` and `+fast` as /fix did; then runs `fix_loop_end.py escape` and `reply`. Escape and Aikido rows fire only for seeded findings, never for a finding the loop's own reviewers raised. Its stop file is `review-stop.md`, and its `To go on:` line is `/review findings= resume <feedback>`.
- After the merge with #432 (review loop reports strays): `claude/.claude/skills/review-findings/SKILL.md` writes each non-`none` `strays` line to its stop file, as /fix did, and `claude/.claude/skills/_shared/review-loop.md` names `/review findings=` in place of /fix in its scope, seeded-findings and rows lines.
- `claude/.claude/skills/fix/` and its opencode command `opencode/.config/opencode/commands/fix.md` deleted.
- Every caller passes args that start with `findings=`: `claude/.claude/skills/cc/SKILL.md`, `claude/.claude/skills/pr-comments/SKILL.md`, `claude/.claude/skills/test-audit/SKILL.md` (`lane: test-audit` after the findings). A work reader counts a findings= run as skill `fix`, or skill `review` with args that start with `findings=`.
- Rule files edited: `claude/.claude/skills/review/SKILL.md`, `claude/.claude/skills/review-findings/SKILL.md` (new), `claude/.claude/skills/fix/SKILL.md` (deleted), `claude/.claude/skills/cc/SKILL.md`, `claude/.claude/skills/test-audit/SKILL.md`, `claude/.claude/skills/pr-comments/SKILL.md`, `claude/.claude/skills/peer-review/SKILL.md`, `claude/.claude/skills/escape/SKILL.md`, `claude/.claude/skills/debug/SKILL.md`, `claude/.claude/skills/close-branch/SKILL.md`, `claude/.claude/skills/_shared/escape-ratchet.md`, `claude/.claude/skills/_shared/fork-runner.md`, `claude/.claude/agents/code-fork.md`, `claude/.claude/agents/test-intent-reviewer.md`, `claude/.claude/skills/_shared/review-loop.md`.
- `/fix` references now name `/review findings=` in those files and their opencode ports; the consumer list in `claude/.claude/skills/_shared/escape-ratchet.md` names `/review-findings`, the skill that cites it.
- Script text only: the deny reason in `scripts/agent-model-guard.sh`, `scripts/review/deferred_push_check.py`'s closing line, `scripts/review/fix_loop_end.py`'s docstrings and help, and docstrings or comments in `scripts/gates/wait_loop_gate.py` (its unused scripted-/fix wait text and constants are gone), `scripts/gates/fork_write_scope.py`, `scripts/lib/agent_names.py`, `scripts/code/code_relay.py`, `scripts/review/open_child_gate.py` and `scripts/review/review_driver.py`. `fix_loop_end.py`'s file contract is unchanged.
- `claude/.claude/skills/review/SKILL.md` step 1's default-branch fallback now matches `review_credit.py`'s list.

## Evidence

agent-evals#443, user ruling 2026-12-11. Work skill-usage since 2026-11-11: /fix 81 calls, /review 127, /cc 68. /fix's only parts /review lacked were the seeding of outside findings and the fix_loop_end.py rows.

## Result

One review entry point for people and callers. The fix passes of a findings= run stay on a Sonnet code-fork, as under /fix: `context: fork` is set per skill and the agent-model guard refuses a code-fork Agent dispatch, so the code-fork lives in a hidden `review-findings` skill that only /review calls.

## Watch

/review calls whose args start with findings= and escape rows per week at work, against /fix's 81 calls per month.

## Back-out

Restore `claude/.claude/skills/fix/SKILL.md` from git, delete `claude/.claude/skills/review-findings/`, drop /review's step 0, and point /cc, /pr-comments and /test-audit back at /fix.
