# Glossary

Use one name for each toolkit concept. `Avoid` applies only to that meaning. A review finding is not an
issue, but a GitHub issue is still an issue. This glossary does not prescribe ordinary English.

## Sessions and lanes

### dispatch

_verb_ · `Agent` tool call

Start a subagent with a prompt.

Avoid: "launch", "spawn" (for a subagent; a subprocess spawn is fine)

### lane

_noun_ · `agent-toolkit/claude/.claude/scripts/lib/lane_entries.py`

A worktree and branch with a brief, worked by one session at a time, which reports to an orchestrating session
unless started standalone.

Avoid: "worker" (the review run's `--lane` option and `lane=` key are code keys and stay)

### lane session

_noun_ · `session_id` in `agent-toolkit/claude/.claude/scripts/lib/lane_entries.py`

The session that works in a lane now. `/clear` replaces it and the lane goes on.

### lane entry

_noun_ · `validate_entry` in `agent-toolkit/claude/.claude/scripts/lib/lane_entries.py`

The saved record of one lane.

Avoid: "lane file entry"

### lane file

_noun_ · `lane_file` in `agent-toolkit/claude/.claude/scripts/lib/lane_entries.py`

The JSON file that holds one lane entry.

### base branch

_noun_ · `base_branch` and `base_commit` in `agent-toolkit/claude/.claude/scripts/lib/lane_entries.py`

The branch a lane was cut from. The base commit is the commit it was cut at.

### main checkout

_noun_ · `require_main_checkout_of` in `scripts/.local/lib/main-checkout.bash`

The repo's first worktree, which linked worktrees hang off. In a bare layout it is the bare repository folder.

### harness

_noun_ · `--harness` in `scripts/.local/bin/herdr-dev`

The agent program a pane runs: Claude Code, agy or pi.

### open lane

_noun_ · `LANE_OPEN` in `scripts/.local/lib/worktree_prune_eval.py`

A lane that still has a lane entry, even if its session is dead or its work is merged.

### finished lane

_noun_ · `inspect_lane` in `scripts/.local/lib/lane_core.py`

A lane whose tree is clean and whose own commits are merged.

### dead lane

_noun_ · `agent-toolkit/claude/.claude/scripts/tools/lane_status.py`

A lane with no running session, or one stopped on an error.

### close

_verb_ · `close_lane` in `scripts/.local/lib/lane_core.py`; `scripts/.local/bin/herdr-lane-resume`

Remove a lane's worktree and its lane entry. The branch goes only if it is merged.

### sweep

_verb_ · `sweep_lanes` in `scripts/.local/lib/lane_core.py`

Close every finished lane.

Avoid: "prune" (removes worktrees, not lanes)

### prune

_verb_ · `scripts/.local/bin/herdr-worktree-prune`

Remove the merged worktrees that belong to no open lane.

### resume

_verb_ · `resume_lane` in `scripts/.local/bin/herdr-lane-resume`

Reopen a dead lane on its saved session.

### continue

_verb_ · `scripts/.local/bin/herdr-lane-continue`; `continue_stopped_pane` in `scripts/.local/bin/herdr-wake-limited`

Prompt a live session whose last turn stopped early to go on.

Avoid: "resume" (reopens a dead lane; the printed `resumed` and the `.resumed` state file keep the word)

### orchestrating session

_noun_ · `agent-toolkit/claude/.claude/CLAUDE.md`, section "Messages to Other Sessions"

The session that starts lanes, rules on their asks and lands their branches.

Avoid: "orchestrator"

### land

_verb_ · `land` in `agent-toolkit/claude/.claude/scripts/tools/land_lane.py`; `agent-toolkit/claude/.claude/scripts/tools/merge_gate.py`

Merge a finished branch into the main branch and push it.

### ticket

_noun_ · `TICKET_FILE_NAME` in `agent-toolkit/claude/.claude/scripts/lib/plan_criteria.py`

The work item a branch builds, from a tracker or the queue, with its ACs.

## Review loop

### review loop

_noun_ · `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`

The rounds of review and fix passes that run on a change until it is clean or a done reason stops it.

### blocker

_noun_ · `blocker:` in section "The result" of `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`

A finding marked as one that must be fixed before the change can count as clean.

### nit

_noun_ · `NIT` in `agent-toolkit/claude/.claude/scripts/lib/review_row_vocab.py`

A finding of the lowest level: worth noting, never required.

### finding

_noun_ · `FINDING_CLASSES` in `agent-toolkit/claude/.claude/scripts/lib/review_row_vocab.py`

One problem a reviewer reports at one place in the code.

Avoid: "issue" (reads as a GitHub issue)

### fix pass

_noun_ · Step 5 of `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`

One coder edit over a round's fix findings, or over a failing check's output.

Avoid: "fix run" (a run holds several fix passes), "fix round"

### fix-removed-change

_state_ · `fix_gutted_change` in Step 5.3 of `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`

Done reason: fix passes removed the change under review.

### hand-back

_noun_ · `SubagentHandback` tool call; `agent-toolkit/claude/.claude/scripts/lib/loop_transcript.py`

The report a subagent returns to the session that dispatched it.

### round budget

_noun_ · `<round budget>` in section "Inputs" of `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`

The number of review rounds a loop runs before it stops with `max_rounds_reached`.

Avoid: "round cap"

### setup-fault

_state_ · `SETUP_FAULT` in `agent-toolkit/claude/.claude/scripts/review/full_check_base.py`

Done reason: the check could not run on this machine.

### stray

_noun_ · Step 5.2 and the `strays:` result line in `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`

A file a fix pass changed outside the round's files that no finding names. The loop reports it and never puts it
back.

## Asks and rulings

### accepted

_state_ · `ask_outcome` in section "Rows" of `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`

Ask outcome: the ruler took the ask.

Avoid: "approved", "yes" (not outcome words the ruling command takes)

### protected file

_noun_ · Step 6 of `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`

A file a coder edits only after the user's own ruling, such as a CLAUDE.md or `settings.json`. The scripts CLAUDE.md is the exception: the orchestrating session rules on it.

Avoid: "approval-only file"

### ask

_noun_ · `ASK` in `agent-toolkit/claude/.claude/scripts/lib/review_row_vocab.py`

Anything the user or a session rules on: a finding that waits for a ruling before any change is made, or a point put to the user.

Avoid: "question" (a coder report's open question is a different thing)

### open question

_noun_ · `OPEN_QUESTIONS_LINE` in `agent-toolkit/claude/.claude/scripts/code/coder_report.py`

A question a coder's report leaves open on its `OPEN QUESTIONS:` line.

### decision log

_noun_ · `sign_off_names` in `agent-toolkit/claude/.claude/scripts/lib/plan_criteria.py`

The plan's record of rulings and sign-offs (eng-spec's `03-decisions.md`).

Avoid: "decision ledger"

### pending

_state_ · `pending sign-off` in `agent-toolkit/claude/.claude/skills/code/SKILL.md`

Waiting for a ruling, outside an ask outcome: a pending file, a pending plan impact, a pending sign-off.


### deferred

_state_ · the phase-end list in `agent-toolkit/claude/.claude/skills/code/SKILL.md`

Work moved to the phase's end instead of done now.

### rejected

_state_ · `REJECTED` in `agent-toolkit/claude/.claude/scripts/lib/ask_outcome_words.py`

Ask outcome: the ruler declined the ask.

### relayed ruling

_event_ · `agent-toolkit/claude/.claude/scripts/code/phase_rulings.py`

A user ruling given in one session and recorded by another, with the relaying session's name and the time of the user's turn, never the user's words.

### ruling

_noun_ · Step 6 of `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`

The recorded verdict on an ask: accept or reject.

Avoid: "decision" (the decision log keeps its name)

### sign-off

_noun_ · `sign_off_names` in `agent-toolkit/claude/.claude/scripts/lib/plan_criteria.py`

A decision log line that says who ruled and when. Identifiers keep `signoff`.

### standing ruling

_noun_ · `STANDING_RULING_FORM` in `agent-toolkit/claude/.claude/scripts/lib/standing_rulings.py`

A ruling, by the user or the orchestrating session, that covers every later reword of an AC (`covers: rewords`) or every owner-line edit (`covers: owner-lines`).

### AC

_noun_ · `ID_LINE` in `agent-toolkit/claude/.claude/scripts/lib/plan_criteria.py`

One numbered acceptance item of a ticket; criteria names the file that lists them.

Avoid: "criterion"

### coder packet

_noun_ · `agent-toolkit/claude/.claude/skills/code/SKILL.md`, Step 3

The block /code puts in the coder's prompt for one plan phase.

Avoid: "brief" for the coder's prompt (a brief starts a lane)

### phase

_noun_ · `agent-toolkit/claude/.claude/scripts/lib/plan_format.py`

One numbered step of a plan, built by one coder pass and checked by one review.

Avoid: "plan step"

### plan drift

_noun_ · `plan-drift` class in `agent-toolkit/claude/.claude/scripts/lib/review_row_vocab.py`

Code that no longer matches what its plan says.

### plan impact

_noun_ · `PlanImpact` in `agent-toolkit/claude/.claude/scripts/lib/plan_impact.py`

A coder finding whose fix changes the plan.

Avoid: "plan change" (not the status or key name)

### plan folder

_noun_ · `PlanFolder` in `agent-toolkit/claude/.claude/scripts/lib/plan_criteria.py`

The folder that holds a plan file (or will), and optionally its ticket and `acceptance-criteria.md`.

## Checks and tree identity

### gate

_noun_ · `agent-toolkit/claude/.claude/scripts/gates/`; `agent-toolkit/claude/.claude/scripts/code/coder_gate.py`

A deterministic check that can block a step, such as a hook gate or the coder gate. A reviewer agent is never a gate.

### block

_verb_ · `permissionDecision` in a hook's output

What a gate does when it stops a call.

Avoid: "refuse", "deny" (for a hook stopping a call)

### full check

_noun_ · `agent-toolkit/claude/.claude/scripts/review/full_check.py`

The repo's whole quality check, run once when a branch closes, under a time limit; with `--base`, only the parts the change touches.

Avoid: "full suite run", "full suite" (a check-only repo runs no suite)

### full-check receipt

_noun_ · `receipt_problem` in `agent-toolkit/claude/.claude/scripts/lib/full_check_receipt.py`

The record that a full check ran on one tree; a gate accepts it only when its result verified the tree. "Receipt" alone means this record.

### review credit

_noun_ · `write_credit` in `agent-toolkit/claude/.claude/scripts/lib/review_credit.py`

The record a clean review writes for the reviewed tree.

### reviewed tree

_noun_ · `agent-toolkit/claude/.claude/scripts/lib/reviewed_tree.py`

The tree a clean review covered, so a push of that same tree passes.

Avoid: "receipt" (the review credit records the reviewed tree)

### tree fingerprint

_noun_ · `tree_fingerprint` in `agent-toolkit/claude/.claude/scripts/lib/reviewed_tree.py`

The identity of a tree's content against its base; the work tree uses `work_tree_fingerprint`.

### base run

_noun_ · `agent-toolkit/claude/.claude/scripts/review/base_failure_run.py`

One run of a command on a clean worktree of the base commit, to see whether a failure was there before the change.

### close run

_noun_ · `agent-toolkit/claude/.claude/scripts/review/close_commands.py`

The run of every test command a plan owes when its branch closes. It is not the full check.

### suite receipt

_noun_ · `agent-toolkit/claude/.claude/scripts/lib/suite_receipts.py`

The record of one local run of the test suite on one tree.

Avoid: "receipt" alone (the full-check receipt)

### targeted check

_noun_ · `agent-toolkit/claude/.claude/scripts/review/full_check_targeted.py`

The run of only the commands the changed files need, after a phase or a fix pass. It never earns a full-check receipt.

### targeted evidence

_noun_ · `write_targeted_evidence` in `agent-toolkit/claude/.claude/scripts/lib/full_check_receipt.py`

The record of a finished targeted check.

Avoid: "targeted receipt" (a receipt records a full check)

## Forks, gates and stores

### code-fork

_noun_ · `FORK_AGENT_TYPE` in `agent-toolkit/claude/.claude/scripts/lib/agent_names.py`

The forked agent that runs the `/code` and `/review findings=` steps.

Avoid: "fork" alone (also a herdr worktree fork), "code fork"

### run folder

_noun_ · `RUN_FOLDER_NAME` in `agent-toolkit/claude/.claude/scripts/lib/code_run_names.py`

The folder where a code-fork keeps its state and stop files.

### turn-end state

_noun_ · `TurnEndState` in `agent-toolkit/claude/.claude/scripts/lib/turn_end_state.py`

What a session's transcript says when a turn ends: the newest typed prompt, whether the turn messaged a peer session or started a herdr lane, the open background work, its Bash commands and its tail. Every Stop check reads it once.

### stop file

_noun_ · `STOP_FILES` in `agent-toolkit/claude/.claude/scripts/lib/stop_file_names.py`

The file a code-fork writes when it stops: `stop.md` from /code, `review-stop.md` from /review findings=.

## Dotfiles

### direct-edit repo

_adjective_ · `CLAUDE.md`, section "Working with This Repo"

A repo where the session edits files itself instead of dispatching a coder.

### owner line

_noun_ · `OWNER_LINE` in `agent-toolkit/claude/.claude/scripts/lib/owner_lines.py`

A bullet under `## Owners` in the scripts CLAUDE.md that names the module owning a fact.

### template

_noun_ · `CLAUDE.md`, section "Stow Packages"

A stowed herdr or starship file that `theme-mode` turns into the real machine-local file.

Avoid: "config" alone (the generated file is the config)

## Diff review

### viewed mark

_noun_ · `isViewed` in `hunk/.config/hunk/extensions/claude-review.ts`

The saved record that the user has reviewed one file at its current patch. It lasts across loads.

### collapsed file

_noun_ · `collapsedSinceLoad` in `hunk/.config/hunk/extensions/claude-review.ts`

A viewed file shown as one row. The collapse ends at the next load; the viewed mark stays.

### handoff target

_noun_ · `scripts/.local/lib/handoff-command.bash`

The word the hunk extension or `nvim-jump` leaves for the review pane or popup when hunk exits: a tool to run, or
`claude` when the notes are already sent.

## Architecture and direction

### accretion

_noun_ · `churn_summary` in `agent-toolkit/claude/.claude/scripts/lib/fix_churn.py`; reviewer tag `[accretion]`

Growth that adds code, rules, flags or parallel paths without removing or unifying existing ones, raising complexity per unit of behavior. A plan's Reuse Map search and a file's fix-commit churn are its checks.

Avoid: "entropy", "drift" (plan drift is plan-to-code divergence), "slop"

### collapse pass

_noun_ · `/refactor simplify`; `gate_line` in `agent-toolkit/claude/.claude/scripts/code/concentration.py`; reviewer tag `[collapse]`

A discrete reset on a heavily patched or bloated surface that replaces accumulated patches or overlapping modules with one simpler abstraction and deletes the old ones. `/refactor simplify` is the command name only.

Avoid: "garbage collection", "simplify pass", "simplification"

### convergence

_noun_ · `TAO.md` principle 3 ("Convergent iteration, not accretive patching") in agent-evals

Ongoing work that moves a codebase or toolkit toward a simpler, minimal shape aligned with its spec and invariants rather than adding special cases. Convergence is the ongoing direction; a collapse pass is the discrete reset.
