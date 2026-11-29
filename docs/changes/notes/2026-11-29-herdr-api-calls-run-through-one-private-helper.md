---
type: "Change"
change_type: "changed"
title: "herdr-api calls run through one private helper"
description: "herdr_reply and herdr_api share one call that runs herdr-api and decides when it failed, and the last-turn classifier drops a condition that decided nothing."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T10:12:37-06:00"}
seq: 9
kind: "fix"
components: ["shared/herdr-agents", "shared/cut-off-turn"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_herdr_agents.py::HerdrAgentsTest::test_herdr_api_gives_stdout_on_success_and_none_on_each_failure"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

herdr_reply and herdr_api each ran herdr-api and decided its failure. Both now use one private call. The classifier drops a dead condition operand.

## Evidence

Behavior is unchanged; the existing tests of both functions pass.

## Result

A change to the herdr-api call has one place.

## Watch

None.

## Back-out

Revert the commit.

