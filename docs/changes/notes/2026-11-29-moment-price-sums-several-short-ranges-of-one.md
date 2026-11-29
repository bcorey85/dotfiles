---
type: "Change"
change_type: "fixed"
title: "moment_price sums several short ranges of one repeated moment"
description: "price takes several block ranges or several --since/--until pairs and prints one line that counts each block, request and minute once."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T02:19:59-06:00"}
seq: 1
kind: "fix"
components: ["script/moment-price", "script/merged-ranges"]
evidence: ["failing run"]
watches: []
test: "tests/scripts/test_moment_price.py::MomentPriceTest::test_two_short_windows_far_apart_sum_only_those_two"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`price` accepts several block ranges for an export, or repeated `--since`/`--until` pairs for a session, merges the ranges that share a point, and prints one summed line. A moment that repeats no longer needs one range that also sweeps the work between its turns.

## Evidence

Before the change `test_two_short_windows_far_apart_sum_only_those_two` and 14 other new tests of this change in `test_moment_price.py` failed: several block ranges exited 2, repeated `--since`/`--until` pairs priced only the last pair, and unequal counts of the two flags got no usage message that states both counts. The 3 tests of `test_merged_ranges.py` could not import `merged_ranges`. After the change `test_merged_ranges.py` and `test_moment_price.py` pass.

## Result

Two short ranges far apart print one line that sums only those two. A block or request in several ranges counts once; minutes are added from the merged ranges and rounded once.

## Watch

None.

## Back-out

Revert the change to `moment_price.py` and delete `lib/merged_ranges.py` and its test.
