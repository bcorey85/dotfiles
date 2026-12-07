---
type: "Change"
change_type: "fixed"
title: "review_driver stops when another live session holds the checkout"
description: "review_driver refuses to start, fix or put back in a checkout another live session holds."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T21:32:38-06:00"}
seq: 37
kind: "fix"
components: ["script/review-driver"]
evidence: ["sightings"]
watches: []
test: ""
---

## Change

`review_driver.py` runs `session_registry.checkout_holder_refusal` at start, before each fix round, and after each
fix round before the formatter and `review_core.py verify` (where a put-back happens). On a hit it exits with the
holder named and touches nothing; the state stays for a `--resume`.

## Evidence

One sighting: in a checkout shared with another live session, the fix pass reverted that session's staged edits in
four files and reported the finding fixed.

## Result

Not measured; `test_review_driver.py` 16/16 and `test_review_core.py` 35/35 pass.

## Watch

None.

## Back-out

Revert the commit.
