# Toolkit improvement loop

How the Claude Code toolkit in `claude/.claude/` gets better. The [toolkit README](../claude/.claude/README.md) covers
the workflow loop: a ticket goes in and a PR comes out. This page covers the loop around it: evidence about the toolkit
goes in, and a toolkit change, or a cut, comes out. It is a small software factory whose product is the toolkit.

## Two repos

| Repo                    | Holds                                                                                      |
| ----------------------- | ------------------------------------------------------------------------------------------ |
| `dotfiles`              | The toolkit, its tests, and one change note per behavior change (`docs/changes/notes/`)    |
| `agent-evals` (private) | The queue, benches, findings, research notes, work-log data, and the scripts that run them |

Evidence stays in `agent-evals`. A skill, agent or rule file gets only the rule, with no bench name or rate in it.
Commands below that start with `bin/` run from `~/agent-evals`.

## The loop

```
signals ──→ triage ──→ queue ──→ proof ──→ lane ──→ land ──→ measure
   ↑                                                          │
   └───────────── keep, revert, or cut ───────────────────────┘
```

### 1. Signals: what could be better

| Signal           | Comes from                                                                                            |
| ---------------- | ----------------------------------------------------------------------------------------------------- |
| Work logs        | Telemetry from real ticket work, pulled with `bin/work-intake.sh` and read in `INTAKE.md` order       |
| Escapes          | `/escape` and the gates log each defect that got past a gate, with a guard and a miss reason          |
| Session reads    | `/hillclimb` reads one session (or an orchestrator and its lanes) and prices each candidate it queues |
| Defects          | A session that hits a toolkit bug reports it                                                          |
| Outside research | A weekly scan: `bin/text_scout.py` and `bin/video_scout.py`, then one note in `docs/research/`        |
| Cuts             | `/prune` finds parts that cost more than they return, and scripts that keep needing fixes             |

Work logs are the primary evidence. Sessions that work on the toolkit itself are left out of every count, and bench
runs never size a problem.

### 2. Triage: is it worth doing

- `bin/gh_queue.py prior "<idea>"` runs first. An idea that shipped, settled or was dropped is not new.
- A defect report is fixed now (it loses work, writes a wrong record, or lets a defect ship unseen), batched with the
  next change to that file, or skipped with one line.
- Every addition names what it lets the toolkit delete, or says "nothing".
- A cut needs a work-log count of the part's use.

### 3. Queue: what runs next

Each item is a GitHub Issue in `bcorey85/agent-evals`. `bin/gh_queue.py next` prints the open hotfixes and the next
item, and `claim` marks it in progress, so two sessions never take the same one. The order of work:

1. Hotfixes
2. The weekly research scan, when the last one is over 7 days old
3. Toolkit bugs
4. Benches that can start
5. Mining the logs for new benches
6. Research on skills, agents, hooks and harness design

### 4. Proof: does it work

The kind of change sets the proof it needs:

| Kind           | What it changes                               | Proof                                                                                           |
| -------------- | --------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| `fix`          | A script or hook bug                          | A test that fails before and passes after                                                       |
| `user-rule`    | Text the user asked for                       | The ask and its date                                                                            |
| `structured`   | Agent behavior with a checkable answer        | A bench finding with at least 8 runs per arm                                                    |
| `open`         | Agent behavior on planning or design judgment | A bench finding with at least 32 runs per arm                                                   |
| `step-removal` | Agent steps a script now runs                 | A bench finding with at least 1 run per arm: steps removed per unit and a parity check; a watch |

- **A script comes before a rule.** When a script can see the defect, build the check.
- **A rule goes through the rule meter**, `user-rule` included: the same task with the rule on and off
  (`/rule-meter`). A rule picked to fix a defect group stays only if it wins by at least 33 points.
- **A bench changes one thing.** It names its basis (a work-log count or an outside idea), smokes one run per arm, and
  seals its registration before the real runs. A sealed file only gets dated deviations.
- **A graded round gets a finding file the same day.** A finding of EDIT, REMOVE or REPLACE also names a second leg: a
  second fixture, an edit watch, or the user's sign-off.

### 5. Lane: build it

The orchestrating session starts one headless lane per change: `herdr-worktree` opens a worktree and a session on a
written brief. The lane runs the workflow loop on the toolkit (`/eng-spec`, `/code`, `/close-branch`), commits and
pushes its branch, and reports only to the orchestrator. The orchestrator rules on the lane's questions and passes on
only the ones that are the user's.

Every behavior change carries a change note (`bin/build_changes.py new "<title>" --by <actor> --origin <source> --body -`, which validates, writes and rebuilds in one call). The dotfiles pre-commit hook refuses a
toolkit commit without one. An edit to an anchored prompt file also updates its row in
[rule-anchors.md](rule-anchors.md).

### 6. Land: ship it

After `/close-branch`, the orchestrating session runs `merge_gate.py <lane worktree>`. It lands the lane with no user
step when every check passes. The suite result it reads is a GitHub run. The checks and the exit codes are in its help
(`merge_gate.py --help`). A lane it refuses for its changed paths goes to the user; once the user approves the work, the session runs the
`land_lane.py` line the gate prints itself. A GitHub run the gate cannot start also goes to the user, who starts it by hand on
the lane branch; the session then reruns the gate. The toolkit is symlinked, so the change is live once the main
checkout is updated. The lane closes the same turn.

### 7. Measure: did it help

- A change that names a number to check at work gets a watch in `edit-watches.json`. Each intake prints
  `BETTER`, `WORSE` or `NO CHANGE` against the weeks before the edit.
- `BETTER` closes the watch. `WORSE` or `NO CHANGE` means a revert, or a written reason to keep the change.
- The verdicts land in the change notes, and the built pages show the result: [what worked](changes/what-worked.md),
  [ruled out](changes/ruled-out.md), [in progress](changes/in-progress.md), [changelog](changes/changelog.md).

A gain is fewer tokens first, better output second, and less wall-clock third. A loss of high- or medium-severity
defects always goes to the user.

## Who decides

| Decision                                                 | Owner                     |
| -------------------------------------------------------- | ------------------------- |
| Rank, triage, lane rulings, commits in `agent-evals`     | The orchestrating session |
| A lane on dotfiles `master` that `merge_gate.py` accepts | The orchestrating session |
| Any other commit on dotfiles `master`                    | The user                  |
| `settings.json`, CLAUDE.md files, anything a hook denied | The user                  |
| A cut to a ticket criterion the user or a tracker wrote  | The user                  |
| A rule the meter cannot grade, any new package           | The user                  |

The one exception among CLAUDE.md files is `claude/.claude/scripts/CLAUDE.md`, which the orchestrator rules on.

## What the factory does not do yet

As of 2026-11-29, each gap is a queue item:

- **Rollback.** One command reverts the last lane the gate landed and pauses the gate. Queued.
- **Lane budgets.** A lane stops at its token budget and reports. Queued.

## Where to look

| Question                              | File                                       |
| ------------------------------------- | ------------------------------------------ |
| What is open, in order                | `python3 ~/agent-evals/bin/gh_queue.py ls` |
| What has been proven                  | `~/agent-evals/FINDINGS.md`                |
| Where one agent, skill or hook stands | `~/agent-evals/components/index.md`        |
| The bench and toolkit-edit rules      | `~/agent-evals/METHOD.md`                  |
| How to read a new work-log pull       | `~/agent-evals/INTAKE.md`                  |
| What changed in the toolkit, and why  | [changes/index.md](changes/index.md)       |
| Why the agents have this shape        | [agent-evals.md](agent-evals.md)           |
