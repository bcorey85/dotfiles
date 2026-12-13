---
type: "Change"
change_type: "fixed"
title: "Record verifier JSON against the named ticket"
description: "Branch verification records the verifier’s JSON against the named ticket file without retyping verdicts or falling back to a different branch ticket."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T19:50:49-06:00"}
seq: 51
kind: "procedure-rule"
asked: "2026-12-12: the user selected #517 to fix the ticket and verifier handoff without manual transcription"
components: ["agent/review-loop", "agent/plan-verifier", "script/verifier-rows", "skill/close-branch"]
evidence: ["local replay", "test run"]
watches: []
proof: ["2026-12-12: scratch/517_replay.py ran verifier_rows.py record in a disposable Git checkout with #490’s ticket, saved Markdown table and four stored rows wrapped as JSON. The explicit path changed from exit 2 to PASS, 0 gaps, 0 deferred. A different branch ticket no longer changed the result. The original prose exited 2 with no row or state write.", "tests/scripts/test_verifier_rows.py::RecordVerbTest.test_record_checks_the_json_verdict_against_the_named_ticket_not_the_branch_ticket failed before the change and passed after it."]
---

## Change

`claude/.claude/skills/_shared/review-loop.md` Step 7 requests a JSON object with a `rows` array and saves the reply verbatim. On a format error it asks the verifier once for the same verdicts in JSON. A remaining error blocks the handoff instead of becoming `NA`. `opencode/.config/opencode/agents/plan-verifier.md` uses the same output contract on a JSON dispatch.

The `record` command in `claude/.claude/scripts/lib/verifier_rows.py` checks the named `00-ticket.md` or legacy `*-00-ticket.md` against the folder’s ticket before resolution. It sends JSON through the existing verdict checks and still accepts legacy Markdown reports. A missing or conflicting ticket and a malformed JSON report fail before recording.

## Evidence

Local replay and test run. The original handoff was prose, not a JSON reply. The replay used saved verdicts to test the handoff, not to regrade the work. No model ran. This changes neither the verifier model nor reviewer selection, prompts for finding defects or the review round budget.

## Result

The four saved rows matched exactly. A partial verdict and an omitted label each produced one gap. The recorder rejected a cut-off JSON reply containing an N/A marker. The five focused test files ran 148 tests with no failures.

The input sweep parsed 72 of 74 local ticket folders identically by absolute ticket, relative ticket and directory. Two older plans already fail the Manual Verification grammar (a heading level and a fenced block). Of 31 saved local replies, 25 tables parsed and round-tripped as JSON; two tables used unknown verdicts and four replies were prose. No verdict was inferred from those six.

## Watch

At the next branch close, check that the verifier returns JSON directly and that any format retry preserves its verdicts. The replay did not measure model compliance.

## Back-out

Revert the report handoff and the recorder together. The stored branch state and review row formats did not change.
