---
type: "Change"
change_type: "changed"
title: "Register eight branch facts hooks after the writer lands"
description: "Register branch facts collection for Bash commands, questions, completed turns and interrupted sessions."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T13:16:41-06:00"}
seq: 39
kind: "user-rule"
components: ["script/branch-facts"]
evidence: ["reproduction"]
watches: []
asked: "2026-12-12: Enable the eight approved branch facts hooks after the reviewed writer lands."
---

## Change

`claude/.claude/settings.json` registers the branch facts writer from dotfiles#73. Bash snapshots and commit attribution run synchronously. Question, turn and recovery hooks run asynchronously.

## Evidence

Removing just the eight entries from the parsed settings produced the same JSON as master. The registration, settings helper, branch facts and telemetry switch checks passed (67 tests).

## Result

The settings contain eight hook registrations across seven event types. Live event delivery still needs verification in a session with the new settings. The existing `AskUserQuestion` denial means its hook remains dormant.

## Watch

Check the next branch recap for missing session facts or hook failures.

## Back-out

Remove just the eight branch_facts.py entries with the settings hook helper.
