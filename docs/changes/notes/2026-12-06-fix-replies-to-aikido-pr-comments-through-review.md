---
type: "Change"
change_type: "changed"
title: "/fix replies to Aikido PR comments through review_core.py reply"
description: "/fix replies to each Aikido PR comment on the loop's outcome, once, through review_core.py reply."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T18:53:08-06:00"}
seq: 28
kind: "user-rule"
components: ["skill/fix", "script/review-core"]
evidence: ["user ruling"]
watches: []
test: "tests/scripts/test_review_core.py::FixFollowUpTest.test_reply_posts_each_aikido_comment_once_across_reruns"
asked: "2026-12-06: the user ruled that /fix --aikido / --pr replies come back on review_core."
---

## Change

New `review_core.py reply --state F --aikido "<path>:<line>=<comment id>" [--pr N]` posts one reply per comment after the loop ends: `Fixed — <title>`, `@AikidoSec ignore: <reason>` for a rejected or skipped finding, else `Not fixed in this pass: <end reason>`. A posted comment id is kept in the state and never posted to again. With no `--pr`, gh asks the branch's PR. Issue #107.

## Evidence

user ruling

## Result

The test posts one reply across two runs.

## Watch

-

## Back-out

-
