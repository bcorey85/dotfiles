---
type: "Change"
change_type: "fixed"
title: "Separate the scorer and implementation sessions in toolkit lane briefs"
description: "For a new evaluation, the implementer supplies a session ID and receives the frozen scorer reference, not the held-out cases."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T22:15:53-06:00"}
seq: 58
origin: "session-report"
kind: "procedure-rule"
components: ["shared/lane-brief"]
evidence: ["procedure run"]
watches: []
asked: "2026-12-12: The user approved the independent scorer handoff at registration rather than a merge check."
proof: ["2026-12-12 isolated Git walkthrough: rule_meter.py run-all --dry-run and gh_queue.py claimed --registration each exited 1 for identical scorer and implementer session IDs, 0 for distinct IDs. Changing the task or the listed key after freezing it returned 1."]
queue: "535"
---

## Change

`claude/.claude/skills/_shared/lane-brief.md` names the pre-implementation handoff for new and revised evaluation inputs. A separate session freezes the scorer from the acceptance criteria. The orchestrator checks session identities and supplies only the target and commit to the implementing lane.

## Evidence

The same session wrote a change and the scenarios intended to evaluate it. A single-branch diff cannot establish independent authorship across repositories.

## Result

Both launch paths rejected the same declared session and accepted different sessions in an isolated replay. The check verifies declarations, not identity. No change to ordinary tests or merge checks.

## Watch

-

## Back-out

Revert the handoff and its anchor.
