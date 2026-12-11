---
type: "Change"
change_type: "changed"
title: "AC materiality ruling, coder concept-module-first, test-reviewer ticket ranking; turn-end formatter pass"
description: "Batch left staged in ~/dotfiles by pi session 01a26530 (2026-12-11): global CLAUDE.md lets the orchestrating session rule on a criterion diff that changes no verdict and no behavior (#295); coder.md checks for an existing concept module before creating a util folder and names the chosen module in its hand-back (#73); test-reviewer Step 3b ranks the ticket's own ACs above acceptance-criteria.md and the plan (#22); turn_end_gate.py and loop_transcript.py carry a formatter pass with no behavior change."
generated: {"by": "pi/gpt-6.2-sol", "at": "2026-12-11T10:52:23-06:00"}
seq: 5
kind: "fix"
components: ["agent/coder", "agent/test-reviewer", "script/turn-end-gate", "script/loop-transcript"]
evidence: ["agent-evals#295 AC sign-off materiality; SG1/SG2 meter cells run by the originating session", "agent-evals#73 coder concept-module-first; CM01/CM02 meter cells run by the originating session", "agent-evals#22 test-reviewer ticket-over-criteria ranking; TR05/TR06 meter cells run by the originating session", "turn_end_gate.py AST-identical to HEAD; loop_transcript.py differs only by explicit OSError re-raise wrappers and a spelled-out resume unpacking"]
watches: []
test: "tests/scripts/test_turn_end_gate.py::StagedClaimGateTest"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

Batch of prompt-rule edits left staged in the ~/dotfiles main checkout by pi session 01a26530, plus a formatter pass on the two turn-end scripts:

- `claude/.claude/CLAUDE.md` (Ticket Acceptance Criteria): a criterion diff that changes no verdict and no behavior (note text, wording or ordering only, same pass/fail result) is not a cut; the orchestrating session rules on it and records who and when, with no user sign-off. A diff that can change a verdict still goes to the user. (agent-evals#295)
- `claude/.claude/agents/coder.md`: before creating a util, hook or api folder or module, look for an existing concept module for the same domain; a helper joins its concept module instead of starting a one-function folder. Only when none exists does the domain-named shared module rule apply. The hand-back names the module chosen or created. (agent-evals#73)
- `claude/.claude/agents/test-reviewer.md` Step 3b: the ticket's own acceptance criteria outrank acceptance-criteria.md and the plan; with no ticket, the criteria file outranks the plan. Contradictions are `fix` findings naming the criterion contradicted. (agent-evals#22)
- `claude/.claude/scripts/gates/turn_end_gate.py`: formatter pass only (AST-identical to HEAD).
- `claude/.claude/scripts/lib/loop_transcript.py`: formatter pass, plus two explicit `except OSError: raise` wrappers around transcript reads and one `*resume` unpacking spelled out; no behavior change.

## Evidence

agent-evals#295, #73 and #22, implemented by pi session 01a26530 in the ~/dotfiles main checkout during its 2026-12-11 queue pass; its transcript shows rule-meter runs for the SG (sign-off), CM (concept-module) and TR (ticket-ranking) scenario families. The two script files were verified formatting-only: AST comparison against HEAD (turn_end_gate.py identical; loop_transcript.py differing only as described above).

## Result

`bash tests/lint.sh` on both script files: all checks passed. `python3 tests/parallel_tests.py test_turn_end_gate.py test_loop_transcript.py`: 93 tests OK (82 + 11).

## Watch

None.

## Back-out

Revert the commit.
