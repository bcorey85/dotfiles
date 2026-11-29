# Design Decisions — lane-ticket-1128

> Research: ./02-research.md
> Status: 11/11 resolved

## Queue

- [x] D1. Creation mechanism: a script, prose, or herdr-worktree — from backend-architect
- [x] D2. How a lane reaches the script: verify-prep exit 4 text, eng-spec phase 1, lane-brief — from backend-architect
- [x] D3. Backstop check for hand-written tickets (with D4, its match rule) — from backend-architect
- [x] D5. Format of the generated criteria — from backend-architect
- [x] D6. Queue items the criteria reader cannot parse, and items not in the local checkout — from backend-architect
- [x] D7 (R1). Whether the ticket copies each item's context — from backend-architect
- [x] D8. Placement of the code — from backend-architect
- [x] R2. The verify-branch exit table row — from the main session
- [x] R3. Where the rule-meter scenarios are written — from the main session
- [x] R4. Text after an item's criteria section — from plan-reviewer
- [x] R5. A meter round that shows no effect — from plan-reviewer

## Resolved

Every choice below was ruled by the session agent-evals-c3-owner on 2026-11-28. The criteria owner is `session`.

### 1. D1 Creation mechanism
- **Choice:** a script, `claude/.claude/scripts/tools/queue_ticket.py <ticket path> <slug>...`. It writes the title, one Source line per item and one criteria list, and refuses an existing file.
- **Reasoning:** the Source lines are written when the ticket is created, with no memory of a rule needed.
- **Alternatives rejected:** prose only: the incident lane ignored a printed owner several times. herdr-worktree seeding: briefs are free text, so it would parse prose and guess the items.
- **Trade-off accepted:** a ticket written by hand without the script still reads `user`, the safe side.

### 2. D2 How a lane reaches the script
- **Choice:** the `verify-prep` exit 4 text names the script for queue items, and eng-spec `1-ticket.md` step 3 names it in place of the one-file Source sentence, with rule-meter arms.
- **Reasoning:** the incident went through exit 4; every planned lane goes through eng-spec.
- **Alternatives rejected:** exit 4 text only: a planned lane still writes the lines by hand and can drop them. A lane-brief line: a second copy of the rule.
- **Trade-off accepted:** the cost of one meter round.

### 3. D3 Backstop check
- **Choice:** no check.
- **Reasoning:** a check that asks for a Source line on a person's restated criteria turns `user` into `session`, which the limits forbid.
- **Alternatives rejected:** a verify-prep stop on an equal criterion: a branch whose ticket a person typed from a session item stops, and the named fix moves ownership away from that person.
- **Trade-off accepted:** a hand-written copy without Source lines is not caught.

### 4. D5 Criteria format
- **Choice:** one flat list of the items' criteria, verbatim and unprefixed, in Source order.
- **Reasoning:** `ticket_criteria` reads one flat section, and drift checks compare exact text.
- **Alternatives rejected:** `### slug` groups: the grammar refuses them, and the incident lane lost its slugs that way. A slug prefix: it changes the contract text.
- **Trade-off accepted:** the list does not show which item a criterion came from.

### 5. D6 Items that cannot be read
- **Choice:** an item that does not parse, or is missing from the local queue, stops the script with the file (and line); nothing is written. The stop for a missing item also says to update the local agent-evals checkout.
- **Reasoning:** a guess would narrow or widen the contract, and the owner reader needs the local file anyway.
- **Alternatives rejected:** `git show` from the upstream branch: the ticket is written, then every owner read of it fails. Dropping the text after the list: an AC is lost unseen.
- **Trade-off accepted:** about 9 open items stop the script until their text is fixed.

### 6. D7 Item context (replaced by R1)
- **Choice:** copy each item's text before its criteria heading, under its title, frontmatter stripped. The read-back also stops when the set of queue sources the owner reader finds differs from the slugs given.
- **Reasoning:** the ticket holds the context a later agent needs, and the read-back keeps a queue path in a context from adding a source unseen.
- **Alternatives rejected:** titles and criteria only (the first ruling): its stated cost was false, no queue file holds a full queue path.
- **Trade-off accepted:** an item whose text names another queued item stops the script.

### 7. D8 Placement
- **Choice:** a module in `claude/.claude/scripts/lib/` builds the text, and a thin tool in `tools/` writes the file.
- **Reasoning:** `plan_format.py` is over 1000 lines and gets no new verb; the build rule is a shared fact with one owner.
- **Alternatives rejected:** a `plan_check.py` verb: it mixes writing with the write-time check.
- **Trade-off accepted:** the owner line for `scripts/CLAUDE.md` is proposed in the report, not written here.

### 8. R2 verify-branch exit table row
- **Choice:** row 4 of the verify-branch exit table says to do what the message says. It has its own meter scenario (QT02).
- **Reasoning:** the row restates the Jira-only step and would contradict the new message.
- **Alternatives rejected:** leave the row: two texts for one step.
- **Trade-off accepted:** a second meter round. One text change per round.

### 9. R3 Where the scenarios are written
- **Choice:** a worktree of agent-evals `origin/bench-base` on its own branch `meter/qt01`, holding only the scenario, detector and detector-test changes. The orchestrating session merges it.
- **Reasoning:** the shared checkout holds other sessions' work.
- **Alternatives rejected:** writing in the shared checkout.
- **Trade-off accepted:** 9 on and 9 off runs per scenario, few workers, memory and disk read before each round.

### 10. R4 Text after an item's criteria section
- **Choice:** copy it verbatim under the same title, after the text before the criteria. Stop when it holds a second criteria heading or a `## Comments` heading.
- **Reasoning:** 103 of 1658 buildable items hold such text (`## Rulings`, `## Decision log`), and some rulings narrow a Done when.
- **Alternatives rejected:** drop it: a lane loses rulings it gets today. Stop on any such text: 103 items stop.
- **Trade-off accepted:** items with two criteria sections stop.

### 11. R5 A meter round that shows no effect
- **Choice:** ruled by agent-evals-c3-owner on 2026-11-29 (owner check prints session): AC12 is retired when QT01 is not MOVES, AC13 when QT02 is not MOVES, each edit reverted. Condition: AC1 and AC2 still verify as done without the reverted edit; when AC1 does not, report it failing and stop. AC15 is then reported with the measured counts, not as done.
- **Reasoning:** an unmeasured wording is not shipped.
- **Alternatives rejected:** keep the wording without effect.
- **Trade-off accepted:** a planned lane then learns of the script only from the exit 4 message.

## Direction & Constraints

- Owner logic in `lib/plan_format.py` stays as it is. One human item keeps `user`. A missing or false Source line never turns `user` into `session` (orchestrating session's brief, 2026-11-28).
- No edit to any CLAUDE.md, `settings.json`, `orchestration.md` or `docs/plans/land-orphan-branches/00-ticket.md`.
- Corrected premise: no script step writes a lane ticket. The incident ticket was a hand Write after `verify-prep` exit 4; eng-spec never ran. The exit 4 text names only a Jira fetch.
- Corrected premise: "several session items read `session`, one human item keeps `user`" already holds in the owner reader. The missing part is a ticket built from items.
- Out of scope, queued by the orchestrator: `ticket_criteria` reads only the first criteria section of a ticket with several.
- A scenario names no lane worktree path.
- No full suite on this machine: the user's ruling of 2026-11-28. The test gate is the GitHub script-tests run on the pushed hash.
- Ruled by session agent-evals-c3-owner, 2026-11-29: the ban on editing `lib/plan_format.py` is lifted for extracting the heading choice of `ticket_criteria` into `criteria_heading_choice`, for `criteria_span` to share, only.
- Ruled by session agent-evals-c3-owner, 2026-11-29: the two cap-reached review findings of Phase 1 are fixed (check_criteria test restored with `- [ ] [x] foo`; title check uses `plan_format.AC_HEADING_LOOSE`), and standing for this lane: a capped review that leaves findings with no ask, where the run's own call is to fix them, is fixed and logged without another ruling.
- Ruled by session agent-evals-c3-owner, 2026-11-29: AC13 is retired under decision 10. QT02 is ALREADY (on 9/9, off 9/9); QT02B, the old row against the new message, is on 9/9, off 9/9, so AC1 and AC2 hold without the row edit. AC12 stays: QT01 is MOVES (on 9/9, off 0/9). AC15 is reported with these counts, not as done. The counts of both scenarios are in the one change note of Phase 2.
- Ruled by session agent-evals-c3-owner, 2026-11-28 (owner check prints session): the `lib/plan_format.py` ban is also lifted for extracting `named_queue_items` and `queue_source_path` from `criteria_owner`, no behavior change; the existing owner tests pass unedited.
- Ruled by session agent-evals-c3-owner, 2026-11-28 (owner check prints session): AC15 gains "reported with the QT01, QT02 and QT02B counts, not as done", and spec.md follows the rulings.
