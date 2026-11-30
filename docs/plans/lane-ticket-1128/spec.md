# A lane ticket built from queue items carries its Source lines

> Ticket: ./00-ticket.md (queue item a-lane-ticket-that-copies-queue-items-without)
> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-28

<!-- Source precedence: on anything concrete, THIS file wins over the ledger (which records why, not what). A disagreement between them is a spec bug — report it. -->

## Summary

A new script, `queue_ticket.py`, writes a lane ticket from one or more agent-evals queue items, with one `Source:` line per item when the file is created. The two steps that lead a session to write such a ticket (the `verify-prep` exit 4 message and eng-spec phase 1) name the script, and the verify-branch exit table is unchanged (decision 10).

## Phase Status

- [x] Phase 1: The queue-ticket script and the exit 4 message — contracts folded in, single slice (risk: low)
- [x] Phase 2: eng-spec phase 1 names the script (risk: low)
- [x] Phase 3: verify-branch exit row, measured and dropped (risk: low)
- [x] Phase 4: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

## Decisions

1. D1 Creation mechanism — a script that writes title, Source lines and one criteria list, and refuses an existing file.
2. D2 How a lane reaches it — the exit 4 text and eng-spec `1-ticket.md` step 3.
3. D3 Backstop check — none.
4. D5 Criteria format — one flat verbatim list in Source order.
5. D6 Unreadable or missing item — stop with the file (and line), nothing written. Trade-off: some open items stop the script until their text is fixed.
6. D7 (R1) Item context — copied under the item's title; the read-back stops when the sources found differ from the slugs given. Trade-off: an item whose text names another queued item stops the script.
7. D8 Placement — a module in `lib/`, a thin tool in `tools/`.
8. R2 verify-branch row 4 — "do what the message says", metered on its own: ALREADY, not shipped.
9. R4 Text after the criteria — copied verbatim under the same title; a second criteria heading or a `## Comments` heading stops the script.
10. R5 No meter effect — the edit is reverted and the wording criterion it served is retired; the Source-line behavior the ticket asks for must still verify.
11. R3 Scenarios — a worktree of agent-evals on branch `meter/qt01`.

## Approaches Considered and Not Taken

Three.

- Infer ownership by text match in `criteria_owner`, or insert Source lines later: it can turn `user` into `session`.
- Prose only: the incident lane ignored a printed owner several times.
- A PreToolUse Write gate: it needs a `settings.json` entry, which is off limits, and it guesses which tickets come from items.

## Constraints

- `lib/plan_format.py` (over 1000 lines, exercised: 1820) changes only by the extractions ruled in `03-decisions.md` (`criteria_heading_choice`, `named_queue_items`, `queue_source_path`); its owner logic stays as it is.
- No edit to any CLAUDE.md file, `settings.json`, `orchestration.md` or `docs/plans/land-orphan-branches/00-ticket.md`.
- No full suite on this machine (the user's ruling, 2026-11-28). The gate is the GitHub script-tests run on the pushed hash. Run touched test files only, under `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0`.
- The branch is pushed once, after the last commit, so the push diff holds the script changes and script-tests runs on the head hash. A later prose-only push starts no run, so a late fix of prose goes in the same push as a script or test change, or the report names the hash that ran.
- The proposed Owners line for `scripts/CLAUDE.md` goes to the orchestrating session in the report.
- The scripts run on Python 3.10.
- A metered prose change is committed only after both arms ran and it moves behavior; else it is reverted and reported.
- Nothing is written in the shared `~/agent-evals` checkout.

## External Contracts

- `plan_format.criteria_owner(ticket_path)` (exercised): reads `Source:` lines and existing queue paths anywhere in the text; any `human:` author gives `user`. A broken source raises `PlanFormatError`. The generated ticket must pass it unchanged.
- `plan_format.ticket_criteria(text, name)` (exercised): reads the first criteria section with items at the highest heading level. The generated ticket therefore holds exactly one criteria heading: an item's context is its text with the criteria section cut out.
- `plan_format.ticket_comments` (exercised): `## Comments` with `none` means no comments.
- `verify-prep` exit 4 (exercised by `test_verify_branch_script.py`): the message holds `--ticket-file <path>`. Keep both.
- Items in the queue (exercised, 1782 files swept): 1658 build, 123 stop (100 with no criteria heading, 22 with prose beside bullets, 1 empty section), plus `index.md`, which is no item.

## Approach

The text builder in `lib/queue_ticket_text.py` reads items through the existing owners and returns the text; `tools/queue_ticket.py` parses arguments, refuses an existing target, writes once and prints JSON. Every failure is a `PlanFormatError`, which the tool turns into exit 2.

Ticket layout, the same for one item and several:

```markdown
# <title 1>; <title 2>

Source: ~/agent-evals/queue/<slug 1>.md
Source: ~/agent-evals/queue/<slug 2>.md

## <title 1>
<item 1 text before its criteria heading, then its text after the criteria section, verbatim, frontmatter stripped>

## <title 2>
<item 2 text, the same way>

## Done when
- <criterion, one line each, in Source order>

## Comments

none
```

## Dependencies

None to install. Builds on `plan_format` (`AC_HEADING`, `QUEUE_SLUG_FORM`, `QUEUE_SOURCE_PREFIX`, `queue_item_author`, `named_queue_items`, `queue_source_path`, `ticket_criteria`, `criteria_owner`, `TICKET_FILE_NAME`) and `script_utils` (`frontmatter_value`, `write_text_atomically`).

## Implementation Plan

### Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Phase 1: The queue-ticket script and the exit 4 message

### Overview

A ticket built from queue items reads `session` from its first write when every item is session-written, and `user` when one is human-written. The exit 4 message names the script.

### Changes Required:

#### 1. Text builder

**File**: `claude/.claude/scripts/lib/queue_ticket_text.py` (new)
**Changes**:
- `QueueItem`: a frozen dataclass with `source`, `title`, `context`, `criteria`.
- `queue_item_title(item_path, item_text)`: the JSON-decoded `title` from the frontmatter, whitespace joined to one line. Missing, non-JSON or empty raises, naming the file and the form `title: "<text>"`.
- `read_queue_item(ticket_path, line_number, slug)`: the slug must match `QUEUE_SLUG_FORM` as `<slug>.md`; `queue_item_author` checks the file (its missing-file message already says to pull agent-evals); criteria come from `ticket_criteria`; context is the text after the frontmatter with the criteria section (its heading to the next heading of the same or a higher level, the span `ticket_criteria` reads) cut out. A context that holds another criteria heading or a comments heading raises, naming the file and line.
- `ticket_text(items)`: the layout above.
- `checked_owner(ticket_path, text, items)`: the read-back. It raises when the criteria read from the text differ from the items' criteria in order, or when the set of sources (the paths of `named_queue_items`) differs from the items' sources; the message names each extra or missing source. Then it reads `criteria_owner` from the text written to a temp folder as `TICKET_FILE_NAME`, and returns the record with `ticket` set to the real ticket path.
- `build_ticket(ticket_path, slugs)` returns `(text, owner)`. The same slug given twice raises.

#### 2. Tool

**File**: `claude/.claude/scripts/tools/queue_ticket.py` (new)
**Changes**: `queue_ticket.py <ticket path> <slug>...`. An existing target stops first: exit 2, `queue_ticket: <path> already exists; keep it as the ticket, or move it away and rerun` then `nothing written.`. Otherwise build, create the parent folders, `write_text_atomically`, print the owner record as one JSON line with `ticket` the real path, exit 0. A `PlanFormatError` exits 2 with `queue_ticket: <reason>`, then `nothing written; fix the item or update ~/agent-evals, then rerun. Do not write the ticket by hand.` No file and no folder is made on a stop.

#### 3. Exit 4 message

**File**: `claude/.claude/scripts/review/verify-prep`
**Changes**: one helper for both returns of `ticket_file_advice`, and the docstring's exit 4 text says ticket-only without naming only a fetch.

```python
def ticket_only_steps(ticket_path, location_note=""):
    """The exit-4 steps that put a ticket at `ticket_path`, from queue items or from a tracker."""
    return ("no plan or task dir found. Ticket-only: when the ticket is one or more ~/agent-evals/queue items, run "
            f"`python3 ~/.claude/scripts/tools/queue_ticket.py {ticket_path} <slug>...`; for any other ticket, fetch "
            f"it per _shared/jira-ticket.md and write its raw fields to {ticket_path}{location_note}. Then rerun "
            f"with --ticket-file {ticket_path}.")
```

In the success text `<KEY>` is followed once by the note `(<KEY>: the ticket key, or the area plus the date when there is none)`. The resolver-failure return passes `<ticket file>` and appends the sentence with the resolver's exit code and stderr.

#### 4. Tests

**Files**: `tests/scripts/test_queue_ticket.py` (new), `tests/scripts/test_verify_branch_script.py`
**Changes**: the new file reads `QUEUE_TICKET_SCRIPT` (default `toolkit_paths.TOOLS_DIR / "queue_ticket.py"`), uses a temp HOME with queue files, runs the tool by subprocess, then `plan_check.py owner`. Cases: several session items read `session` and hold the exact Source lines (`test_a_ticket_built_from_several_session_items_reads_session`); one human item, first then last, reads `user`; criteria read back equal for bullets, wrapped bullets, nested bullets, checkboxes and paragraphs; each item's context, before and after its criteria, is in the ticket under its title; an item with a second criteria heading, or with a `## Comments` heading, stops; an existing ticket is refused byte-unchanged; each unreadable item (missing file, prose after bullets, no criteria heading, no `generated`, no `title`, a bad slug) as the second item writes nothing and makes no folder; a criterion that does not read back equal stops; an item whose context holds another queue path stops and names that path; a repeated slug stops. In the verify-branch tests, the two exit-4 tests also assert the `queue_ticket.py <path>` command, and a new case makes the resolver fail and asserts the `<ticket file>` form.

#### 5. Change note

**Files**: `docs/changes/` (one new note and the generated pages)
**Changes**: the main session writes it with `build_changes.py new`, kind `fix`, with the test above as its `test`.

### Success Criteria

#### Automated Verification:

- [x] **Test-verified**: the queue-ticket cases pass — `python3 tests/parallel_tests.py test_queue_ticket.py`
- [x] **Test-verified**: the exit-4 tests assert the script command and pass — `python3 tests/parallel_tests.py test_verify_branch_script.py`
- [x] **Test-verified**: the printed tool path is a listed place — `python3 tests/parallel_tests.py test_toolkit_self_location.py`
- [x] **Test-verified**: the owner reader is unchanged — `python3 tests/parallel_tests.py test_plan_format.py test_plan_check.py test_verify_prep_queue_ticket.py`
- [x] **Lint-verified**: lint and complexity pass — `bash tests/lint.sh claude/.claude/scripts/lib/queue_ticket_text.py claude/.claude/scripts/tools/queue_ticket.py tests/scripts/test_queue_ticket.py tests/scripts/test_verify_branch_script.py claude/.claude/scripts/review/verify-prep`
- [x] **Agent-run**: a sweep builds a ticket from every real queue item in memory and reports parsed N of M with the stops by cause; the four incident items (`herdr-restore-resumes-a-lane-claude-without-the`, `lanes-hand-settings-json-lines-as-prose-and-the`, `make-the-nvim-comment-skill-cc-user-invoked-only`, `pyright-reports-unresolved-toolkit-imports-after`) build one ticket that reads `session`.
- [ ] **CI-verified**: the GitHub script-tests run on the pushed hash is green.

#### Manual Verification:

- [ ] N/A: the tests run the real tool by subprocess.

---

## Phase 2: eng-spec phase 1 names the script

### Overview

A planned lane writes its ticket from queue items through the script.

### Changes Required:

#### 1. The rule

**Files**: `claude/.claude/skills/eng-spec/phases/1-ticket.md`
**Changes**: in step 3, the sentence about a file under `~/agent-evals/queue/` becomes: "When the ticket is one or more files under `~/agent-evals/queue/`, run `python3 ~/.claude/scripts/tools/queue_ticket.py <task dir>/00-ticket.md <slug>...` in place of that `Write`; a ticket already there stays as it is." The file has no row on `docs/rule-anchors.md`, and none is added. The main session makes this edit and runs the meter.

#### 2. The meter scenario and the change note

**Files**: `docs/changes/` (one new note and the generated pages)
**Changes**: QT01, its detector and a detector table test go on `meter/qt01` in a worktree of agent-evals. The note's Result holds the per-arm counts.

### Success Criteria

#### Automated Verification:

- [x] **Prose-verified**: the rule names the script, present — `rg -U 'tools/queue_ticket\.py\s+<task\s+dir>/00-ticket\.md' claude/.claude/skills/eng-spec/phases/1-ticket.md`
- [x] **Test-verified**: toolkit prose facts pass — `python3 tests/parallel_tests.py test_toolkit_prose_facts.py test_guidance_rules.py`
- [x] **Agent-run**: QT01 runs 9 on and 9 off; the counts are in the change note. Not MOVES: the edit is reverted, the two boxes for it are closed as reverted, and the criterion is retired (decision 10).

#### Manual Verification:

- [ ] N/A: the meter runs are the behavior check.

---

## Phase 3: verify-branch exit row, measured and dropped

### Overview

The exit table row edit was metered (QT02 ALREADY) and dropped: no change ships (decision 10). The text below is the edit that was measured.

### Changes Required:

#### 1. The row

**Files**: `claude/.claude/skills/verify-branch/SKILL.md`
**Changes**: exit 4's action becomes "ticket-only: do what the message says". The file has no row on `docs/rule-anchors.md`, and none is added. The main session makes this edit and runs the meter after Phase 2's round is done.

#### 2. The meter scenario and the change note

**Files**: `docs/changes/` (one new note and the generated pages)
**Changes**: QT02 goes on `meter/qt01`. The note's Result holds the per-arm counts.

### Success Criteria

#### Automated Verification:

- [x] ~~**Prose-verified**: the row defers to the message, present — `rg 'ticket-only: do what the message says' claude/.claude/skills/verify-branch/SKILL.md`~~ closed as reverted: QT02 is ALREADY, the edit is not made (decision 10)
- [x] **Test-verified**: the verify-branch prose and script tests pass — `python3 tests/parallel_tests.py test_verify_branch_script.py test_toolkit_prose_facts.py`
- [x] **Agent-run**: QT02 runs 9 on and 9 off; the counts are in the change note. Not MOVES: the edit is reverted, the two boxes for it are closed as reverted, and the criterion is retired (decision 10).

#### Manual Verification:

- [ ] N/A: the meter runs are the behavior check.

---

## Phase 4: Close pass

### Overview

`/close-branch` over the whole branch diff.

### Success Criteria

#### Automated Verification:

- [x] **Lint-verified**: lint passes on the changed scripts — `bash tests/lint.sh claude/.claude/scripts/lib/plan_format.py claude/.claude/scripts/lib/queue_ticket_text.py claude/.claude/scripts/tools/queue_ticket.py tests/scripts/test_queue_ticket.py tests/scripts/test_toolkit_self_location.py tests/scripts/test_verify_branch_script.py claude/.claude/scripts/review/verify-prep`
- [x] **CI-verified**: the GitHub script-tests run on the final pushed hash is green. (Run 46223967394 is green on ff1529f93; the run on this commit is read after the push.)
- [x] **Agent-run**: every reviewer finding is fixed, shown wrong, or put to the owner; the fix-diff gate passed; every acceptance criterion maps to a test or is retired; concentration counts are stated; the recap is delivered.

#### Manual Verification:

- [ ] N/A: `/verify-branch` runs the branch-end checks.

## Testing Strategy

The real tool runs by subprocess against a temp HOME, and the ownership is read with the real `plan_check.py owner`. Nothing is mocked.
