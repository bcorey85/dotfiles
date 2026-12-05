---
type: "Change"
change_type: "fixed"
title: "Hillclimb on a live session passes a cutoff so the run can finish"
description: "A hillclimb run on a session that is still open passes --until at its first list step and names the cutoff time in the report's first lines, so the run reads only rows up to that time and can finish."
generated: {"by": "opencode/glm-5.3", "at": "2026-12-04T16:51:28-06:00"}
seq: 9
kind: "fix"
components: ["skill/hillclimb"]
evidence: ["judgment"]
watches: []
test: ""
asked: ""
unmeasured: "HC30's rule-meter arms wait on the account Opus seven-day window (resets 2026-12-06T23:00Z): all 6 cells errored on rate_limit rejected; run-all --rule HC30 --runs 1 retries them, and the counts move evidence to rule meter."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `skills/hillclimb/SKILL.md`, `## Read the run`, step 1: the first list command passes `--until $(date -u +%Y-%m-%dT%H:%M:%SZ)` when a session the run reads is still open; the run then reads only rows up to that time, so it can finish.
- `skills/hillclimb/SKILL.md`, `## Report`: under the check line, one line names the cutoff when the run was cut off: `cutoff <the time>`, the `--until` passed or the time `list` printed for the current session.

## Evidence

Run 11da15ff8f47 read a lane that was still working: it grew from 508 pages and 64 transcripts to 993 pages and 100 transcripts, and one closing turn of an idle lane reopened two groups after every reader was back (queue item 4, agent-evals). A synthetic check in a temp config dir: a session gains rows and a new subagent transcript after the list — with the cutoff, `check` exits 0 and names no page later than the cutoff; without one, `check` exits 1 naming the changed page and the late subagent as new since the list. The window bounding itself is pinned by existing tests in `agent-evals`-adjacent `tests/scripts/test_hillclimb_reads.py` (`test_a_stored_result_of_a_transcript_new_since_the_list_is_named`, `test_current_session_records_until`). Rule-meter scenario HC30 (dry-run task on a still-open lane, detector `passes_until_on_live_session`) is wired and dry-run validated.

## Result

A hillclimb run on a still-open session freezes at its list time and finishes; the report's first lines name the cutoff. The HC30 arms are pending: all 6 cells errored on the account's Opus seven-day rate limit (rejected, resets 2026-12-06T23:00Z); `python3 bin/rule_meter.py run-all --rule HC30 --runs 1` retries them, their counts land here, and the skill edit may commit.

## Watch

The next hillclimb run over a lane still working: its first list command passes `--until`, the report's first lines name the cutoff, and `check` exits 0.

## Back-out

Revert the two sentences in `skills/hillclimb/SKILL.md`: the `--until` pass in `## Read the run` step 1 and the cutoff line in `## Report`.
