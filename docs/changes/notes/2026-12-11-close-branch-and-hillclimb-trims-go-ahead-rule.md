---
type: "Change"
change_type: "changed"
title: "Close-branch and hillclimb trims, go-ahead rule, skill-usage hook, escape retract"
description: "Batch from the 2026-12-11 queue triage: close-branch and hillclimb SKILL.md trimmed under the 150-line cap with duplicate prose removed; the lane go-ahead rule accepts the lane brief/lane file as naming the orchestrator; a Claude Code skill-usage hook restores user/model telemetry rows; log-escape gains a --retract form and pr-comments step 4 names it."
generated: {"by": "claude-code/pi", "at": "2026-12-11T10:42:59-06:00"}
seq: 4
kind: "fix"
components: ["skill/close-branch", "skill/hillclimb", "skill/pr-comments", "script/log-escape", "script/log-skill-usage"]
evidence: ["agent-evals#201/#202 steering-cap trims", "agent-evals#356 lane go-ahead sightings 2026-12-08", "agent-evals#328 skill-usage telemetry writers gone", "agent-evals#24 false escape row could not be withdrawn"]
watches: []
test: "tests/scripts/test_log_escape.py::LogEscapeTest"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- close-branch SKILL.md (134 lines): dropped the duplicated never-edit sentence (What NOT to do owns it) and replaced the inline test-bar restatement with a pointer to the impact bar in severity-core.md.
- hillclimb SKILL.md (159 -> 145 lines): intro deduped against the frontmatter description, price commands merged into one paragraph, heredoc template blank lines removed, collapse queue command inlined.
- Global CLAUDE.md go-ahead rule: a herdr-worktree lane's brief or lane file naming the orchestrator now qualifies, not only repo CLAUDE.md.
- New telemetry hook log_skill_usage.py registered on PostToolUse/Skill and UserPromptSubmit in settings.json: writes via=model / via=user review_scope rows through append-jsonl-row, gated on the telemetry switch.
- log-escape --retract desc= [file=] reason=: marks the most recent matching row from this session withdrawn (withdrawn=1, retract_of=<target date>) in both escape files; pr-comments step 4 names the form for a reversed Valid rating.

## Evidence

agent-evals#201, #202 (steering audit over-cap flags), #356 (two sightings 2026-12-08: lane fork and lane session both waited 4h for a user go-ahead the lane rule forbade asking for), #328 (skill-usage.jsonl down to 13 rows; user/model writers gone), #24 (user-challenged Valid rating left a false escape row).

## Result

Targeted tests green: test_log_escape.py (47, incl. retract marks both files, unmatched/double retract refused), test_log_skill_usage.py (5), test_close_pass_boxes.py (11), test_fork_close_pass.py (20), test_hillclimb_reads.py (91), test_run_rendering.py (8). Escape counts skip withdrawn rows and their targets (verified end-to-end through escape_classes: serious bucket 1 -> 0 with a marker present).

## Watch

None.

## Back-out

Revert the commit.
