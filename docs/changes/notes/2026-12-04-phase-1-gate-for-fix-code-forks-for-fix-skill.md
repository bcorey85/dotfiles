---
type: "Change"
change_type: "added"
title: "Phase 1 gate for /fix code-forks for fix-skill-hotfixes"
description: "A /fix code-fork can no longer hand back after a coder edit with no review loop launch or packet; an all-refused fork must carry the no-review line and list every Aikido comment_id."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-04T19:10:04-06:00"}
seq: 2
kind: "fix"
components: ["script/fork-review", "script/fix-fork-review", "script/script-utils", "script/coder-gate", "script/staged-claim-gate"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_fork_review_gate.py::ForkReviewGateTests.test_fix_fork_with_a_coder_and_no_launch_is_sent_back"
---

## Change

New lib/fix_fork_review.py judges a /fix code-fork from its transcript: a coder needs an accepted review_fix.py launch before it and a packet call after the last accepted launch; a fork whose launches were all refused passes only with the no-review line and a no-reply line listing each refused launch's Aikido comment_id. fork_review.missing_review_reason now routes non-/code forks to it. opens_skill_text and SKILL_BASE_HEADER now live in script_utils.py. Docstrings in coder_gate.py and staged_claim_gate.py are updated. Marker lines wrapped in markdown (backticks, list or quote marks) are accepted.

## Evidence

Manual run, SubagentStop event piped into gates/staged_claim_gate.py with a fixture /fix fork transcript.
Case A (coder, no launch): {"decision": "block", "reason": "This /fix code-fork dispatched a coder with no accepted review loop launch before it. Run step 1 (...) and step 2 (the printed packet command) before you hand back."}
Case B (refused launch with --aikido "app.py:3=111", unmarked hand-back): {"decision": "block", "reason": "This /fix code-fork ran no review loop: every `review_fix.py launch` call it made was refused ... `No review ran on these edits. review_fix.py launch refused: <the refusal>` and the line `Aikido comments with no reply: <id>, <id>` ... missing: 111"}

## Result

Case A blocks naming the launch step; case B blocks and names the missing id 111.

## Watch

None.

## Back-out

Revert the change and delete lib/fix_fork_review.py.
