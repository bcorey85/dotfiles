# Glossary

One concept, one word. Use the canonical term; never a name it lists under Avoid.

## Review loop

### blocker

_noun_ · `is_blocker` in `claude/.claude/scripts/lib/script_utils.py`

A finding marked as one that must be fixed before the change can count as clean.

### finding

_noun_ · `FINDINGS_SCHEMA` in `claude/.claude/scripts/review/review_core.py`

One problem a reviewer reports at one place in the code.

Avoid: "issue" (reads as a GitHub issue)

### fix pass

_noun_ · `run_fix_step` in `claude/.claude/scripts/review/review_driver.py`

One coder edit over a round's findings.

Avoid: "fix run" (a run holds several fix passes)

### fix-removed-change

_state_ · `FIX_REMOVED_CHANGE` in `claude/.claude/scripts/review/review_core.py`

Done reason: fix passes removed the change under review.

### round budget

_noun_ · `DEFAULT_MAX_ROUNDS` in `claude/.claude/scripts/review/review_core.py`

The number of review rounds a loop runs before it stops with `max_rounds_reached`.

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

_noun_ · `HARNESS_PROTECTED_FILES` in `claude/.claude/scripts/review/review_driver.py`

A file a coder edits only after the user's own ruling, such as a CLAUDE.md or `settings.json`.

### ask

_noun_ · `ASK` in `claude/.claude/scripts/review/review_core.py`

A finding that waits for a ruling before any change is made.

Avoid: "question" (also a coder report's open question)

### decision log

_noun_ · `claude/.claude/scripts/lib/signoff_lines.py`

The one place a plan records rulings and sign-offs.

### held

_state_ · `HELD` in `claude/.claude/scripts/lib/ask_outcome_words.py`

Ask outcome: not ruled yet; it waits for the user.

Avoid: "parked" (not an outcome word)

### rejected

_state_ · `REJECTED` in `claude/.claude/scripts/lib/ask_outcome_words.py`

Ask outcome: the ruler declined the ask.

### relayed ruling

_event_ · `RELAYED_BY_FLAG` in `claude/.claude/scripts/lib/ask_outcome_words.py`

A user ruling given in one session and recorded by another, with the relaying session's name and the time of the user's turn, never the user's words.

### ruling

_noun_ · `VALID_DECISIONS` in `claude/.claude/scripts/review/review_core.py`

The recorded verdict on an ask: accept or reject.

Avoid: "decision" (a decision is a design choice in eng-spec)

### sign-off

_noun_ · `RULED_BY` in `claude/.claude/scripts/lib/signoff_lines.py`

A decision-log line that says who ruled and when.

### standing ruling

_noun_ · `STANDING_RULING_FORM` in `claude/.claude/scripts/lib/standing_rulings.py`

A ruling, by the user or the orchestrating session, that covers every later reword of an AC (`covers: rewords`) or every owner-line edit (`covers: owner-lines`).

### user-only ask

_noun_ · `USER_ONLY_KEY` in `claude/.claude/scripts/lib/ask_outcome_words.py`

An ask that only the user can accept; a session may reject one that asks for a wanted change to an approval-only file.

## Plans and phases

### AC

_noun_ · `ID_LINE` in `claude/.claude/scripts/lib/plan_criteria.py`

One numbered acceptance criterion of a ticket.

Avoid: "criterion" for one item (criteria names the file)

### coder packet

_noun_ · `claude/.claude/scripts/code/coder_packet.py`

The prompt built for one plan phase and handed to the coder.

Avoid: "brief" (a brief starts a lane session)

### phase

_noun_ · `claude/.claude/scripts/lib/plan_format.py`

One numbered step of a plan, built by one coder pass and checked by one review.

### plan impact

_noun_ · `PlanImpact` in `claude/.claude/scripts/lib/plan_impact.py`

A coder finding whose fix changes the plan.

Avoid: "plan change" (not the status or key name)

### plan folder

_noun_ · `PlanFolder` in `claude/.claude/scripts/lib/plan_criteria.py`

The folder that holds a plan file (or will), and optionally its ticket and `acceptance-criteria.md`.

## Checks and tree identity

### full check

_noun_ · `claude/.claude/scripts/review/full_check.py`

The repo's whole quality check, run on the final tree.

Avoid: "full suite run" (a check-only repo runs no suite)

### full-check receipt

_noun_ · `receipt_problem` in `claude/.claude/scripts/lib/full_check_receipt.py`

The record that a full check passed on one tree.

### reviewed tree

_noun_ · `write_credit` in `claude/.claude/scripts/lib/review_credit.py`

The tree a clean review covered, so a push of that same tree passes.

### tree fingerprint

_noun_ · `tree_fingerprint` in `claude/.claude/scripts/lib/reviewed_tree.py`

The one identity of a work tree's content.

## Forks, gates and stores

### code-fork

_noun_ · `FORK_AGENT_TYPE` in `claude/.claude/scripts/lib/agent_names.py`

The forked agent that runs the `/code` and `/fix` steps.

Avoid: "fork" alone (also a herdr worktree fork)

### ledger

_noun_ · `claude/.claude/scripts/telemetry/ledger-write`

The optional store of past session and metric rows.

### run folder

_noun_ · `PHASE_DIR_NAME` in `claude/.claude/scripts/code/code_wait.py`

The folder where a code-fork keeps its state and stop files.

### turn-end state

_noun_ · `TurnEndState` in `claude/.claude/scripts/lib/turn_end_state.py`

What a session's transcript says when a turn ends: the newest typed prompt, whether the turn messaged a peer session or started a herdr lane, the open background work, its Bash commands and its tail. Every Stop check reads it once.

### stop file

_noun_ · `STOP_FILES` in `claude/.claude/scripts/lib/stop_file_names.py`

The file a code-fork writes when it stops.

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

### Accretion

_noun_ · `churn_summary` in `claude/.claude/scripts/lib/fix_churn.py`; reviewer tag `[accretion]`

Growth that adds code, rules, flags or parallel paths without removing or unifying existing ones, raising complexity per unit of behavior. A plan's Reuse Map search and a file's fix-commit churn are its checks.

Avoid: "entropy", "drift" (also means plan-to-code divergence), "slop"

### Collapse pass

_noun_ · `/refactor simplify`; `gate_line` in `claude/.claude/scripts/code/concentration.py`; reviewer tag `[collapse]`

A discrete reset on a heavily patched or bloated surface that replaces accumulated patches or overlapping modules with one simpler abstraction and deletes the old ones.

Avoid: "garbage collection", "simplify pass" (use the command name `/refactor simplify` or "collapse pass")

### Convergence

_noun_ · `TAO.md` § Principles in agent-evals

Ongoing work that moves a codebase or toolkit toward a simpler, minimal shape aligned with its spec and invariants rather than adding special cases: reuse before creating.

## Open naming questions

1. **Orchestrating session** (49) vs **orchestrator** (108). Same role. `orchestrating session` is the global CLAUDE.md word; `orchestrator` has more uses.
2. **Lane** (399) vs **worker** (126) for the session that runs in its own worktree. `lane` is also a `--lane` option of a review run, so it is overloaded.
3. **AC** vs **criterion** (423) vs **criteria** (1184). AC names one item, criteria the file; whether `criterion` stays as prose is open.
4. **Dispatch** (160) vs **launch** (17) vs **spawn** (2) for starting a subagent.
5. **Block** (129) vs **refuse** (12) vs **deny** (1) for a hook stopping a call.
6. **Deferred**: a packet status, a plan impact deferred to phase end, and the deferred push check.
7. **Held**: an ask outcome, a held file and a held plan impact.
8. **Receipt**: full-check receipt vs closure receipt vs verify and test-audit receipts.
9. **Gate**: a hook gate, the coder gate, and a reviewer agent named as a gate.
10. **Report** for a coder's reply vs **packet** for the loop's return vs **coder packet** for the coder's prompt.
