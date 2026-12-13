---
type: "Change"
change_type: "fixed"
title: "Gate and push messages name the step that recovers"
description: "Block and reminder texts of six toolkit scripts name a recovery the caller can take."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-12T21:26:57-06:00"}
seq: 59
kind: "fix"
components: ["script/agent-model-guard", "script/quality-check-cap", "script/coder-gate", "script/round-cap-coverage", "script/push-branch", "script/git-discipline-gate", "script/review-credit", "script/deferred-push-check"]
asked: "2026-12-12: the user approved this lane's bug and stale-text fixes in its held components"
evidence: ["census"]
watches: []
test: ""
---

## Change

- `agent-model-guard.sh`: the opus, inherit and no-pin block reasons say to dispatch again with no model or with `sonnet`/`haiku`; none says to edit the agent file.
- `gates/quality_check_cap.py`: the block tail and the internal-error block say a subagent hands the failure to its caller and the main session tells the user.
- `code/coder_gate.py finish` at the cap says the failure is no pass and is carried as a failing check until a later check covers it.
- `review/round_cap_coverage.py` names the call that refused, with `--resume` only for a `review_driver.py` call.
- `tools/push_branch.py`, `gates/git_discipline_gate.py` and `lib/review_credit.py` name `/close-branch` (`review_credit.BRANCH_CREDIT_STEP`) for branch credit; the push stays a reminder.
- `review/deferred_push_check.py` says its count is the unchanged share of the newest up to 20 findings.

## Evidence

The harness and second-opinion audits found each text naming a step that is gone (`flagged`, `review_driver.py --resume` from loop_credit, `/review` for branch credit) or that a subagent cannot take.

## Result

Text only; the scripts' tests pass with their pinned phrases updated.

## Watch

-

## Back-out

Revert the change.
