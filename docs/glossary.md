# Glossary

One concept, one word. Use the canonical term; never a name it lists under Avoid.

## Sessions and lanes

### dispatch

_verb_ · `Agent` tool call; `FORK_AGENT_TYPE` in `claude/.claude/scripts/lib/agent_names.py`

Start a subagent with a prompt.

Avoid: "launch", "spawn" (for a subagent; a subprocess spawn is fine)

### lane

_noun_ · `claude/.claude/scripts/lib/lane_entries.py`

A session that works in its own worktree from a brief and reports to an orchestrating session.

Avoid: "worker" (the review run's `--lane` option and `lane=` key are code keys and stay)

### orchestrating session

_noun_ · `claude/.claude/CLAUDE.md`, section "Messages to Other Sessions"

The session that starts lanes, rules on their asks and lands their branches.

Avoid: "orchestrator"

### land

_verb_ · `land` in `claude/.claude/scripts/tools/land_lane.py`; `claude/.claude/scripts/tools/merge_gate.py`

Merge a finished branch into the main branch and push it.

### ticket

_noun_ · `TICKET_FILE_NAME` in `claude/.claude/scripts/lib/plan_format.py`

The work item a branch builds, from a tracker or the queue, with its ACs.

## Review loop

### review loop

_noun_ · `claude/.claude/skills/_shared/review-loop.md`; `claude/.claude/scripts/review/review_core.py`

The rounds of review and fix passes that run on a change until it is clean or a done reason stops it.

### blocker

_noun_ · `is_blocker` in `claude/.claude/scripts/lib/script_utils.py`

A finding marked as one that must be fixed before the change can count as clean.

### nit

_noun_ · `NIT` in `claude/.claude/scripts/lib/review_row_vocab.py`

A finding of the lowest level: worth noting, never required.

### finding

_noun_ · `FINDINGS_SCHEMA` in `claude/.claude/scripts/review/review_core.py`

One problem a reviewer reports at one place in the code.

Avoid: "issue" (reads as a GitHub issue)

### fix pass

_noun_ · `run_fix_step` in `claude/.claude/scripts/review/review_driver.py`

One coder edit over a round's fix findings, or over a failing check's output.

Avoid: "fix run" (a run holds several fix passes), "fix round"

### fix-removed-change

_state_ · `FIX_REMOVED_CHANGE` in `claude/.claude/scripts/review/review_core.py`

Done reason: fix passes removed the change under review.

### hand-back

_noun_ · `SubagentHandback` tool call; `claude/.claude/scripts/lib/loop_transcript.py`

The report a subagent returns to the session that dispatched it.

### round budget

_noun_ · `DEFAULT_MAX_ROUNDS` in `claude/.claude/scripts/review/review_core.py`

The number of review rounds a loop runs before it stops with `max_rounds_reached`.

Avoid: "round cap"

### setup-fault

_state_ · `CHECK_SETUP_FAULT` in `claude/.claude/scripts/review/review_core.py`

Done reason: the check could not run on this machine.

## Asks and rulings

### accepted

_state_ · `ACCEPTED` in `claude/.claude/scripts/lib/ask_outcome_words.py`

Ask outcome: the ruler took the ask.

Avoid: "approved", "yes" (not outcome words the ruling command takes)

### applied

_state_ · `APPLIED` in `claude/.claude/scripts/lib/ask_outcome_words.py`

Ask outcome: accepted, and the change is already made.

### protected file

_noun_ · `HARNESS_PROTECTED_FILES` in `claude/.claude/scripts/review/harness_call.py`

A file a coder edits only after the user's own ruling, such as a CLAUDE.md or `settings.json`. The scripts CLAUDE.md is the exception: the orchestrating session rules on it.

Avoid: "approval-only file"

### ask

_noun_ · `ASK` in `claude/.claude/scripts/review/review_core.py`

Anything the user or a session rules on: a finding that waits for a ruling before any change is made, or a point put to the user.

Avoid: "question" (a coder report's open question is a different thing)

### open question

_noun_ · `OPEN_QUESTIONS_LINE` in `claude/.claude/scripts/code/coder_report.py`

A question a coder's report leaves open on its `OPEN QUESTIONS:` line.

### decision log

_noun_ · `claude/.claude/scripts/lib/signoff_lines.py`

The plan's record of rulings and sign-offs (eng-spec's `03-decisions.md`); `signoff_lines.py` is its one reader.

Avoid: "decision ledger"

### held

_state_ · `HELD` in `claude/.claude/scripts/lib/ask_outcome_words.py`

Ask outcome: not ruled yet; it waits for the user. Only an ask outcome is held.

Avoid: "parked" (not an outcome word)

### pending

_state_ · `pending sign-off` in `claude/.claude/skills/code/SKILL.md`

Waiting for a ruling, outside an ask outcome: a pending file, a pending plan impact, a pending sign-off.

Avoid: "held" (only an ask outcome is held)

### deferred

_state_ · the phase-end list in `claude/.claude/skills/code/SKILL.md`

Work moved to the phase's end instead of done now.

### rejected

_state_ · `REJECTED` in `claude/.claude/scripts/lib/ask_outcome_words.py`

Ask outcome: the ruler declined the ask.

### relayed ruling

_event_ · `RELAYED_BY_FLAG` in `claude/.claude/scripts/lib/ask_outcome_words.py`

A user ruling given in one session and recorded by another, with the relaying session's name and the time of the user's turn, never the user's words.

### ruling

_noun_ · `VALID_RULINGS` in `claude/.claude/scripts/review/review_core.py`

The recorded verdict on an ask: accept or reject.

Avoid: "decision" (the decision log keeps its name)

### sign-off

_noun_ · `RULED_BY` in `claude/.claude/scripts/lib/signoff_lines.py`

A decision log line that says who ruled and when. Identifiers keep `signoff`.

### standing ruling

_noun_ · `STANDING_RULING_FORM` in `claude/.claude/scripts/lib/standing_rulings.py`

A ruling, by the user or the orchestrating session, that covers every later reword of an AC (`covers: rewords`) or every owner-line edit (`covers: owner-lines`).

### user-only ask

_noun_ · `USER_ONLY_KEY` in `claude/.claude/scripts/lib/ask_outcome_words.py`

An ask that only the user can accept; a session may reject one that asks for a wanted change to a protected file.

## Plans and phases

### AC

_noun_ · `ID_LINE` in `claude/.claude/scripts/lib/plan_criteria.py`

One numbered acceptance item of a ticket; criteria names the file that lists them.

Avoid: "criterion"

### coder packet

_noun_ · `claude/.claude/scripts/code/coder_packet.py`

The block /code puts in the coder brief for one plan phase.

Avoid: "brief" for the coder's prompt (a brief starts a lane)

### phase

_noun_ · `claude/.claude/scripts/lib/plan_format.py`

One numbered step of a plan, built by one coder pass and checked by one review.

Avoid: "plan step"

### plan drift

_noun_ · `plan-drift` class in `claude/.claude/scripts/lib/review_row_vocab.py`

Code that no longer matches what its plan says.

### plan impact

_noun_ · `PlanImpact` in `claude/.claude/scripts/lib/plan_impact.py`

A coder finding whose fix changes the plan.

Avoid: "plan change" (not the status or key name)

### plan folder

_noun_ · `PlanFolder` in `claude/.claude/scripts/lib/plan_criteria.py`

The folder that holds a plan file (or will), and optionally its ticket and `acceptance-criteria.md`.

## Checks and tree identity

### gate

_noun_ · `claude/.claude/scripts/gates/`; `claude/.claude/scripts/code/coder_gate.py`

A deterministic check that can block a step, such as a hook gate or the coder gate. A reviewer agent is never a gate.

### block

_verb_ · `permissionDecision` in a hook's output

What a gate does when it stops a call.

Avoid: "refuse", "deny" (for a hook stopping a call)

### full check

_noun_ · `claude/.claude/scripts/review/full_check.py`

The repo's whole quality check, run once per phase by the review loop under a time limit; with `--base`, only the parts the change touches.

Avoid: "full suite run", "full suite" (a check-only repo runs no suite)

### full-check receipt

_noun_ · `receipt_problem` in `claude/.claude/scripts/lib/full_check_receipt.py`

The record that a full check ran on one tree; a gate accepts it only when its result verified the tree. "Receipt" alone means this record.

### review credit

_noun_ · `write_credit` in `claude/.claude/scripts/lib/review_credit.py`

The record a clean review writes for the reviewed tree.

### reviewed tree

_noun_ · `claude/.claude/scripts/lib/reviewed_tree.py`

The tree a clean review covered, so a push of that same tree passes.

Avoid: "receipt" (the review credit records the reviewed tree)

### tree fingerprint

_noun_ · `tree_fingerprint` in `claude/.claude/scripts/lib/reviewed_tree.py`

The identity of a tree's content against its base; the work tree uses `work_tree_fingerprint`.

## Forks, gates and stores

### code-fork

_noun_ · `FORK_AGENT_TYPE` in `claude/.claude/scripts/lib/agent_names.py`

The forked agent that runs the `/code`, `/review` and `/fix` steps.

Avoid: "fork" alone (also a herdr worktree fork), "code fork"

### run folder

_noun_ · `PHASE_DIR_NAME` in `claude/.claude/scripts/code/code_wait.py`

The folder where a code-fork keeps its state and stop files.

### turn-end state

_noun_ · `TurnEndState` in `claude/.claude/scripts/lib/turn_end_state.py`

What a session's transcript says when a turn ends: the newest typed prompt, whether the turn messaged a peer session or started a herdr lane, the open background work, its Bash commands and its tail. Every Stop check reads it once.

### stop file

_noun_ · `STOP_FILES` in `claude/.claude/scripts/lib/stop_file_names.py`

The file a code-fork writes when it stops: `stop.md` from /code, `review-stop.md` from /fix.

## Dotfiles

### direct-edit repo

_adjective_ · `CLAUDE.md`, section "Working with This Repo"

A repo where the session edits files itself instead of dispatching a coder.

### owner line

_noun_ · `OWNER_LINE` in `claude/.claude/scripts/lib/owner_lines.py`

A bullet under `## Owners` in the scripts CLAUDE.md that names the module owning a fact.

### template

_noun_ · `CLAUDE.md`, section "Stow Packages"

A stowed herdr or starship file that `theme-mode` turns into the real machine-local file.

Avoid: "config" alone (the generated file is the config)

## Architecture and direction

### accretion

_noun_ · `churn_summary` in `claude/.claude/scripts/lib/fix_churn.py`; reviewer tag `[accretion]`

Growth that adds code, rules, flags or parallel paths without removing or unifying existing ones, raising complexity per unit of behavior. A plan's Reuse Map search and a file's fix-commit churn are its checks.

Avoid: "entropy", "drift" (plan drift is plan-to-code divergence), "slop"

### collapse pass

_noun_ · `/refactor simplify`; `gate_line` in `claude/.claude/scripts/code/concentration.py`; reviewer tag `[collapse]`

A discrete reset on a heavily patched or bloated surface that replaces accumulated patches or overlapping modules with one simpler abstraction and deletes the old ones. `/refactor simplify` is the command name only.

Avoid: "garbage collection", "simplify pass", "simplification"

### convergence

_noun_ · `TAO.md` principle 3 ("Convergent iteration, not accretive patching") in agent-evals

Ongoing work that moves a codebase or toolkit toward a simpler, minimal shape aligned with its spec and invariants rather than adding special cases. Convergence is the ongoing direction; a collapse pass is the discrete reset.
