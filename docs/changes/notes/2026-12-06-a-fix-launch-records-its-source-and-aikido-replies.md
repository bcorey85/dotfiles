---
type: "Change"
change_type: "fixed"
title: "A /fix launch records its source and Aikido replies, and the printed packet command repeats them"
description: "A /fix launch takes the findings' source, each Aikido comment and the PR number, records them, and the packet command the wait prints posts the replies."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T15:25:43-06:00"}
seq: 1
kind: "fix"
components: ["script/review-fix", "script/review-launch"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_review_fix_script.py::ReviewFixScriptTest.test_a_fix_launch_with_aikido_and_pr_posts_the_reply_through_the_printed_packet_command"
---

## Change

review_fix.py launch takes `--source conversation|cc|handoff` (required with `--fix`; `handoff` needs `--handoff`), `--aikido <path>:<line>=<comment_id>` and `--pr <number>`, a fix run only. They are stored in the launch record's packet args and relaunch args, and the packet command the wait prints repeats them. The packet re-parses the recorded args with its own and collapses a repeated flag or comment_id, so one comment posts one reply. A reply is posted per comment id and outcome. A later packet posts a follow-up only when its packet has an entry for the comment whose outcome differs from the stored one (Not fixed, then Fixed); a packet with no entry for a comment that already has a reply posts nothing. A packet over a record with no source exits 2 until it gets `--source`. A relaunch of a run with no `--fix` drops the three flags; a fix relaunch carries the recorded `--source`, or `--source handoff` when the record holds none (a review launch's, or one written before this change).

## Evidence

Not run by hand. The gate runs tests/scripts/test_review_fix_script.py (a fix launch with --aikido and --pr posts one reply through the printed packet command; the same comment at launch and packet posts one reply; decide adopt prints a review launch line with no fix-only flag that runs; a fix launch with no source exits 2) and tests/scripts/test_review_launch.py.

## Result

A /fix launch that carries Aikido comments posts exactly one reply per comment through the printed packet command, and a launch with no source is refused.

## Watch

None.

## Back-out

Revert the change.
