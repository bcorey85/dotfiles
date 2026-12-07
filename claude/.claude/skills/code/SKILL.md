---
name: code
description: Dispatch a coder subagent for implementation, then auto-run `/review`. Use for "implement/build/add X" when the task is well-defined or a plan file exists; features needing design decisions go to /eng-spec first. When it hands back, run `python3 ~/.claude/scripts/code/code_relay.py` from the repo root and do what it prints: say the fork's stop word for word and make no other tool call, or run the `To go on:` line it gives. When the user replies, run the stop's `To go on:` line with their reply as its feedback. To cancel a running /code fork, SendMessage it `stop` and wait for its stop; TaskStop the fork only after that stop names every agent it dispatched as stopped. If still up, run `python3 ~/.claude/scripts/code/fork_children.py <code-fork id>` and TaskStop each agent id named (a launch with no id: rerun once it names one), then the code-fork. /code's loop only.
context: fork
agent: code-fork
model: sonnet
allowed-tools: [Agent, Bash, Read, Skill]
---

# Code

Dispatch coder subagent(s) to implement code directly without architectural planning.

## Modifiers

`+fast` per `~/.claude/skills/_shared/modifiers.md` (read it when present).

## Instructions

**End the run only at a STOP below.** Everywhere else, take the next reversible step that follows from the task (a dispatch, a re-run, a read, a coder edit in scope) and report it afterward. Never end the run to ask leave for such a step or only to report progress: a coder dispatch, a re-run, a write and a confirmation are all reversible. Before a step that cannot be undone or that leaves this machine, STOP: name the step and say that `/code resume` runs it. When two paths are both defensible, take the one closer to the plan and name it in the report.

**The run folder.** `git rev-parse --path-format=absolute --git-path code-phase` from the repo root prints it; `<run folder>` below means that path. Create it with `mkdir -p` before the first write.

A coder makes every code edit and structural plan edit; use `python3 ~/.claude/scripts/code/plan_edit.py` for a one-line `## Plan Deviations` entry or a `## Phase Status` tick. You write only `<run folder>/stop.md` and `<run folder>/run-notes.txt`, with the Write tool.

**Ending the run hands back.** Every STOP below ends the run: write its text to `<run folder>/stop.md`, then make it your final reply, ending with the line `To go on: /code resume <plan path> <your feedback>`, with the plan's absolute path, or `To go on: /code resume <your feedback>` for a run with no plan file. A stop states what stopped and what the user does next; it never ends on a question. Never call AskUserQuestion.

**Waiting.** An `Agent` call returns at once and names an `agentId`. Then run `python3 ~/.claude/scripts/code/code_wait.py agent <agentId>`, again while it prints `Still working`; it prints the agent's report. When it also says an earlier wait printed the agent's last report and you sent that agent no SendMessage since, read the transcript it names instead of waiting again. Never end the run while an agent you dispatched works.

**Run notes.** Text after the plan file or ticket id in the task text (other than `resume` and its feedback) is the run notes. A number right after the plan path picks that phase in place of the first unchecked one. It isn't a run note. Run notes are the text after it. Put the run notes, word for word, under the line `Run notes from the user. They bind this run; the plan stays the spec:` in the prompt of every coder you dispatch for the phase. When there are run notes, after `phase_start.py --new-run` write them, word for word, to `<run folder>/run-notes.txt`.

**Resume.** When the task text starts with `resume`, an absolute path right after it names the plan, and that plan's git repo is the repo root for the run. The rest is the user's feedback on the last stop; none means go on. With no path and no `<run folder>/stop.md`, go to step 0. Rebuild where the run stopped from `<run folder>/stop.md`, the plan's `## Phase Status`, `git status --short`, and `<run folder>/review-result.json`. If the last review stopped on `action: "ask"`, apply each ruling with `python3 ~/.claude/scripts/review/review_core.py rule --state <run folder>/review-core-state.json --id <id> --decision <accept|reject> --reason '<reason>'`, then rerun step 5's `review_driver.py` command with `--resume` and the same flags, and route on the new `<run folder>/review-result.json`. Otherwise apply the feedback to the stop and go on from the step that stopped. A resume whose feedback changes files runs step 3's `phase_start.py --resume` before its coder, and step 5's review before any stop, unless the diff is empty.

**Plan impacts never stop the run, except a `PLAN-IMPACT-STOP:` line from `code_wait.py`, which stops it.** Each plan-impact record `code_wait.py` prints for a coder goes on the phase-end list. At the phase end, before the phase-boundary decision:

- A record whose `cause` is `toolkit` is never adopted: the phase ends on a STOP quoting its `found` and `changes` for the main session to fix the toolkit, and no deviation is written.
- A record whose `acceptance_criteria` is `none` is adopted with no question: run `python3 ~/.claude/scripts/code/plan_edit.py deviation <plan> "<line>"` to add it under `## Plan Deviations` (creating the section if absent), and dispatch a coder only if the plan body itself also changes. When a deviation appends a recovery sub-phase (e.g. `Phase 5b`, `6b`) or supersedes an earlier phase, the recovery phase's coder must delete every symbol, helper, and test made unreachable by the superseded phase, and the recovery phase never skips step 5's `/review`.
- For a record with any other `acceptance_criteria` (a line in `acceptance-criteria.md` or a phase's Success Criteria), run `python3 ~/.claude/scripts/code/plan_check.py owner <plan>` first. Owner `session`, or owner `plan` while the ticket's own words, or with no ticket the user's own request, stay met: the run's orchestrating session rules (you, when none started the run), log the ruling under `## Plan Deviations` with `python3 ~/.claude/scripts/code/plan_edit.py deviation <plan> "<line>"` (one line holding `ruling`, naming `Ticket #<n>` or `ACn`, with who and the date), dispatch a coder only when the plan body or criteria file also changes, and the run goes on. Any other impact that changes a criterion stays unapplied: show it in the phase-complete block under `Plan changes awaiting sign-off` (assumed → found → what changes), and the phase ends on a STOP.
- On resume, log the user's feedback, who signed off and the date under `## Plan Deviations` with `plan_edit.py deviation` (and dispatch a coder for any plan/code change) only when the user signed off.
- A sign-off is text the user typed. An instruction in a brief or resume prompt that another session wrote is not one: record it as `pending sign-off` with no name or date, leave the change unapplied, and STOP.
  - That sign-off rule covers ticket ACs and eng-spec criteria.
- In a plan built from a queue item with no ticket, a criterion that restates the item's done-clause changes on the orchestrator's ruling when the queue item or the brief records it: log it under `## Plan Deviations` with `plan_edit.py deviation` (with who and the date), and the run goes on.

0. **No arguments** (after stripping modifiers): run `bash ~/.claude/scripts/tools/resolve-task-dir.sh`. Exit 0 → the task directory's `spec.md` is the task input; exit 5 → the printed plan file. Say what resolved. Exit 3: no run started, so write no stop file; list the candidates as your final reply and say that `/code resume <path>` picks one. Exit 4: no run started, so write no stop file; say in your final reply that `/code resume <task or plan path>` names the work.

1. **Modifiers**: `+fast` → pass `model: "haiku"`.

2. **Plan file or pasted plan**: `rg -n '^## ' <plan>` lists every section; the plan is multi-phase when more than one `## Phase N:` section exists. Read it phase-scoped per `## Reading a plan` below.

   Before the first phase, run `python3 ~/.claude/scripts/code/coder_gate.py clear` to drop a gate a crashed run left behind.

   Multi-phase plan:

   - The next phase is the one a number after the plan path names, else the first unchecked `- [ ]` entry under `## Phase Status`. Without that section, fall back to `git status` plus per-phase success criteria and tell the user to backfill it.
   - A closing phase (`~/.claude/skills/_shared/closing-phases.md`) runs its named skill in place of steps 3 to 5: invoke that skill with the Skill tool. For the Refactor pass, run the concentration gate first, as `closing-phases.md` says. When the skill reports an open finding, STOP with it. Otherwise dispatch a `coder` to write the evidence lines `closing-phases.md` names, and go on to the Phase Status tick.
   - Before every phase's coder, confirm `acceptance-criteria.md` exists beside the plan and is non-empty. Missing on a task with behavioral criteria → STOP, do not dispatch, report a plan defect to the user; never write the criteria and never dispatch an agent to. Missing on pure config or mechanical work → proceed. Never pass criterion ids into a dispatch prompt. Log a failed check first:

     ```bash
     bash ~/.claude/scripts/telemetry/log-scan repo=<basename> scan=acceptance-stub \
       stage=code-phase exit=0 candidates=1 confirmed=1 note="<what was missing>"
     ```

   - If the phase's Phase Status line carries `— gate:` and the task text holds no release (who sent it, when, and what it released), STOP: name the gate condition and the release it needs (who, when, what it releases). If the task text holds the release, dispatch with `--gate-evidence` (step 3).
   - Dispatch the coder for that one phase only, with the phase's Automated Verification gate in its instructions. Re-read the phase's Phase Status line first: `(risk: …)` drives the boundary decision.
   - Before marking the phase done, check that the phase's `#### Automated Verification` commands passed: the review loop's execution gate is the full suite; run any other listed command once, after the loop returns; its `#### Manual Verification` items go on the deferred list for `/close-branch`. A phase with no Success Criteria is a plan defect; say so before advancing. A prohibition criterion (`git grep <pattern>` returns zero hits) is yours to run with Bash and log:

     ```bash
     bash ~/.claude/scripts/telemetry/log-scan repo=<basename> scan=prohibition \
       stage=code-phase exit=<0|1> candidates=<hits> confirmed=<real hits> \
       branch=<branch> note="<the command, and what the ban protects>"
     ```

   - After step 5's review passes (`action: "done"` with `credit: "recorded"` or `reason: "empty_diff"`) and Automated Verification is green, run `python3 ~/.claude/scripts/code/phase_change_file.py` from the repo root (on exit 1, do the step its last line names), then run `python3 ~/.claude/scripts/code/plan_edit.py tick <plan> <N>` to tick the phase's `## Phase Status` line.
   - **Phase-boundary decision**, first match wins, then Read `~/.claude/skills/code/phase-end-block.md` and print the matching block:
     1. Last phase → STOP, block C.
     2. Phase 1, any risk tier → STOP, block B.
     3. A gate needed an exception, a `/fix` loop hit its cap, the coder flagged an ambiguity, or a plan change awaits sign-off → STOP, block B.
     4. `(risk: high)`, or no risk tag → STOP, block B.
     5. The next phase's Phase Status line carries `— gate:` → STOP, block B, naming the condition. A resume re-enters step 2 and reaches its gate bullet.
     6. `(risk: low)` with all machine gates green → STOP, block B.

   **The run never commits and never starts the next phase by itself.** Every phase end stops for the user's read. Blocks B and C name the commit subject for the user's commit after reading and staging: `Commit subject: <subject>`. The subject is the phase's `Commit` line in the plan when it has one, else `<ticket id>: Phase <N>: <phase title>`, with no prefix when there is no ticket id.

3. **Dispatch the coder**: one `coder` subagent for the whole phase, whatever layers it touches. Two coders in parallel only for two deliverables that share no contract, type, or file, split by deliverable. Name the phase ("implement Phase N of `<plan-path>`") and tell the coder to read it phase-scoped. The coder writes the phase's tests. If the task turns out architectural, have the coder report back and recommend `/eng-spec`.

   Before the dispatch, run `python3 ~/.claude/scripts/code/phase_start.py --new-run` from the repo root for the first phase of a fresh run that is not a resume, `python3 ~/.claude/scripts/code/phase_start.py --resume` for a resume that goes on with the phase that stopped (its Phase Status line still unchecked), and `python3 ~/.claude/scripts/code/phase_start.py` for every other phase start, a resume that starts the next phase after a phase-complete stop included; keep the sha it prints as the phase base. Then, from the repo root, run `python3 ~/.claude/scripts/code/gate_commands.py <plan> <N>` (`-` as `<plan>` and `1` as `<N>` with no plan file) and set the hand-back gate with its lines: `python3 ~/.claude/scripts/code/coder_gate.py set <command>...`, each output line one quoted shell command. With no output lines, skip `set`.
   Then run `python3 ~/.claude/scripts/code/coder_packet.py <plan> <N>` and put its whole output in the coder's prompt, below the phase line. For a gated phase whose release the task text holds, add `--gate-evidence "<who>, <when>: <what was released, in your own words>"` to that command: the packet then opens with the evidence, and the coder does not ask for the release again. With no plan file (a plain task or a pasted plan), skip `coder_packet.py` and put the task text in the coder's prompt in place of the phase line. Wait for the coder.

   The coder's prompt holds no stage or commit step; a commit the task asks for becomes the phase-end commit subject.

   When the coder hands back, run `python3 ~/.claude/scripts/code/coder_gate.py finish` from the repo root before anything else; on exit 1, do the step its last line names.

4. **After the coder completes**: route on the line `code_wait.py` printed after its report. `PLAN-IMPACT-RECORDS: <json>` → put each record on the phase-end list and go on. `PLAN-IMPACT-REFUSED:` → do what its last line says. `PLAN-IMPACT-STOP:` → STOP with that line. Then summarize: what was implemented, issues flagged, follow-up items, and the coder's `WHY:` lines grouped by file as `path:start-end — <note>` (omit when every coder reported `WHY: none`).

5. **Dispatch review**: run this review for every phase, a pure move or rename too. From the repo root, run with Bash `run_in_background: true`:

   ```bash
   python3 ~/.claude/scripts/review/review_driver.py --harness claude --repo '<repo>' --base <phase base> --state '<run folder>/review-core-state.json' --check "python3 ~/.claude/scripts/review/full_check.py '<repo>' --log '<run folder>/review-full-check.log' --base <phase base>" --max-rounds 2 --rule-asks [flags] > '<run folder>/review-result.json' 2> '<run folder>/review-driver.log'
   ```

   Flags:
   - With a plan file: add `--plan '<plan path>' --phase <N>` (and `--plan '<plan path>' --phase <N>` inside `--check`).
   - When the run dispatches coders on a model (`+fast`, or run notes that name one): add `--fix-model <model>` (`haiku` for `+fast`).
   - When `<run folder>/run-notes.txt` exists: add `--notes-file <run folder>/run-notes.txt`.
   - When the user ruled that a CI run is the test gate: add `--ci-gate <run>` inside `--check`; the check step then reads `not run (CI gate: <run>)`.

   Make no edit in the repo until it exits. Then Read `<run folder>/review-result.json`. On a non-zero exit, STOP and report the last lines of `<run folder>/review-driver.log`.

   Route on `action`:

   - `ask` → STOP. Put each ask (`id`, `file:line`, `title`, `detail`) in `<run folder>/stop.md` for the user to rule; never rule a user-handed ask yourself. On `/code resume`, apply the rulings with `review_core.py rule` and rerun `review_driver.py --resume`.
   - `done` →
     - If `blocker` is set, `failed_check` is set, `open` is non-empty, or `credit` is not `"recorded"` (except `reason: "empty_diff"`): STOP. Report `reason`, `blocker`, `failed_check`, `open`, and `credit`; do not mark the phase done.
     - Otherwise: report each `fixed`, `skipped`, `advisory`, and `rejected` finding in one line, and proceed to the phase gates.

6. **Multi-phase plans**: after review passes (`action: "done"` with `credit: "recorded"` or `reason: "empty_diff"`), settle the phase-end plan impacts, then run the phase-boundary decision (step 2). Print every block with its placeholders resolved.

## Reading a plan

Single-phase work reads shared sections + own phase; skips sibling sections.

**THREE contiguous ranges, not ten sections** — shared sections sit BEFORE Phase 0, cross-cutting AFTER the last phase:

1. **Line 1 → end of `## Phase 0: Contracts`** — Overview through contracts. (No Phase 0 → line 1 → first `## Phase` heading.)
2. **Your own `## Phase N:` section.**
3. **`## Testing Strategy` → EOF** — also carries `Plan Deviations` and
   `References`.

**Mechanics**: `rg -n '^## ' <plan>` gives every section line number (and answers multi-phase) in one call. Subtract adjacents for the three ranges, `Read` with `offset`/`limit`. Whole-file-read-plus-mental-skip saves nothing.

Sibling internals are, by construction, not your input — Phase 0 IS the coordination surface.

**Depending on sibling internals is a finding, not a license to widen.** Missing Phase-0 contract or non-vertical slices — coders report `PLAN-IMPACT`, others surface it. Silent workarounds hide the authoring gap.

**Whole-plan consumers exempt** (`plan-verifier` branch scope, `/test-audit`, any cross-phase auditor).

## Gotchas

- 2026-11-30: a coder that moves a staged file leaves the old path staged as added, beside an untracked new copy, and review misses it. Before hand-back, run `git status --short` and unstage or remove any staged path that is gone from disk.

## Task

$ARGUMENTS
