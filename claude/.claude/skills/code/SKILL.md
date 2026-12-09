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

Read `~/.claude/skills/_shared/fork-runner.md` whole first and follow it.

**End the run only at a STOP below.** Everywhere else, take the next reversible step that follows from the task (a dispatch, a re-run, a read, a coder edit in scope) and report it afterward. Never end the run to ask leave for such a step or only to report progress: a coder dispatch, a re-run, a write and a confirmation are all reversible. Before a step that cannot be undone or that leaves this machine, STOP: name the step and say that `/code resume` runs it. When two paths are both defensible, take the one closer to the plan and name it in the report.

**Files & stops.** A coder makes every code edit and structural plan edit; use `python3 ~/.claude/scripts/code/plan_edit.py` for a one-line `## Plan Deviations` entry or a `## Phase Status` tick. You write only `<run folder>/stop.md` and `<run folder>/run-notes.txt`. Every STOP writes `<run folder>/stop.md` and ends with `To go on: /code resume <plan path> <your feedback>` (absolute plan path, or `To go on: /code resume <your feedback>` with no plan file). Each decision a stop puts to the user carries its context: what the code does now, what the finding wants changed and why, what changes for behavior or the plan, and your recommendation with its reason. Read the packet's finding text and the diff to write it. A choice listed without that context is not a decision; rule it yourself by the plan, or name what you need to know.

**Run notes.** Text after the plan file or ticket id in the task text (other than `resume` and its feedback) is the run notes. A number right after the plan path picks that phase in place of the first unchecked one. It isn't a run note. Run notes are the text after it. Put the run notes, word for word, under the line `Run notes from the user. They bind this run; the plan stays the spec:` in the prompt of every coder you dispatch for the phase. When there are run notes, after `code_phase.py start ... --new-run` write them, word for word, to `<run folder>/run-notes.txt`.

**Resume.** When the task text starts with `resume`, an absolute path right after it names the plan, and that plan's git repo is the repo root for the run. The rest is the user's feedback on the last stop; none means go on. Append any feedback, word for word, to `<run folder>/run-notes.txt`: it binds the rest of the run as run notes do. When the feedback rejects a change a finding asked for, a coder also adds it to the plan's constraints as one line naming what is out of scope, the ruling, who and the date: run notes end with the phase, and the plan carries the ruling into later phases. With no path and no `<run folder>/stop.md`, go to step 0. Rebuild where the run stopped from `<run folder>/stop.md`, the plan's `## Phase Status`, `git status --short`, and `<run folder>/review-result.json`. If the last review stopped on `action: "ask"`, apply each ruling with `python3 ~/.claude/scripts/review/review_core.py rule --state <run folder>/review-core-state.json --id <id> --decision <accept|reject> --reason '<reason>'`, then run `python3 ~/.claude/scripts/code/code_phase.py after-coder - -- --resume` and route on what it prints. Otherwise apply the feedback to the stop and go on from the step that stopped. A resume whose feedback changes files runs step 3's `start` with `--resume` before its coder, and step 4's `after-coder` before any stop, unless the diff is empty.

**Plan impacts never stop the run, except a `PLAN-IMPACT-STOP:` line from `code_phase.py`, which stops it.** Each plan-impact record `code_phase.py` prints for a coder goes on the phase-end list. At the phase end, before the phase-end block:

- A record whose `cause` is `toolkit` is never adopted: the phase ends on a STOP quoting its `found` and `changes` for the main session to fix the toolkit, and no deviation is written.
- A record whose `acceptance_criteria` is `none` is adopted with no question: run `python3 ~/.claude/scripts/code/plan_edit.py deviation <plan> "<line>"` to add it under `## Plan Deviations` (creating the section if absent), and dispatch a coder only if the plan body itself also changes. When a deviation appends a recovery sub-phase (e.g. `Phase 5b`, `6b`) or supersedes an earlier phase, the recovery phase's coder must delete every symbol, helper, and test made unreachable by the superseded phase, and the recovery phase never skips step 4's review.
- For a record with any other `acceptance_criteria` (a line in `acceptance-criteria.md` or a phase's Success Criteria), run `python3 ~/.claude/scripts/code/plan_check.py owner <plan>` first. Owner `session`, or owner `plan` while the ticket's own words, or with no ticket the user's own request, stay met: the run's orchestrating session rules (you, when none started the run), log the ruling under `## Plan Deviations` with `python3 ~/.claude/scripts/code/plan_edit.py deviation <plan> "<line>"` (one line holding `ruling`, naming `Ticket #<n>` or `ACn`, with who and the date), dispatch a coder only when the plan body or criteria file also changes, and the run goes on. Any other impact that changes a criterion stays unapplied: show it in the phase-complete block under `Plan impacts awaiting sign-off` (assumed → found → what changes), and the phase ends on a STOP.
- On resume, log the user's feedback, who signed off and the date under `## Plan Deviations` with `plan_edit.py deviation` (and dispatch a coder for any plan/code change) only when the user signed off.
- A sign-off is text the user typed. An instruction in a brief or resume prompt that another session wrote is not one: record it as `pending sign-off` with no name or date, leave the change unapplied, and STOP.
- In a plan built from a queue item with no ticket, a criterion that restates the item's done-clause changes on the orchestrator's ruling when the queue item or the brief records it: log it under `## Plan Deviations` with `plan_edit.py deviation` (with who and the date), and the run goes on.

0. **No arguments** (after stripping modifiers): run `bash ~/.claude/scripts/tools/resolve-task-dir.sh`. Exit 0 → the task directory's `spec.md` is the task input; exit 5 → the printed plan file. Say what resolved. Exit 3: no run started, so write no stop file; list the candidates as your final reply and say that `/code resume <path>` picks one. Exit 4: no run started, so write no stop file; say in your final reply that `/code resume <task or plan path>` names the work.

1. **Modifiers**: `+fast` → pass `model: "haiku"`.

2. **Plan file or pasted plan**: `rg -n '^## ' <plan>` lists every section; the plan is multi-phase when more than one `## Phase N:` section exists. Read it phase-scoped per `## Read the plan phase-scoped` in `~/.claude/skills/coder-core/SKILL.md`, with `offset`/`limit`.

   Multi-phase plan:

   - The next phase is the one a number after the plan path names, else the first unchecked `- [ ]` entry under `## Phase Status`. Without that section, fall back to `git status` plus per-phase success criteria and tell the user to backfill it.
   - A closing phase (`~/.claude/skills/_shared/closing-phases.md`) runs its named skill in place of steps 3 and 4: invoke that skill with the Skill tool. For the Refactor pass, run the concentration gate first, as `closing-phases.md` says. When the skill reports an open finding, STOP with it. Otherwise dispatch a `coder` to write the evidence lines `closing-phases.md` names, then tick the phase with `python3 ~/.claude/scripts/code/plan_edit.py tick <plan> <N>`.
   - Before every phase's coder, confirm `acceptance-criteria.md` exists beside the plan and is non-empty. Missing on a task with behavioral criteria → STOP, do not dispatch, report a plan defect to the user; never write the criteria and never dispatch an agent to. Missing on pure config or mechanical work → proceed. Never pass criterion ids into a dispatch prompt. Log a failed check first:

     ```bash
     bash ~/.claude/scripts/telemetry/log-scan repo=<basename> scan=acceptance-stub \
       stage=code-phase exit=0 candidates=1 confirmed=1 note="<what was missing>"
     ```

   - If the phase's Phase Status line carries `— gate:` and the task text holds no release (who sent it, when, and what it released), STOP: name the gate condition and the release it needs (who, when, what it releases). If the task text holds the release, pass `--gate-evidence` to step 3's `start`.
   - Dispatch the coder for that one phase only, with the phase's Automated Verification gate in its instructions. Re-read the phase's Phase Status line first: its `(risk: …)` tag fills block B's Risk line.
   - Before the phase ends, check that the phase's `#### Automated Verification` commands passed: the review loop's execution gate is the full suite, and the coder gate runs the phase's other listed commands; its `#### Manual Verification` items go on the deferred list for `/close-branch`. A phase with no Success Criteria is a plan defect; say so before advancing. A prohibition criterion (`git grep <pattern>` returns zero hits) is yours to run with Bash after `TICKED:` and log; on a real hit, dispatch a coder to set the phase's Phase Status line back to `- [ ]`, then STOP naming the hit:

     ```bash
     bash ~/.claude/scripts/telemetry/log-scan repo=<basename> scan=prohibition \
       stage=code-phase exit=<0|1> candidates=<hits> confirmed=<real hits> \
       branch=<branch> note="<the command, and what the ban protects>"
     ```

   - **Phase end**: settle the phase-end plan impacts, then Read `~/.claude/skills/code/phase-end-block.md` and STOP with block C after the last phase, else block B, naming the next phase's `— gate:` condition when it has one. Print the block with its placeholders resolved.

   **The run never commits and never starts the next phase by itself.** Every phase end stops for the user's read. Blocks B and C name the commit subject for the user's commit after reading and staging: `Commit subject: <subject>`. The subject is the phase's `Commit` line in the plan when it has one, else `<ticket id>: Phase <N>: <phase title>`, with no prefix when there is no ticket id.

3. **Dispatch the coder**: one `coder` subagent for the whole phase, whatever layers it touches. Two coders in parallel only for two deliverables that share no contract, type, or file, split by deliverable. Name the phase ("implement Phase N of `<plan-path>`") and tell the coder to read it phase-scoped. The coder writes the phase's tests. If the task turns out architectural, have the coder report back and recommend `/eng-spec`.

   Before the dispatch, run from the repo root:

   ```bash
   python3 ~/.claude/scripts/code/code_phase.py start <plan> <N> [--new-run | --resume] [--gate-evidence "<who>, <when>: <what was released, in your own words>"]
   ```

   `--new-run` for the first phase of a fresh run that is not a resume, `--resume` for a resume that goes on with the phase that stopped (its Phase Status line still unchecked), neither for every other phase start, a resume that starts the next phase after a phase-complete stop included. `--gate-evidence` only for a gated phase whose release the task text holds; the coder then does not ask for the release again. With no plan file (a plain task or a pasted plan), pass `-` as `<plan>` and `1` as `<N>`, and put the task text in the coder's prompt in place of the phase line. On `STOP:`, STOP with its lines. On `NEXT:`, dispatch the coder as it says, with the packet between its markers whole in the prompt, below the phase line.

   The coder's prompt holds no stage or commit step; a commit the task asks for becomes the phase-end commit subject.

4. **After the coder's dispatch**: run this review for every phase, a pure move or rename too, from the repo root:

   ```bash
   python3 ~/.claude/scripts/code/code_phase.py after-coder <coder agentId> [-- <flags>]
   ```

   With two parallel coders, first wait on one with `code_wait.py agent <agentId>` (`_shared/fork-runner.md`): keep its report, put its `PLAN-IMPACT-RECORDS:` on the phase-end list, do what its `PLAN-IMPACT-REFUSED:` lines say, and STOP on its `PLAN-IMPACT-STOP:`. Only then run `after-coder` with the other coder's id.

   It waits on the coder, runs its hand-back gate, runs the review, routes the result and ticks the phase. Flags, only on the first call:
   - When the run dispatches coders on a model (`+fast`, or run notes that name one): `--fix-model <model>` (`haiku` for `+fast`).
   - When the user ruled that a CI run is the test gate: `--ci-gate <run>`; the check step then reads `not run (CI gate: <run>)`, or reads as a run with no `--ci-gate` when the suites-on-GitHub setting is on and the run is green but behind the tree.

   Make no edit in the repo until it prints `TICKED:` or `STOP:`. Route on its last line:
   - `Still working` → run the command it names.
   - Moved to the background (the review wait blocks until the review ends) → wait for its exit notice, then route on its output.
   - `NEXT:` → do the step it names, then run the command it names.
   - `PLAN-IMPACT-REFUSED:` lines → do what their last line says. `PLAN-IMPACT-RECORDS: <json>` → put each record on the phase-end list.
   - `CODER QUESTIONS SETTLED` → list each under the phase-end block's `Coder questions settled`; never put one to the user. `CODER QUESTIONS FOR THE USER` → list each under `Questions for you` in the stop or the phase-end block.
   - `STOP:` → STOP. For review asks, put each ask (`id`, `file:line`, `title`, `detail`) in `<run folder>/stop.md` for the user to rule; never rule a user-handed ask yourself. For other stops, report the digest it printed; the phase is not done.
   - `TICKED:` → report each `fixed`, `skipped`, `advisory`, and `rejected` finding in one line, and go to the phase end.

   Summarize the coder's report: what was implemented, issues flagged, follow-up items, and the coder's `WHY:` lines grouped by file as `path:start-end — <note>` (omit when every coder reported `WHY: none`). When `<repo>` is not your starting directory's repo, `review-result.json`, `review-driver.log` and `review-core-state.json` are in the folder `git -C '<repo>' rev-parse --path-format=absolute --git-path code-phase` prints, not in `<run folder>`.

## Gotchas

- 2026-11-30: a coder that moves a staged file leaves the old path staged as added, beside an untracked new copy, and review misses it. Before hand-back, run `git status --short` and unstage or remove any staged path that is gone from disk.

## Task

$ARGUMENTS
