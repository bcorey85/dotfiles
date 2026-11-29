---
type: "Change"
change_type: "fixed"
title: "moment_price reads a comma list of block ranges"
description: "price reads 5-6,14-15 as 5-6 14-15, so a comma list no longer stops with a range error."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T03:27:29-06:00"}
seq: 2
kind: "fix"
components: ["script/moment-price"]
evidence: ["failing run"]
watches: []
test: "tests/scripts/test_moment_price.py::MomentPriceTest::test_a_comma_list_prints_the_line_of_the_space_list"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

Each block range argument of an export is split on `,`, and each part is read as a range given alone. `1-2,16-17`, `1-2 16-17` and a mix of the two give the same line and the same JSON. A bad part (empty, reversed, text, a missing block) stops the call with that part's own message.

## Evidence

Before the change `test_a_comma_list_prints_the_line_of_the_space_list` and `test_a_bad_part_of_a_comma_list_stops_the_call` failed: the comma list hit the range error. After the change `test_moment_price.py` passes (59 tests).

## Result

`price <export> 1-2,16-17` prints the line of `price <export> 1-2 16-17`, with and without `--json`.

## Watch

None.

## Back-out

Revert the split on `,` in `export_selection` of `moment_price.py` and the two tests.
