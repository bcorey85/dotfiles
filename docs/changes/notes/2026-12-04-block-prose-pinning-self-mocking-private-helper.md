---
type: "Change"
change_type: "changed"
title: "Block prose-pinning, self-mocking, private-helper and wording-pinned tests"
description: "Align coder-core and test-intent-reviewer with the test_quality lint gate so markdown prose-pinning, self-mocking, private-helper calls, and verbatim wording tests are banned at write time and culled in review."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T22:07:23-06:00"}
seq: 17
kind: "user-rule"
components: ["skill/coder-core", "agent/test-intent-reviewer"]
evidence: ["census", "user rule"]
watches: []
test: ""
asked: "2026-12-04: user ruled to block markdown prose-pinning, self-mocking, private-helper, and verbatim-wording tests in both lint and toolkit prompts"
proof: []
unmeasured: "Rule-meter runs for coder-core and test-intent-reviewer are pending (Opus seven-day rate window resets 2026-12-06T23:00Z); mechanical enforcement already runs in tests/lint.sh via tests/test_quality.py."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `claude/.claude/skills/coder-core/SKILL.md` (`## Tests are yours`): explicitly tells the coder to delete tests that self-mock the unit under test, call a private helper directly, or pin verbatim markdown prose or message wording.
- `claude/.claude/agents/test-intent-reviewer.md` (`## Step 4` and `## Step 6`): explicitly classifies markdown prose-pinning, verbatim message-wording, self-mocking, and direct private-helper tests as `CULL` / `CULL-MINOR` shapes unless an acceptance criterion requires them.
- Pairs with `5c2a3e930`, which landed `tests/test_quality.py`, its `tests/lint.sh` gate, and the matching line in `docs/toolkit-script-rules.md`.

## Evidence

Suite audit in dotfiles found 72+ verbatim markdown prose-pinning tests, 11 self-mocking tests, 34 mock-only tests, 10 private-helper tests, and 2,270 long-sentence wording assertions before cleanup in `5c2a3e930`. Verified `bash tests/lint.sh` catches all four codes (`TQ001`–`TQ004`) with file and line diagnostics and passes cleanly on the suite.

## Result

Prompt guidance in `coder-core` and `test-intent-reviewer` matches the `tests/test_quality.py` lint gate; rule-meter arms have not yet run (see `unmeasured`).

## Watch

None: enforced mechanically by `tests/lint.sh` (`tests/test_quality.py`) on dotfiles changes.

## Back-out

Revert the three sentences in `claude/.claude/skills/coder-core/SKILL.md` and `claude/.claude/agents/test-intent-reviewer.md` and restore their previous hashes in `docs/rule-anchors.md`.
