---
type: "Change"
change_type: "fixed"
title: "Review driver starts claude lean and shows the stdout error"
description: "review_driver starts every claude call with no MCP servers and no skills, and a failed call raises with the error text from its stdout."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T15:12:51-06:00"}
seq: 19
kind: "fix"
components: ["script/review-driver"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest.test_every_reviewer_call_starts_claude_with_no_mcp_servers_and_no_skills"
---

## Change

invoke_harness adds `--strict-mcp-config --mcp-config {"mcpServers":{}} --disable-slash-commands` to every claude call, and a non-zero exit raises with the errors and result from the stdout JSON, or the raw stdout tail.

## Evidence

tests: measured start-up context of a trivial reviewer call, a real driver run on a 355-line diff, a forced failure.

## Result

Start-up context on this machine: code-reviewer 20,002 to 19,809 tokens, test-reviewer 20,054 to 19,861; MCP servers 5 to 0, skills 54 to 0. A real run on a 355-line, 11-file diff ran all four reviewers and ended max_rounds_reached with 10 findings, no thrash. A forced bad-model call now raises with the model error text that stdout carried.

## Watch

-

## Back-out

Revert this commit.
