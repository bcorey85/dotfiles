---
type: "Change"
change_type: "fixed"
title: "Pass domain language and word rulings to phase and fix coders"
description: "Phase and fix coders receive the plan's agreed terms and later word rulings, including when the phase never names the section."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T20:20:51-06:00"}
seq: 52
kind: "procedure-rule"
components: ["skill/code", "skill/close-branch", "shared/review-loop", "script/coder-packet", "script/plan-check"]
evidence: ["reproduction", "procedure run"]
watches: []
test: "tests/scripts/test_coder_packet.py::CoderPacketTest.test_uncited_phase_gets_the_agreed_terms_without_the_rest_of_the_decision_log"
asked: "2026-12-12: pass planned terminology into implementation instead of relying on review to restore it"
proof: ["2026-12-12: The packet test failed against fb4845edb, then passed with the patch. Ran domain_language.py, coder_packet.py and the fix prompt builder on a two-phase plan before and after plan_edit.py deviation. Both the uncited and cited phases and the branch fix contained draftId and Publish in output, then the next handoff included Confirm draft in output. No fenced examples or unrelated decisions. Parsed 17 of 17 existing local plans without terms, all silent."]
---

## Change

`/code` reads the plan's Domain Language section and word rulings before each coder dispatch, including resume. The review loop and the blocking fix at branch close use the same reader. Phase-only plan limits apply only in phase scope. The scripted packet and fix prompt use the reader directly.

The coder follows a supplied packet first. The fallback reading list and plan-impact conditions are unchanged.

## Evidence

The live packet template selected shared sections only by citation. The earlier scripted packet reproduced that omission and neither path required the word rulings in the decision log. A later ruling can also live in Plan Deviations.

## Result

The plan check and the handoff share the format reader. The command emits the section and ruling sources with their output scope intact, not the decision log. Malformed rulings stop dispatch; fenced examples do not count. The release for a gated phase still comes first. The script never reads a glossary. The replay checks the data passed, not whether a model follows it.

## Watch

On a planned resume check whether a newly recorded term reaches the next implementation and fix. Separate missing input from an ignored ruling.

## Back-out

Revert the reader, callers, packet test and corresponding anchor updates. No stored format changed.
