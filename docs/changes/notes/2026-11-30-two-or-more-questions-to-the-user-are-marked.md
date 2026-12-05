---
type: "Change"
change_type: "added"
title: "Two or more questions to the user are marked, numbered and split"
description: "When one message puts two or more questions or decisions to the user, each starts on its own line with a question mark emoji and its number, the recommendation follows an arrow, and a rule line splits them, so the user sees each one without hunting in the text."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T07:05:39-06:00"}
seq: 1
kind: "user-rule"
components: ["rule/global-claude-md"]
evidence: ["user rule", "rule meter"]
watches: []
asked: "2026-11-30: the user approved the exact section after asking on 2026-11-29 to have it proposed"
proof: []
unmeasured: "No second leg: no intake number in the work logs shows how questions reach the user, so only the meter backs the rule. The meter grades the marker only, not the number, the arrow, the rule line or whether replies read better. One task and one prompt level, Opus only. Two formats keep their own markers and differ from the rule: eng-spec 5-decisions.md opens a decision with 🔷 and review_asks.py opens a review ask with 🔶; no run shows which one a session follows."
---

## Change

The global `CLAUDE.md` gains a `## Questions to the User` section between `## Messages to Other Sessions` and `## Compact instructions`. It tells a session that puts two or more questions or decisions to the user in one message to start each on its own line with ❓ and its number, put ➡ before its recommendation, and put a `---` line between them. The text is the metered rule text word for word. The opencode `AGENTS.md` is a symlink to this file. Always-loaded words in the file (`wc -w`): 1,167 before, 1,208 after, so 41 added. It lets the toolkit delete nothing.

## Evidence

- user rule
- rule meter

## Result

UQ01, competing level, Opus, live global file kept out of both arms: on 8/8, off 0/8, marker only. The earlier drop of this line read an off arm that already marked its questions. `bin/rule_trials.jsonl` in agent-evals logs UQ01 as MOVES; the 2/2 and 2/2 counts in its row are the earlier smoke.

## Watch

None: no intake number reads it.

## Back-out

Delete the `## Questions to the User` section from the global `CLAUDE.md` and its row in `docs/rule-anchors.md`.
