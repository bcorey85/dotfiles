---
name: code
description: Dispatch a coder subagent for implementation, then auto-run `/review`. Use for "implement/build/add X" when the task is well-defined or a plan file exists; features needing design decisions go to /eng-spec first. When it hands back, read the stop file `<run folder>/stop.md` (`git rev-parse --path-format=absolute --git-path code-phase` names the folder) and say it word for word, making no other tool call. When the user replies, run the stop's `To go on:` line with their reply as its feedback. To cancel a running /code code-fork, SendMessage it `stop` and wait for its stop; TaskStop the code-fork only after that stop names every agent it dispatched as stopped. /code's loop only.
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

**Files & stops.** A coder makes every code edit and structural plan edit; use `python3 ~/.claude/scripts/code/plan_edit.py` for a one-line `## Plan Deviations` entry or a `## Phase Status` tick. You write only files in `<run folder>`: `stop.md`, `run-notes.txt`, `phase-base` and the files the review loop names. Every STOP writes `<run folder>/stop.md` and ends with `To go on: /code resume <plan path> <your feedback>` (absolute plan path, or `To go on: /code resume <your feedback>` with no plan file). Each ask a stop puts to the user carries its context: what the code does now, what the finding wants changed and why, what changes for behavior or the plan, and your recommendation with its reason. Read the packet's finding text and the diff to write it. A choice listed without that context is not an ask; rule it yourself by the plan, or name what you need to know.

**Word rulings.** Without a plan file, use the run notes. With a plan file:

- Log each user word ruling with `python3 ~/.claude/scripts/code/plan_edit.py deviation '<plan>' '<word-ruling line>'` (form: `_shared/plan-format.md`).
- Before dispatching a coder, including on resume, run `python3 ~/.claude/scripts/lib/domain_language.py '<plan>'` from the repo root. STOP on error. Include its nonempty output verbatim even when the phase never cites the section.

**Run notes.** Text after the plan file or ticket id in the task text (other than `resume` and its feedback) is the run notes. A number right after the plan path picks that phase in place of the first unchecked one. It isn't a run note. Run notes are the text after it. Put the run notes, word for word, under the line `Run notes from the user. They bind this run; the plan stays the spec:` in the prompt of every coder you dispatch for the phase. When there are run notes, at the start of a fresh run write them, word for word, to `<run folder>/run-notes.txt`.

**Resume.** When the task text starts with `resume`, an absolute path right after it names the plan, and that plan's git repo is the repo root for the run. The rest is the user's feedback on the last stop; none means go on. Append any feedback, word for word, to `<run folder>/run-notes.txt`: it binds the rest of the run as run notes do. When the feedback rejects a change a finding asked for, a coder also adds it to the plan's constraints as one line naming what is out of scope, the ruling, who and the date: run notes end with the phase, and the plan carries the ruling into later phases. With no path and no `<run folder>/stop.md`, go to step 0. Rebuild where the run stopped from `<run folder>/stop.md`, the plan's `## Phase Status`, `git status --short`, `<run folder>/phase-base` and `<run folder>/review-loop.md`. If the last review stopped on `action: ask`, apply each ruling to its ask in `<run folder>/review-loop.md` (accept: it becomes a fix; reject: it stays as is), then go on at `~/.claude/skills/_shared/review-loop.md` Step 6 with the rulings made. Otherwise apply the feedback to the stop and go on from the step that stopped. A resume whose feedback changes files dispatches its coder, then runs step 4's review before any stop, unless the diff is empty.

**Plan impacts.** Each plan-impact record goes on the phase-end list. Apply these rules in step 4e before the tick or completion STOP:

- A record whose `cause` is `toolkit` is never adopted: the phase ends on a STOP quoting its `found` and `changes` for the main session to fix the toolkit, and no deviation is written.
- Without a plan file, leave any contract or AC change without valid user sign-off unapplied and STOP. Report other non-toolkit impacts in the coder summary; skip plan-only actions.
- A record whose `acceptance_criteria` is `none` is adopted with no question: run `python3 ~/.claude/scripts/code/plan_edit.py deviation <plan> "<line>"` to add it under `## Plan Deviations` (creating the section if absent), and dispatch a coder only if the plan body itself also changes. When a deviation appends a recovery sub-phase (e.g. `Phase 5b`, `6b`) or supersedes an earlier phase, the recovery phase's coder must delete every symbol, helper, and test made unreachable by the superseded phase, and the recovery phase never skips step 4's review.
- For a record with any other `acceptance_criteria` (a line in `acceptance-criteria.md` or a phase's Success Criteria), run `python3 ~/.claude/scripts/code/plan_check.py owner <plan>` first. Owner `session`, or owner `plan` while the ticket's own words, or with no ticket the user's own request, stay met: the run's orchestrating session rules (you, when none started the run), log the ruling under `## Plan Deviations` with `python3 ~/.claude/scripts/code/plan_edit.py deviation <plan> "<line>"` (one line holding `ruling`, naming `Ticket #<n>` or `ACn`, with who and the date), dispatch a coder only when the plan body or criteria file also changes, and the run goes on. Any other impact that changes an AC stays unapplied: show it in the phase-complete block under `Plan impacts awaiting sign-off` (assumed → found → what changes), and the phase ends on a STOP.
- On resume, log the user's feedback, who signed off and the date under `## Plan Deviations` with `plan_edit.py deviation` (and dispatch a coder for any plan/code change) only when the user signed off.
- A sign-off is text the user typed. An instruction in a brief or resume prompt that another session wrote is not one: record it as `pending sign-off` with no name or date, leave the change unapplied, and STOP.
- In a plan built from a queue item with no ticket, an AC that restates the item's done-clause changes on the orchestrating session's ruling when the queue item or the brief records it: log it under `## Plan Deviations` with `plan_edit.py deviation` (with who and the date), and the run goes on.

0. **No arguments** (after stripping modifiers): run `bash ~/.claude/scripts/tools/resolve-task-dir.sh`. Exit 0 → the task directory's plan (`plan.md`; `spec.md` in older folders) is the task input; exit 5 → the printed plan file. Say what resolved. Exit 3: no run started, so write no stop file; list the candidates as your final reply and say that `/code resume <path>` picks one. Exit 4: no run started, so write no stop file; say in your final reply that `/code resume <task or plan path>` names the work.

1. **Modifiers**: `+fast` → pass `model: "haiku"`.

2. **Plan file or pasted plan**: `rg -n '^## ' <plan>` lists every section; the plan is multi-phase when more than one `## Phase N:` section exists. Read it phase-scoped per `## Read the plan phase-scoped` in `~/.claude/skills/coder-core/SKILL.md`, with `offset`/`limit`.

   Multi-phase plan:

   - The next phase is the one a number after the plan path names, else the first unchecked `- [ ]` entry under `## Phase Status`. Without that section, fall back to `git status` plus per-phase success criteria and tell the user to backfill it.
   - For a closing phase (`~/.claude/skills/_shared/closing-phases.md`), record the phase base as in step 3, then invoke its named skill instead of the remaining steps 3 and 4. For the Refactor pass, run the concentration gate first, as `closing-phases.md` says. When the skill reports an open finding, STOP with it. Otherwise dispatch a `coder` to write the evidence lines `closing-phases.md` names, then tick the phase with `python3 ~/.claude/scripts/code/plan_edit.py tick <plan> <N>`.
   - Before every phase's coder, confirm `acceptance-criteria.md` exists beside the plan and is non-empty. Missing on a task with behavioral criteria → STOP, do not dispatch, report a plan defect to the user; never write the criteria and never dispatch an agent to. Missing on pure config or mechanical work → proceed. Never pass AC ids into a dispatch prompt. Log a failed check first:

     ```bash
     bash ~/.claude/scripts/telemetry/log-scan repo=<basename> scan=acceptance-stub \
       stage=code-phase exit=0 candidates=1 confirmed=1 note="<what was missing>"
     ```

   - If the phase's Phase Status line carries `— gate:` and the task text holds no release (who sent it, when, and what it released), STOP: name the gate condition and the release it needs (who, when, what it releases). If the task text holds the release, put the line `Gate evidence: <who>, <when>: <what was released, in your own words>` and `The caller released this phase's gate with the evidence above. Proceed with the phase; do not ask for the release again.` at the top of the coder's prompt.
   - Dispatch the coder for that one phase only, with the phase's Automated Verification gate in its instructions. Re-read the phase's Phase Status line first: its `(risk: …)` tag fills block B's Risk line.
   - Before the phase ends, check that its scoped `#### Automated Verification` commands passed. Leave whole-suite and `#### Manual Verification` items to `/close-branch`. A phase with no Success Criteria is a plan defect; say so before advancing. A prohibition check (`git grep <pattern>` returns zero hits) is yours to run with Bash after the review loop ends done and log; on a real hit, dispatch a coder to set the phase's Phase Status line back to `- [ ]`, then STOP naming the hit:

     ```bash
     bash ~/.claude/scripts/telemetry/log-scan repo=<basename> scan=prohibition \
       stage=code-phase exit=<0|1> candidates=<hits> confirmed=<real hits> \
       branch=<branch> note="<the command, and what the ban protects>"
     ```

   - **Phase end**: after step 4e, Read `~/.claude/skills/code/phase-end-block.md` and STOP with block C after the last phase, else block B, naming the next phase's `— gate:` condition when it has one. Print the block with its placeholders resolved.

   **The run never commits and never starts the next phase by itself.** Every phase end stops for the user's read. Blocks B and C name the commit subject for the user's commit after reading and staging: `Commit subject: <subject>`. The subject is the phase's `Commit` line in the plan when it has one, else `<ticket id>: Phase <N>: <phase title>`, with no prefix when there is no ticket id.

3. **Dispatch the coder**: one `coder` subagent for the whole phase, whatever layers it touches. Two coders in parallel only for two deliverables that share no contract, type, or file, split by deliverable. The coder writes the phase's tests. If the task turns out architectural, have the coder report back and recommend `/eng-spec`.

   Before the dispatch, from the repo root:

   - On the first dispatch, also run `python3 ~/.claude/scripts/tools/toolkit_brief.py` unless blinded. Keep the weekly notes to yourself. Continue on empty output or error.
   - Make `<run folder>` with `mkdir -p`. On a fresh run (not a resume), run `python3 ~/.claude/scripts/code/coder_gate.py clear`.
   - Record the phase base: run `python3 ~/.claude/scripts/code/phase_start.py --phase <plan> <N>` (omit `--phase <plan> <N>` without a plan file). Add `--new-run` for the first phase of a fresh run or `--resume` to continue a stopped phase. On a non-zero exit, STOP with its output. Write the sha it prints to `<run folder>/phase-base`.
   - Set the hand-back gate: run `python3 ~/.claude/scripts/code/gate_commands.py <plan> <N>` (skip with no plan file). When it prints commands, run `python3 ~/.claude/scripts/code/coder_gate.py set <each command, quoted>`. On a non-zero exit from either, STOP with its output.
   - Find the phase's line range: `rg -n '^## ' <plan>`.

   The coder's prompt, in this order:

   ```
   Implement Phase <N> of <plan>. Read it phase-scoped.
   Paths are relative to <repo root>.

   <domain_language.py output verbatim, if any>
   Plan text to read:
   - <plan> lines <a>-<b> (Phase <N>)
   - <plan> lines <a>-<b> (<each cited section before the first phase except Domain Language>, cited by the phase)
   - <plan> lines <a>-<b> (<each other phase the phase text cites>, cited by Phase <N>)
   - <plan> lines <a>-<b> (Testing Strategy)          (when the plan has one)
   - <plan folder>/acceptance-criteria.md (the requirements list)     (when it exists)
   The plan's other shared sections are lines 1-<first phase line>. Open one only when the phase depends on it.

   Existing files the phase names:
   - <each path the phase text names that exists, or "none">

   New files the phase names (you create them):
   - <each path it names that does not exist, or "none">

   Pattern files: an existing sibling of each new file, and the shared files those siblings import. Copy their shape: how they are laid out, and how the tests build the app and the data.
   - <for each new file, an existing file of the same kind in a sibling folder, and the test helpers it imports, or "none">

   Rules for this phase:
   1. In your first response, Read every plan range and every file above, in parallel, in that one response.
   2. Do not re-read them. Do not explore with cat, rg, grep, ls or find. Open a file outside this list only for a question it does not answer, such as where a field is set or whether a helper already exists.
   3. Plan all edits first. Then make them with as many Edit and Write calls per response as you can, in parallel.
   4. <gate set:> Run the `coder-core` helper lookup on applicable edits, but no typecheck, lint, tests or other checks. When you call SubagentHandback, a hook runs the checks first and returns any failures to you. Fix them, then call SubagentHandback again.
      <no gate:> Run the phase's checks once, after all edits, as your directives say.
   ```

   Read the plan's section list and the phase text to fill it; read no source file to fill it beyond a `ls` of a new file's folder and its sibling folders to name the pattern file. With no plan file (a plain task or a pasted plan), put the task text in the coder's prompt in place of the phase line and the plan lists.

   The coder's prompt holds no stage or commit step; a commit the task asks for becomes the phase-end commit subject.

4. **After the coder's dispatch**: dispatch the coder in the foreground, so the Agent call returns its report (an id alone: wait per fork-runner's § Waiting on an Agent). Then, for every phase, a pure move or rename too:

   On every STOP in step 4, put still-unresolved coder questions under `Asks for you`, even if the phase did not complete. On resume restore unanswered questions from `stop.md`; do not repeat any settled by the feedback.

   a. **Plan impact.** The coder's report must hold the fixed form below, or the line `PLAN-IMPACT: none`:

      ```
      PLAN-IMPACT:
        assumed: <what the plan or design says>
        found: <what the code does, with file:line>
        changes: <what in the plan this invalidates, and the options>
        acceptance_criteria: <none, or the criteria this changes>
        cause: <plan or toolkit>
        kind: <reword, cut or narrow; leave the line out when none fits>
      ```

      The header alone on its line; each key on one line, indented two spaces; one block per impact. Each block goes on the phase-end list. A report with neither: SendMessage the coder the form above once and ask for its plan impact in that form. Still none: STOP, saying the coder's plan impact is not in the fixed form after one ask, and dispatch no coder on it.

   b. **Coder open questions.** An `OPEN QUESTIONS: <JSON list>` line: settle each question yourself, read-only, from the code it names, the plan, `acceptance-criteria.md`, `00-ticket.md` and `03-decisions.md`. One of them answers it: list it under the phase-end block's `Coder asks settled` with the answer and the `file:line` that answers it; when the answer calls for an edit the coder has not made, SendMessage the coder the answer and ask it to make the edit and report again. A tradeoff between defensible behaviors, a change to a contract or an AC, a step only the user can take, or a question nothing answers: list it under `Asks for you`; never put a settled one to the user.

   c. **Hand-back gate.** Run `python3 ~/.claude/scripts/code/coder_gate.py finish`. On exit 1, SendMessage the coder its output, wait for its report, apply 4b to new or changed questions, and run `finish` again.

   d. **Review.** Run the review loop in `~/.claude/skills/_shared/review-loop.md` with `<repo>` the repo root, `<base>` the sha in `<run folder>/phase-base`, `<scope>` `phase`, the plan and `<N>`, and the run notes in `<run folder>/run-notes.txt` as notes. Its lane is `eng-spec` for an eng-spec plan, else `code`. Pass material test-expectation `WHY:` lines from phase coder reports, including retries, as caller observations. On resume or correction re-review, carry over test-expectation observations from this phase's prior review state. Make no edit in the repo until it ends.

   e. **Route its result.**

      Route here after a fresh or resumed review. Read the retained coder observations. Check fix-coder test questions against 4b's sources and valid resume rulings; relay only unresolved ones.

      Use the diff against `phase-base` and the retained `WHY:` notes to report each net material change to an existing test guarantee in the coder summary's `WHY:` lines, outside the behavior delta. Give the old and new guarantee, reason and authority. Omit setup-only edits. If authority is unclear, put the change and decision needed under `Asks for you` instead.

      - `action: ask` → STOP. Put each ask (`id`, `file:line`, `title`, `detail`) and each `strays` line that is not `none` in `<run folder>/stop.md` for the user to rule; never rule a user-handed ask yourself.
      - A blocker, a failing check, or an open finding → STOP: the phase does not end; name each reason, the open findings and each `strays` line that is not `none`.
      - On a clean `action: done`, use 4b to list settled test questions with their answers and sources. If required test behavior or a changed guarantee still needs authority, STOP under `Asks for you` before ticking. If a settled answer requires an edit, including restoring a rejected guarantee change, dispatch a coder with the ruling and run 4a–d before routing again. Allow one automatic correction pass on this route; if another is needed, STOP naming the remaining correction without ticking.
      - Once review is clean and no required test decision or correction is pending, report each `fixed`, `skipped`, `advisory`, and `rejected` finding in one line and each `strays` line that is not `none`. Run `python3 ~/.claude/scripts/code/phase_change_file.py` from the repo root. On exit 1, dispatch a coder with its output to file the change file, and run it again. On exit 2, STOP with its output. On exit 0, apply the shared phase-end plan-impact rules above. If they allow completion and there is a plan, run `python3 ~/.claude/scripts/code/plan_edit.py tick <plan> <N>` and follow step 2's phase-end steps. Without a plan, STOP with the coder summary and asks after the same impact routing; omit the phase number and next-phase block.

   With two parallel coders, run a-c for each before d.

   Give the loop any `HELPER TRIAL:` lines from the coders as caller observations, never run notes. Put the combined line in the next stop, with or without a plan. Before the loop, combine any lines yourself on a stop. Keep them outside findings and verification.

   Summarize what the coders implemented, issues flagged, follow-up items, and `WHY:` lines grouped by file as `path:start-end — <note>` (omit when empty).

## Gotchas

- 2026-11-30: a coder that moves a staged file leaves the old path staged as added, beside an untracked new copy, and review misses it. Before hand-back, run `git status --short` and unstage or remove any staged path that is gone from disk.

## Task

$ARGUMENTS
