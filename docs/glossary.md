# Glossary

Use one name for each toolkit concept. `Avoid` applies only to that meaning. A review finding is not an
issue, but a GitHub issue is still an issue. This glossary does not prescribe ordinary English.

## Sessions and lanes

- **base branch** (noun): The branch a lane was cut from. The base commit is the commit it was cut at. `base_branch` and `base_commit` in `agent-toolkit/claude/.claude/scripts/lib/lane_entries.py`
- **close** (verb): Remove a lane's worktree and its lane entry. The branch goes only if it is merged. `close_lane` in `scripts/.local/lib/lane_core.py`; `scripts/.local/bin/herdr-lane-resume`
- **continue** (verb): Prompt a live session whose last turn stopped early to go on. Avoid: "resume" (reopens a dead lane; the printed `resumed` and the `.resumed` state file keep the word). `scripts/.local/bin/herdr-lane-continue`; `continue_stopped_pane` in `scripts/.local/bin/herdr-wake-limited`
- **dead lane** (noun): A lane with no running session, or one stopped on an error. `agent-toolkit/claude/.claude/scripts/tools/lane_status.py`
- **dispatch** (verb): Start a subagent with a prompt. Avoid: "launch", "spawn" (for a subagent; a subprocess spawn is fine). `Agent` tool call
- **finished lane** (noun): A lane whose tree is clean and whose own commits are merged. `inspect_lane` in `scripts/.local/lib/lane_core.py`
- **harness** (noun): The agent program a pane runs: Claude Code, agy or pi. `--harness` in `scripts/.local/bin/herdr-dev`
- **land** (verb): Merge a finished branch into the main branch and push it. `land` in `agent-toolkit/claude/.claude/scripts/tools/land_lane.py`; `agent-toolkit/claude/.claude/scripts/tools/merge_gate.py`
- **lane** (noun): A worktree and branch with a brief, worked by one session at a time, which reports to an orchestrating session unless started standalone. Avoid: "worker" (the review run's `--lane` option and `lane=` key are code keys and stay). `agent-toolkit/claude/.claude/scripts/lib/lane_entries.py`
- **lane entry** (noun): The saved record of one lane. Avoid: "lane file entry". `validate_entry` in `agent-toolkit/claude/.claude/scripts/lib/lane_entries.py`
- **lane file** (noun): The JSON file that holds one lane entry. `lane_file` in `agent-toolkit/claude/.claude/scripts/lib/lane_entries.py`
- **lane session** (noun): The session that works in a lane now. `/clear` replaces it and the lane goes on. `session_id` in `agent-toolkit/claude/.claude/scripts/lib/lane_entries.py`
- **main checkout** (noun): The repo's first worktree, which linked worktrees hang off. In a bare layout it is the bare repository folder. `require_main_checkout_of` in `scripts/.local/lib/main-checkout.bash`
- **open lane** (noun): A lane that still has a lane entry, even if its session is dead or its work is merged. `LANE_OPEN` in `scripts/.local/lib/worktree_prune_eval.py`
- **orchestrating session** (noun): The session that starts lanes, rules on their asks and lands their branches. Avoid: "orchestrator". `agent-toolkit/claude/.claude/CLAUDE.md`, section "Messages to Other Sessions"
- **prune** (verb): Remove the merged worktrees that belong to no open lane. `scripts/.local/bin/herdr-worktree-prune`
- **resume** (verb): Reopen a dead lane on its saved session. `resume_lane` in `scripts/.local/bin/herdr-lane-resume`
- **sweep** (verb): Close every finished lane. Avoid: "prune" (removes worktrees, not lanes). `sweep_lanes` in `scripts/.local/lib/lane_core.py`
- **ticket** (noun): The work item a branch builds, from a tracker or the queue, with its ACs. `TICKET_FILE_NAME` in `agent-toolkit/claude/.claude/scripts/lib/plan_criteria.py`

## Review loop

- **blocker** (noun): A finding marked as one that must be fixed before the change can count as clean. `blocker:` in section "The result" of `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`
- **finding** (noun): One problem a reviewer reports at one place in the code. Avoid: "issue" (reads as a GitHub issue). `FINDING_CLASSES` in `agent-toolkit/claude/.claude/scripts/lib/review_row_vocab.py`
- **fix pass** (noun): One coder edit over a round's fix findings, or over a failing check's output. Avoid: "fix run" (a run holds several fix passes), "fix round". Step 5 of `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`
- **fix-removed-change** (state): Done reason: fix passes removed the change under review. `fix_gutted_change` in Step 5.3 of `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`
- **hand-back** (noun): The report a subagent returns to the session that dispatched it. `SubagentHandback` tool call; `agent-toolkit/claude/.claude/scripts/lib/loop_transcript.py`
- **nit** (noun): A finding of the lowest level: worth noting, never required. `NIT` in `agent-toolkit/claude/.claude/scripts/lib/review_row_vocab.py`
- **review loop** (noun): The rounds of review and fix passes that run on a change until it is clean or a done reason stops it. `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`
- **round budget** (noun): The number of review rounds a loop runs before it stops with `max_rounds_reached`. Avoid: "round cap". `<round budget>` in section "Inputs" of `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`
- **setup-fault** (state): Done reason: the check could not run on this machine. `SETUP_FAULT` in `agent-toolkit/claude/.claude/scripts/review/full_check_base.py`
- **stray** (noun): A file a fix pass changed outside the round's files that no finding names. The loop reports it and never puts it back. Step 5.2 and the `strays:` result line in `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`

## Asks and rulings

- **AC** (noun): One numbered acceptance item of a ticket; criteria names the file that lists them. Avoid: "criterion". `ID_LINE` in `agent-toolkit/claude/.claude/scripts/lib/plan_criteria.py`
- **accepted** (state): Ask outcome: the ruler took the ask. Avoid: "approved", "yes" (not outcome words the ruling command takes). `ask_outcome` in section "Rows" of `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`
- **ask** (noun): Anything the user or a session rules on: a finding that waits for a ruling before any change is made, or a point put to the user. Avoid: "question" (a coder report's open question is a different thing). `ASK` in `agent-toolkit/claude/.claude/scripts/lib/review_row_vocab.py`
- **coder packet** (noun): The block /code puts in the coder's prompt for one plan phase. Avoid: "brief" for the coder's prompt (a brief starts a lane). `agent-toolkit/claude/.claude/skills/code/SKILL.md`, Step 3
- **decision log** (noun): The plan's record of rulings and sign-offs (eng-spec's `03-decisions.md`). Avoid: "decision ledger". `sign_off_names` in `agent-toolkit/claude/.claude/scripts/lib/plan_criteria.py`
- **deferred** (state): Work moved to the phase's end instead of done now. the phase-end list in `agent-toolkit/claude/.claude/skills/code/SKILL.md`
- **open question** (noun): A question a coder's report leaves open on its `OPEN QUESTIONS:` line. `OPEN_QUESTIONS_LINE` in `agent-toolkit/claude/.claude/scripts/code/coder_report.py`
- **pending** (state): Waiting for a ruling, outside an ask outcome: a pending file, a pending plan impact, a pending sign-off. `pending sign-off` in `agent-toolkit/claude/.claude/skills/code/SKILL.md`
- **phase** (noun): One numbered step of a plan, built by one coder pass and checked by one review. Avoid: "plan step". `agent-toolkit/claude/.claude/scripts/lib/plan_format.py`
- **plan drift** (noun): Code that no longer matches what its plan says. `plan-drift` class in `agent-toolkit/claude/.claude/scripts/lib/review_row_vocab.py`
- **plan folder** (noun): The folder that holds a plan file (or will), and optionally its ticket and `acceptance-criteria.md`. `PlanFolder` in `agent-toolkit/claude/.claude/scripts/lib/plan_criteria.py`
- **plan impact** (noun): A coder finding whose fix changes the plan. Avoid: "plan change" (not the status or key name). `PlanImpact` in `agent-toolkit/claude/.claude/scripts/lib/plan_impact.py`
- **protected file** (noun): A file a coder edits only after the user's own ruling, such as a CLAUDE.md or `settings.json`. The scripts CLAUDE.md is the exception: the orchestrating session rules on it. Avoid: "approval-only file". Step 6 of `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`
- **rejected** (state): Ask outcome: the ruler declined the ask. `REJECTED` in `agent-toolkit/claude/.claude/scripts/lib/ask_outcome_words.py`
- **relayed ruling** (event): A user ruling given in one session and recorded by another, with the relaying session's name and the time of the user's turn, never the user's words. `agent-toolkit/claude/.claude/scripts/code/phase_rulings.py`
- **ruling** (noun): The recorded verdict on an ask: accept or reject. Avoid: "decision" (the decision log keeps its name). Step 6 of `agent-toolkit/claude/.claude/skills/_shared/review-loop.md`
- **sign-off** (noun): A decision log line that says who ruled and when. Identifiers keep `signoff`. `sign_off_names` in `agent-toolkit/claude/.claude/scripts/lib/plan_criteria.py`
- **standing ruling** (noun): A ruling, by the user or the orchestrating session, that covers every later reword of an AC (`covers: rewords`) or every owner-line edit (`covers: owner-lines`). `STANDING_RULING_FORM` in `agent-toolkit/claude/.claude/scripts/lib/standing_rulings.py`

## Checks and tree identity

- **base run** (noun): One run of a command on a clean worktree of the base commit, to see whether a failure was there before the change. `agent-toolkit/claude/.claude/scripts/review/base_failure_run.py`
- **block** (verb): What a gate does when it stops a call. Avoid: "refuse", "deny" (for a hook stopping a call). `permissionDecision` in a hook's output
- **close run** (noun): The run of every test command a plan owes when its branch closes. It is not the full check. `agent-toolkit/claude/.claude/scripts/review/close_commands.py`
- **full check** (noun): The repo's whole quality check, run once when a branch closes, under a time limit; with `--base`, only the parts the change touches. Avoid: "full suite run", "full suite" (a check-only repo runs no suite). `agent-toolkit/claude/.claude/scripts/review/full_check.py`
- **full-check receipt** (noun): The record that a full check ran on one tree; a gate accepts it only when its result verified the tree. "Receipt" alone means this record. `receipt_problem` in `agent-toolkit/claude/.claude/scripts/lib/full_check_receipt.py`
- **gate** (noun): A deterministic check that can block a step, such as a hook gate or the coder gate. A reviewer agent is never a gate. `agent-toolkit/claude/.claude/scripts/gates/`; `agent-toolkit/claude/.claude/scripts/code/coder_gate.py`
- **review credit** (noun): The record a clean review writes for the reviewed tree. `write_credit` in `agent-toolkit/claude/.claude/scripts/lib/review_credit.py`
- **reviewed tree** (noun): The tree a clean review covered, so a push of that same tree passes. Avoid: "receipt" (the review credit records the reviewed tree). `agent-toolkit/claude/.claude/scripts/lib/reviewed_tree.py`
- **suite receipt** (noun): The record of one local run of the test suite on one tree. Avoid: "receipt" alone (the full-check receipt). `agent-toolkit/claude/.claude/scripts/lib/suite_receipts.py`
- **targeted check** (noun): The run of only the commands the changed files need, after a phase or a fix pass. It never earns a full-check receipt. `agent-toolkit/claude/.claude/scripts/review/full_check_targeted.py`
- **targeted evidence** (noun): The record of a finished targeted check. Avoid: "targeted receipt" (a receipt records a full check). `write_targeted_evidence` in `agent-toolkit/claude/.claude/scripts/lib/full_check_receipt.py`
- **tree fingerprint** (noun): The identity of a tree's content against its base; the work tree uses `work_tree_fingerprint`. `tree_fingerprint` in `agent-toolkit/claude/.claude/scripts/lib/reviewed_tree.py`

## Forks, gates and stores

- **code-fork** (noun): The forked agent that runs the `/code` and `/review findings=` steps. Avoid: "fork" alone (also a herdr worktree fork), "code fork". `FORK_AGENT_TYPE` in `agent-toolkit/claude/.claude/scripts/lib/agent_names.py`
- **run folder** (noun): The folder where a code-fork keeps its state and stop files. `RUN_FOLDER_NAME` in `agent-toolkit/claude/.claude/scripts/lib/code_run_names.py`
- **stop file** (noun): The file a code-fork writes when it stops: `stop.md` from /code, `review-stop.md` from /review findings=. `STOP_FILES` in `agent-toolkit/claude/.claude/scripts/lib/stop_file_names.py`
- **turn-end state** (noun): What a session's transcript says when a turn ends: the newest typed prompt, whether the turn messaged a peer session or started a herdr lane, the open background work, its Bash commands and its tail. Every Stop check reads it once. `TurnEndState` in `agent-toolkit/claude/.claude/scripts/lib/turn_end_state.py`

## Dotfiles

- **direct-edit repo** (adjective): A repo where the session edits files itself instead of dispatching a coder. `CLAUDE.md`, section "Working with This Repo"
- **owner line** (noun): A bullet under `## Owners` in the scripts CLAUDE.md that names the module owning a fact. `OWNER_LINE` in `agent-toolkit/claude/.claude/scripts/lib/owner_lines.py`
- **template** (noun): A stowed herdr or starship file that `theme-mode` turns into the real machine-local file. Avoid: "config" alone (the generated file is the config). `CLAUDE.md`, section "Stow Packages"

## Diff review

- **collapsed file** (noun): A viewed file shown as one row. The collapse ends at the next load; the viewed mark stays. `collapsedSinceLoad` in `hunk/.config/hunk/extensions/claude-review.ts`
- **handoff target** (noun): The word the hunk extension or `nvim-jump` leaves for the review pane or popup when hunk exits: a tool to run, or `claude` when the notes are already sent. `scripts/.local/lib/handoff-command.bash`
- **viewed mark** (noun): The saved record that the user has reviewed one file at its current patch. It lasts across loads. `isViewed` in `hunk/.config/hunk/extensions/claude-review.ts`

## Architecture and direction

- **accretion** (noun): Growth that adds code, rules, flags or parallel paths without removing or unifying existing ones, raising complexity per unit of behavior. A plan's Reuse Map search and a file's fix-commit churn are its checks. Avoid: "entropy", "drift" (plan drift is plan-to-code divergence), "slop". `churn_summary` in `agent-toolkit/claude/.claude/scripts/lib/fix_churn.py`; reviewer tag `[accretion]`
- **collapse pass** (noun): A discrete reset on a heavily patched or bloated surface that replaces accumulated patches or overlapping modules with one simpler abstraction and deletes the old ones. `/refactor simplify` is the command name only. Avoid: "garbage collection", "simplify pass", "simplification". `/refactor simplify`; `gate_line` in `agent-toolkit/claude/.claude/scripts/code/concentration.py`; reviewer tag `[collapse]`
- **convergence** (noun): Ongoing work that moves a codebase or toolkit toward a simpler, minimal shape aligned with its spec and invariants rather than adding special cases. Convergence is the ongoing direction; a collapse pass is the discrete reset. `TAO.md` principle 3 ("Convergent iteration, not accretive patching") in agent-evals
