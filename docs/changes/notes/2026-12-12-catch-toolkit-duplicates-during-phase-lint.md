---
type: "Change"
change_type: "fixed"
title: "Catch toolkit duplicates during phase lint"
description: "The dotfiles phase gate runs changed-file lint, including duplicate function names and token clones involving the selected Python scripts."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T21:03:05-06:00"}
seq: 54
kind: "fix"
components: ["script/lint", "script/gate-commands"]
evidence: ["local replay", "test run"]
watches: []
proof: ["2026-12-12: scratch/516_replay.py ran the phase command resolver, coder_gate.py set and finish, targeted review and lint on a disposable Git checkout. A repeated function name passed scoped lint before and failed afterwards. Removing the copy let the gate pass."]
queue: "516"
---

## Change

`claude/.claude/scripts/code/gate_commands.py` supplies `bash tests/lint.sh {files:.py}` for the toolkit checkout alongside its named test commands. `tests/lint.sh` sends the selected Python toolkit scripts to `tests/duplicate_code.py`. The checker compares them with the full existing set of scripts but reports only duplicate names and jscpd pairs involving a selected file. Without file arguments it still checks every pair.

## Evidence

Before the change, the same new helper failed the full duplicate check, passed targeted lint and produced no phase command. The separate helper search reports candidates, not lint failures. It is unchanged.

## Result

The phase gate rejected the duplicate with a CI workflow present. Scoped lint and a local targeted review also rejected a renamed token copy. A clean file passed despite an unrelated pair. The six focused test files passed all 201 tests. The incident cost a CI retry; CI already catches it, so no new permanent test.

## Watch

The comparison still reads the full toolkit and uses npx when available. Watch phase latency. Review rounds still defer commands to CI when configured; the planned coder gate checks locally.

## Back-out

Revert the phase command and the two lint changes together.
