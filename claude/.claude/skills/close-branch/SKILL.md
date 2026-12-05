---
name: close-branch
description: The one closing phase. Scripts first, then four report-only reviewers in parallel on the whole branch diff, one coder that fixes every finding, a report-only gate on the fix diff, then a coder round for the gate's findings, then the recap sheet. Use for "close the branch", "/close-branch", and the plan's Close pass. Hands back a read queue; the staging of semantic files, the commit and the PR stay the user's.
allowed-tools: [Bash, Read, Glob, Grep, Agent, AskUserQuestion, Skill]
---

# Close branch

One pass over the finished branch: every reviewer reads the same tree at once, one coder fixes everything they found, and a gate reads only what that coder changed. Reviewers never edit. You never edit code or tests yourself.

## Step 1: scripts first

When the task dir has a `00-ticket.md`, first refetch the ticket per `~/.claude/skills/_shared/jira-ticket.md` and rewrite that file's `## Comments` section from it.

Run these from the repo root, in one response (pass the ticket, dir, plan or spec from `## Arguments` below to `verify-prep`, or omit it when empty):

```bash
~/.claude/scripts/review/verify-prep [<ticket, dir, plan or spec>]
python3 ~/.claude/skills/refactor/scripts/refactor_flow.py branch-prep
```

`verify-prep` exit codes:

| Exit | Meaning                                                                                                            | Do                                                                                                                                                                                 |
| ---- | ------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0    | ready                                                                                                              | continue with the printed prompts                                                                                                                                                  |
| 2    | loud failure (no criteria, missing file, no base, empty diff, detached HEAD, unknown option, bad notes-paths list) | report the message to the user; never treat it as a pass                                                                                                                           |
| 3    | several task dirs                                                                                                  | ask which; rerun with the answer                                                                                                                                                   |
| 4    | no plan                                                                                                            | ticket-only: fetch the ticket per `~/.claude/skills/_shared/jira-ticket.md`, write its raw fields to the ticket path the message names, rerun `verify-prep --ticket-file <that path>` |

For a sprint-branch cut pass `--base <ref>`. The ticket's ACs are always in scope, plan or no plan. Never check them yourself in place of the gate. Note the merge-base `verify-prep` prints as `<base>`, and pass `--base <base>` to `branch-prep` when the two bases differ. Then run, in one response:

```bash
python3 ~/.claude/scripts/code/concentration.py <base>
python3 ~/.claude/scripts/review/full_check.py "$(git rev-parse --show-toplevel)" --log <scratchpad>/close-full-check.log --base <base>
```

`concentration.py` counts commits only, so commit the last feature phase first. Keep both concentration counts and the `Diff split:` line for the recap; when `concentration.py` prints `TRIGGERED`, list it under Open items in the recap rather than silently discarding it. Each `OVERSIZED:`, `GODFILE:`, and `TEST-FANOUT:` line is a finding for Step 3. Also run two quick branch hygiene checks on `<base>...HEAD`: (a) grep branch-touched doc files for stale merge-blocking placeholders (`pending.*(gate|phase|run)|TBD|TODO|FIXME`), and (b) list any newly added ticket-named one-off scripts under `scripts/` or `bin/` (`*<ticket-id>*`); each hit becomes a Step 3 finding (resolve/delete the placeholder, or generalize/delete the ephemeral script). When the full check prints `not run (no check found`, run once instead the one command that runs every lint, type check and test, as the repo's README or Makefile names it (such as `make check`), output to the same log. A failing check is a finding for Step 3, with its failing lines. Step 4 reruns whichever check ran here.

## Step 2: four reviewers in parallel

Send all four `Agent` calls in ONE message. Omit `model` on each. Each reports and does not edit.

1. `code-reviewer` — the review prompt verify-prep printed, verbatim, with its uncommitted and untracked notes, then the plan path and the `acceptance-criteria.md` path beside it.
2. `smell-reviewer` — the finder prompt `branch-prep` printed, verbatim. Every finding carries `file:line`, and duplication names the sibling's `file:line`. A cast or `?? default` papering a fixable wide type is a finding.
3. `test-intent-reviewer` — `scope: cull`, the branch diff (`git diff <base>` plus the untracked files verify-prep listed), the spec path, and the `acceptance-criteria.md` path beside the plan.
4. `plan-verifier` — the payload verify-prep printed, exactly. Nothing else in the prompt.

While they run, read the diff yourself for a surprise none of them is placed to see (a behavior change, a dropped case, a cross-file break) and note each as a finding.

## Step 3: one fix coder

Merge the four reports and your own findings into one list, deduplicated by file and line. Each item keeps its file, line, source reviewer and proposed change. It holds:

- every code-reviewer and smell-reviewer finding, nits included;
- every test-intent cull and WEAK finding. A `REQUIRES-MUTATION` cull is not acted on: list it under open items in the recap, marked `not run`;
- every criterion the plan-verifier marked partial, missing, or MISSING, and every failed automated check, each as "write or fix the covering test" or "build the missing behavior";
- every failing full-check line from Step 1.
- each `OVERSIZED:` part from Step 1, as "check each new <part> file against a plan step, criterion or finding, and cut the rest", with the plan and criteria paths;
- each `GODFILE:`, `TEST-FANOUT:`, stale doc placeholder, and ephemeral ticket-script hit from Step 1.

An `ask` takes its proposed change, unless that change cuts or changes a ticket AC: that ask goes to the user, not to the coder, logged with disposition `ask` and actioned `ask`.

Before the dispatch, run `python3 ~/.claude/skills/close-branch/scripts/fix_diff.py mark` to record the reviewed tree. The index stays as the user left it. When the merged list has **12 or fewer items** (and spans ≤8 files), dispatch `coder` ONCE with the whole list. When it exceeds **12 items** or spans **>8 files**, split Step 3 into two sequential `coder` dispatches so bug fixes and refactors do not tangle: Pass 3a for correctness, missing ACs, failing checks, and stale doc placeholders (`code-reviewer` + `plan-verifier` + `full_check`), then Pass 3b for structure, smells, test culls, `OVERSIZED`, `GODFILE`, `TEST-FANOUT`, and ephemeral scripts (`smell-reviewer` + `test-intent-reviewer`). Each coder runs the tests for the files it changed. With an empty list, skip to Step 5.

## Step 4: the fix-diff gate

The fix diff is the `diff_command` that `python3 ~/.claude/skills/close-branch/scripts/fix_diff.py show` prints, with its `files`. Run in one response:

- the check from Step 1 again;
- ONE `code-reviewer` (omit `model`) with this prompt: "Report-only gate. Review ONLY the fix diff: `<diff_command>`, which lists these files: <files>. The fixes answered these findings: <the Step 3 list, one line each>. For each finding, say whether the diff fixes it. Report every new defect the diff introduces, with file, line and severity (critical, high, medium, low). For each criterion in this list, name the test that now covers it, or say MISSING: <the criteria from Step 3>."

The gate FAILS on a red full check, a critical or high finding, a criterion still MISSING, or a Step 3 finding the diff left unfixed without showing it wrong. Medium and low findings do not fail it and never go to open items.

- On a pass with medium or low findings, dispatch `coder` ONCE with them, then run the check from Step 1 again; on a red check, STOP and report the failing lines to the user; on green, go to Step 5.
- On a fail, run `python3 ~/.claude/skills/close-branch/scripts/fix_diff.py mark` (the index stays as the user left it), dispatch `coder` ONCE with the failing items and the medium and low findings, and run Step 4 once more on the new fix diff. On that rerun, the gate prompt's findings list is the items that coder got: the failing items and the medium and low findings. A second fail → STOP: report the failing items and that gate's medium and low findings to the user.

## Step 5: log

1. Rerun `verify-prep`. Log every finding from Steps 2 to 4 (`[]` when none) with `~/.claude/scripts/review/verify-log review --result <PASS|PASS WITH WARNINGS|NEEDS CHANGES> --rows <file>`. Each entry is `{"desc": "<one line>", "file": "<path>", "line": 0, "class": "<bug|smell|...>", "actioned": "<fixed|skipped_fp|ask>"}`: `actioned` is `fixed`, or `skipped_fp` for a finding the coder showed wrong (nothing is deferred); `class` is optional; `disposition` is optional except on an open ask, which needs `"disposition": "ask"`. Rerun `verify-prep`; it must report the review as ran.
2. Convert the plan-verifier's verdict table to a JSON list (moving each criterion the gate showed covered to `done` with its covering test as the evidence) and log it with `~/.claude/scripts/review/verify-log --rows <file>`:

   ```json
   [{"item": "<criterion>", "verdict": "done|partial|missing|failed-check|needs-manual|overridden|no-criterion",
     "file": "<path>", "line": 0, "evidence": "<one line>", "signoff": "<who and when; overridden only>"}]
   ```

   - `N/A — no criteria in scope` is not a pass: surface it to the user and log with `verify-log --rows - --result NA` and `[]`.
   - Include one row per verdicted item verbatim, one `failed-check` row per ✗ automated check in Job 2 (`item` = command, `evidence` = failure), one `missing` row per ⚠️ MISSING id (`AC3: ...`), and a row for every criteria-file id and every ticket label (`Ticket #n`, or `ACn` when there is no ticket/criteria heading, and `Comment #n`, where `no-criterion` applies only to `Comment #n`). Any un-verdicted label gets a `missing` row (`Ticket #2: not verdicted`). `line` is a number or a range such as `12-20`. A `partial`, `missing`, `failed-check`, or unsigned `overridden` row is a gap.
   - **Gaps**: list them. Read `~/.claude/skills/_shared/escape-ratchet.md` (batching rule across the list), add `"guard": "<rung>"` and `"severity": "<high|medium|low>"` to those rows, and rerun `verify-log --rows <file> --escapes-only` to log the drift-gate escapes. Offer `/fix` (or `/code` for net-new work) and re-run `/close-branch` after.
   - **Asks open**: the run is not clean. Put each listed ask to the user and record the ruling in the plan's decision log (`03-decisions.md` or `## Plan Deviations`), then rerun `verify-prep` and `verify-log` with `--asks-ruled "<who, what, when>"`, or fix the code and review again.
3. Log the smell-reviewer's run: write its findings to the input path `branch-prep` printed, in the shape `python3 ~/.claude/skills/refactor/scripts/refactor_flow.py log --help` prints, with no `handoff` key; read `~/.claude/skills/_shared/escape-ratchet.md` for each escape's `miss_reason` and `guards`; then run `python3 ~/.claude/skills/refactor/scripts/refactor_flow.py log --mode branch --base <base> --input <that path>`. Skip the `NEXT:` line `log` prints and go on to Step 6.

## Step 6: recap

Run Step 7 first and keep its status line for Open items.

Run, in one response, from the repo root:

```bash
node ~/.claude/skills/stage/scripts/stage.mjs --run
git diff --stat <base>
rg -n -i 'sign-?off' <the plan's folder>/03-decisions.md <the spec path>
```

Run the deferred queue read in its own Bash call with a `timeout` of `600000` (on a busy or hung ledger it can take minutes):

```bash
~/.claude/scripts/tools/ledger_deferred.py
```

Companion branches: for each other repo the spec's phases or handover list name, run `gh pr list --repo <owner/name> --head <branch> --state all` on the branch the plan names. Tell a pushed branch from a never-pushed one with `git ls-remote --heads <remote-url> <branch>` (empty output: not pushed). A pushed branch with no PR goes first under **Companion branches** as `<repo>@<branch> — no PR`, and the recap's `Next:` line starts with opening that PR. A branch that is not pushed is listed as `<repo>@<branch> — not pushed`, and `Next:` never says to open a PR for it; it says to push it. No other repo named → `none` under **Companion branches**.

Print one recap, assembled from what you already hold. Never dispatch an agent for it and never re-read code for it:

```
## Branch recap — <repo> @ <branch>

<one paragraph: what this branch does, from the spec>

### Change map                    (from git diff --stat)
### Close pass                    (findings by reviewer: fixed / shown wrong / ask; gate result and rounds)
### Criteria changes              (each sign-off line rg printed: the criterion, what changed, who signed, when)
### Concentration                 (largest module and branch counts, and the Diff split line)
### Deferred findings             (ledger_deferred.py's line as printed, or each row triaged fixed / stale / carried)
### Companion branches            (<repo>@<branch> — <PR url, or "no PR", or "not pushed">; or "none")
### Smoke-test checklist          (verify-log's checklist skeleton, every human-only item with concrete steps)
### Open items                    (asks, REQUIRES-MUTATION culls not run, Step 7's status line when it is not `adr: done`)
### Still unstaged                (from stage.mjs, blast-radius order)

Next: read the residue → run the smoke checklist → stage → /commit → open the PR → /adr <plan folder> → `adr_flow.py status <plan folder>` (`adr: done` ends the branch).
```

Build Criteria changes from the `rg` output only. A sign-off that another session wrote, not the user, is listed as `not the user's sign-off: the criterion stands`. Write `none` only when `rg` printed no line. Any report that says whether a criterion was cut or narrowed, the hand-back included, repeats this section.

## Step 7: ADR after the PR

Run this before the Step 6 print, so its result lands in the recap. Once the PR exists, run `python3 ~/.claude/skills/adr/scripts/adr_flow.py status <plan folder>` first.

- `adr: no PR yet`: skip `/adr`; the recap's Next line leaves the step to the user.
- `adr: not finished`: run `/adr <plan folder>`, then rerun `status` once. On any line but `adr: done`, put that line under the recap's Open items.
- `adr: cannot tell: <reason>`: put the line under the recap's Open items.

The branch is not finished until `status` prints `adr: done`.

## What NOT to do

- Never edit code or tests yourself; the Step 3 and Step 4 coders do.
- Never dispatch a reviewer after Step 4's second gate.
- Never `git commit` or open a PR.
- Never trust `Phase Status` checkboxes.

## Arguments

$ARGUMENTS
