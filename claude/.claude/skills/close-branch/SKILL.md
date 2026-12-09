---
name: close-branch
description: The one closing phase. Scripts first, then two report-only reviewers in parallel (structure, test intent), one coder that fixes their blocking findings only (non-blocking items defer to one follow-up item), then review_driver over the whole branch (review and fix rounds, full check, review credit, and plan-verifier verdicts), then the recap sheet. Use for "close the branch", "/close-branch", and the plan's Close pass. Hands back a read queue; the staging of semantic files, the commit and the PR stay the user's.
allowed-tools: [Bash, Read, Glob, Grep, Agent, AskUserQuestion, Skill]
---

# Close branch

One pass over the finished branch: two reviewers read the same tree at once, one coder fixes their blocking findings, and `review_driver.py` reviews the whole branch, runs the full check, credits the tree and has plan-verifier check the criteria. Reviewers never edit. You never edit code or tests yourself.

## Step 1: scripts first

When the task dir has a `00-ticket.md`, first refetch the ticket per `~/.claude/skills/_shared/jira-ticket.md` and rewrite that file's `## Comments` section from it. When the task dir holds `prior-work.md`, run `/escape prod`.

Run from the repo root:

```bash
python3 ~/.claude/skills/refactor/scripts/refactor_flow.py branch-prep
```

Note the base it prints as `<base>`. Then run, in one response:

```bash
python3 ~/.claude/scripts/code/concentration.py <base>
```

plus two branch hygiene checks on `<base>...HEAD`: (a) grep branch-touched doc files for stale merge-blocking placeholders (`pending.*(gate|phase|run)|TBD|TODO|FIXME`), and (b) list any newly added ticket-named one-off scripts under `scripts/` or `bin/` (`*<ticket-id>*`).

`concentration.py` counts commits only, so commit the last feature phase first. Keep both concentration counts and the `Diff split:` line for the recap; when it prints `TRIGGERED` or a `Collapse pass:` line, the recap's `Next:` line starts with that `/refactor simplify` run. Each `OVERSIZED:` and `TEST-FANOUT:` line, and each hygiene hit, is a finding for Step 3.

The ticket's ACs are always in scope, plan or no plan. Never check them yourself in place of plan-verifier.

For a ticket-only run with no task dir: GitHub issues go to `python3 ~/.claude/scripts/tools/queue_ticket.py <issue>...`, each issue as its url or `owner/name#n`; any other ticket is fetched per `~/.claude/skills/_shared/jira-ticket.md` into `00-ticket.md` in the folder `bash ~/.claude/scripts/tools/resolve-task-dir.sh --branch-home` prints. That folder is the task dir, and `--criteria ''` finds it. When `queue_ticket.py` says the issues hold no criteria, do the step it names before Step 2.

## Step 2: two reviewers in parallel

Send both `Agent` calls in ONE message. Omit `model` on each. Each reports and does not edit.

1. `smell-reviewer` — the finder prompt `branch-prep` printed, verbatim. Every finding carries `file:line`, and duplication names the sibling's `file:line`. A cast or `?? default` papering a fixable wide type is a finding.
2. `test-intent-reviewer` — `scope: cull`, the branch diff (`git diff <base>` plus the untracked files), the spec path, and the `acceptance-criteria.md` path beside the plan.

While they run, read the diff yourself for a surprise neither is placed to see (a behavior change, a dropped case, a cross-file break) and note each as a finding.

## Step 3: one fix coder (blocking items only)

Merge the two reports, the hygiene and concentration findings and your own findings into one list, deduplicated by file and line. Each item keeps its file, line, source and proposed change. Split it into **blocking** (for the coder) and **non-blocking** (deferred to one follow-up item):

- **Blocking (goes to the coder):** items that grade must-fix by `~/.claude/skills/_shared/severity-core.md` (a reviewer's `[blocker]`, or your own finding by the same ladder). Any test an item asks for must meet the test bar (a bug a person will likely hit in normal use that loses work, writes a wrong record, crashes, or ships a defect unseen, and no existing test catches; never a private helper or verbatim wording/markdown test).
- **Non-blocking (deferred, not dispatched to the coder):** every should-fix and nit item, out-of-bar test requests, feature creep, `OVERSIZED`/`TEST-FANOUT` cleanups, and `REQUIRES-MUTATION` culls. Group them into one follow-up item under `Open items` in Step 6.

An `ask` that cuts or changes a ticket AC goes to the user, not to the coder. Other blocking asks take their proposed change; non-blocking asks defer.

Dispatch `coder` ONCE with the blocking list (split into two sequential `coder` dispatches only when the blocking list exceeds **12 items** or spans **>8 files**). Each coder runs the tests for the files it changed. With no blocking items, skip the coder.

## Step 4: review_driver over the whole branch

Run, with the ticket, task dir or plan from `## Arguments` below as `<criteria>`, and `--plan <plan>` when a plan exists:

```bash
python3 ~/.claude/scripts/review/review_driver.py --harness claude --repo <repo> --base <base> --state <scratchpad>/close-review-state.json --full-check --rule-asks --lane verify --scope branch-exit --criteria <criteria> [--plan <plan>] > <scratchpad>/close-review-result.json 2> <scratchpad>/close-review-driver.log
```

Make no repo edit until it exits. Then read the result JSON and act:

- Exit 2 with no result JSON: read `close-review-driver.log`: for several matches, ask the user which and rerun with the answer; for the ticket-only steps, do them and rerun. With empty Arguments, pass `--criteria ''`.
- `action: ask`: put each ask to the user, record the ruling in the plan's decision log (`03-decisions.md` or `## Plan Deviations`), run `python3 ~/.claude/scripts/review/review_core.py rule …` for it, and rerun the same command with `--resume`.
- `credit` other than `recorded`: an open item; put its text under Open items.
- `criteria.error`: an open item; put its text under Open items.
- `criteria.result` of `NA`: not a pass; surface it to the user.
- `criteria.deferred`: list each row in the recap.
- `criteria.gaps`: list them. Read `~/.claude/skills/_shared/escape-ratchet.md`, add `"guard"` to each gap row, and `"level"` and `"rule_id"` (graded by `~/.claude/skills/_shared/severity-core.md`) when the verifier set none, write the rows to a file, and run `python3 ~/.claude/scripts/lib/verifier_rows.py escapes --repo <repo> --rows <file>`. Offer `/fix` (or `/code` for net-new work) and rerun `/close-branch` after.

## Step 5: log the smell review

Log the smell-reviewer's run per `~/.claude/skills/_shared/refactor-rows.md`: the run row `branch-prep` printed, one finding row per smell-reviewer finding, and one escape row per escape (read `~/.claude/skills/_shared/escape-ratchet.md` for each `miss_reason` and `guard`). Then go on to Step 6.

## Step 6: recap

Run Step 7 first and keep its status line for Open items.

Run, in one response, from the repo root:

```bash
node ~/.claude/skills/stage/scripts/stage.mjs --run
git diff --stat <base>
rg -n -i 'sign-?off' <the plan's folder>/03-decisions.md <the spec path>
```

Run the deferred queue read:

```bash
~/.claude/scripts/tools/deferred_findings.py
```

Companion branches: for each other repo the spec's phases or handover list name, run `gh pr list --repo <owner/name> --head <branch> --state all` on the branch the plan names. Tell a pushed branch from a never-pushed one with `git ls-remote --heads <remote-url> <branch>` (empty output: not pushed). A pushed branch with no PR goes first under **Companion branches** as `<repo>@<branch> — no PR`, and the recap's `Next:` line starts with opening that PR. A branch that is not pushed is listed as `<repo>@<branch> — not pushed`, and `Next:` never says to open a PR for it; it says to push it. No other repo named → `none` under **Companion branches**.

Print one recap, assembled from what you already hold. Never dispatch an agent for it and never re-read code for it:

```
## Branch recap — <repo> @ <branch>

<one paragraph: what this branch does, from the spec>

### Change map                    (from git diff --stat)
### Close pass                    (findings by reviewer: fixed / shown wrong / deferred / ask; the driver's rounds, check, credit and criteria result; deferred close-pass rows)
### Criteria changes              (each sign-off line rg printed: the criterion, what changed, who signed, when)
### Concentration                 (largest module and branch counts, and the Diff split line)
### Deferred findings             (deferred_findings.py's line as printed, or each row triaged fixed / stale / carried)
### Companion branches            (<repo>@<branch> — <PR url, or "no PR", or "not pushed">; or "none")
### Smoke-test checklist          (criteria.checklist from the driver result, every human-only item with concrete steps)
### Open items                    (asks, one consolidated follow-up item for deferred non-blocking findings, Step 7's status line when it is not `adr: done`)
### Still unstaged                (from stage.mjs, blast-radius order)

Next: read the residue → run the smoke checklist → stage → /commit → open the PR → /adr <plan folder> → `adr_flow.py status <plan folder>` → remove the plan folder (`adr: done` and that removal commit end the branch).
```

Build Criteria changes from the `rg` output only. A sign-off that another session wrote, not the user, is listed as `not the user's sign-off: the criterion stands`. Write `none` only when `rg` printed no line. Any report that says whether a criterion was cut or narrowed, the hand-back included, repeats this section.

## Step 7: ADR after the PR

Run this before the Step 6 print, so its result lands in the recap. Once the PR exists, run `python3 ~/.claude/skills/adr/scripts/adr_flow.py status <plan folder>` first.

- `adr: no PR yet`: skip `/adr`; the recap's Next line leaves the step to the user.
- `adr: not finished`: run `/adr <plan folder>`, then rerun `status` once. On any line but `adr: done`, put that line under the recap's Open items.
- `adr: cannot tell: <reason>`: put the line under the recap's Open items.
- `adr: done`: when git tracks the plan folder and `origin/<base>` does not, run `git rm -r -q <plan folder>` and put `commit the plan folder's removal` under the recap's Open items. The plan lives only on its branch, so it never merges.

The branch is not finished until `status` prints `adr: done` and the plan folder's removal is committed.

## What NOT to do

- Never edit code or tests yourself; the Step 3 coder does.
- Never `git commit` or open a PR.
- Never trust `Phase Status` checkboxes.

## Arguments

$ARGUMENTS
