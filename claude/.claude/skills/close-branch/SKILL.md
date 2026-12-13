---
name: close-branch
description: The one closing phase. Scripts first, then two report-only reviewers in parallel (structure, test intent), one coder that fixes their blocking findings only (non-blocking items defer to one follow-up item), then the review loop over the whole branch (review rounds and fix passes, full check, review credit, and plan-verifier verdicts), then the recap sheet. Use for "close the branch", "/close-branch", and the plan's Close pass. Hands back a read queue; the staging of semantic files, the commit and the PR stay the user's.
allowed-tools: [Bash, Read, Glob, Grep, Agent, AskUserQuestion, Skill]
---

# Close branch

One pass over the finished branch: two reviewers read the same tree at once, one coder fixes their blocking findings, and the review loop reviews the whole branch, runs the full check, credits the tree and has plan-verifier check the criteria. Reviewers never edit.

## Step 1: scripts first

When the task dir has a `00-ticket.md`, first refetch the ticket per `~/.claude/skills/_shared/jira-ticket.md` and rewrite that file's `## Comments` section from it. When the task dir holds `prior-work.md`, run `/escape prod`.

Run from the repo root. If the caller supplied `base=<ref>`, append `--base <ref>` to this command:

```bash
python3 ~/.claude/skills/refactor/scripts/refactor_flow.py branch-prep
```

Note the base it prints as `<base>`. Unless already read this task or blinded, also run `python3 ~/.claude/scripts/tools/toolkit_brief.py`. Keep the weekly notes to yourself; continue on empty output or error. Then run, in one response:

```bash
python3 ~/.claude/scripts/code/concentration.py <base>
python3 ~/.claude/scripts/code/phase_change_file.py --branch <base>
```

plus two branch hygiene checks on `<base>...HEAD`: (a) grep branch-touched doc files for stale merge-blocking placeholders (`pending.*(gate|phase|run)|TBD|TODO|FIXME`), and (b) list any newly added ticket-named one-off scripts under `scripts/` or `bin/` (`*<ticket-id>*`).

`concentration.py` counts commits only, so commit the last feature phase first. Keep both concentration counts and the `Diff split:` line for the recap; when it prints `TRIGGERED` or a `Collapse pass:` line, the recap's `Next:` line starts with that `/refactor simplify` run. Each `OVERSIZED:` and `TEST-FANOUT:` line, and each hygiene hit, is a finding for Step 3.

If the branch change-note check exits nonzero, stop and report its output before dispatching reviewers.

The ticket's ACs are always in scope, plan or no plan. Never check them yourself in place of plan-verifier.

For a ticket-only run with no task dir: GitHub issues go to `python3 ~/.claude/scripts/tools/queue_ticket.py <issue>...`, each issue as its url or `owner/name#n`; any other ticket is fetched per `~/.claude/skills/_shared/jira-ticket.md` into `00-ticket.md` in the folder `bash ~/.claude/scripts/tools/resolve-task-dir.sh --branch-home` prints. That folder is the task dir and the loop's `<criteria>`. When `queue_ticket.py` says the issues hold no criteria, do the step it names before Step 2.

## Step 2: two reviewers in parallel

Send both `Agent` calls in ONE message. Omit `model` on each. Each reports and does not edit.

1. `smell-reviewer` — the finder prompt `branch-prep` printed, verbatim. Every finding carries `file:line`, and duplication names the sibling's `file:line`. A cast or `?? default` papering a fixable wide type is a finding.
2. `test-intent-reviewer` — `scope: cull`, the branch diff (`git diff <base>` plus the untracked files), the spec path, and the `acceptance-criteria.md` path beside the plan.

While they run, read the diff yourself for a surprise neither is placed to see (a behavior change, a dropped case, a cross-file break) and note each as a finding.

## Step 3: one fix coder (blocking items only)

Merge the two reports, the hygiene and concentration findings and your own findings into one list, deduplicated by file and line. Each item keeps its file, line, source and proposed change. Split it into **blocking** (for the coder) and **non-blocking** (deferred to one follow-up item):

- **Blocking (goes to the coder):** items that grade must-fix by `~/.claude/skills/_shared/severity-core.md` (a reviewer's `[blocker]`, or your own finding by the same ladder), plus confirmed duplicate implementations of the same behavior that can be consolidated without changing a public contract or resolving a design ask (cite both sites and reuse one implementation, even when the copies agree). Any test an item asks for must meet the impact bar in `~/.claude/skills/_shared/severity-core.md` with no existing test catching it; never a private helper or verbatim wording/markdown test.
- **Non-blocking (deferred, not dispatched to the coder):** every remaining should-fix and nit item, out-of-bar test requests, feature creep, `OVERSIZED`/`TEST-FANOUT` cleanups, and `REQUIRES-MUTATION` culls. Group them into one follow-up item under `Open items` in Step 6.

Before dispatch and on each reply, apply **Tradeoff decisions** in `~/.claude/skills/code/SKILL.md` to the findings, `OPEN QUESTIONS` and plan impacts. Reserve ticket AC changes and required approvals for the user. Take other authorized blocking proposals; defer non-blocking asks.

Give each coder the Step 5 tradeoff instruction and, with a plan, its terms per `~/.claude/skills/_shared/review-loop.md`. On error stop before dispatch.

Dispatch `coder` once for authorized blocking fixes, skipping an empty list. Split into two sequential dispatches only above **12 items** or **8 files**. Each coder tests its changed files. Exclude work dependent on a pending decision from both dispatches.

If decisions remain, stop before Step 4 with each open finding, completed work and failing checks. On resume recheck the current diff; dispatch only authorized outstanding work. Leave unanswered findings open. Pass outstanding check failures, including those from before a ruling, to Step 4 as caller notes.

## Step 4: the review loop over the whole branch

Run the review loop in `~/.claude/skills/_shared/review-loop.md` with `<repo>` the repo root, `<base>`, `<scope>` `branch-exit`, **close check** enabled, the plan when one exists, and the ticket, task dir or plan from `## Arguments` below as `<criteria>`. Its lane is `verify`. Use `<run folder>/close-review-loop.md` (`git rev-parse --path-format=absolute --git-path code-phase`) as its `<state>`. Give it any `HELPER TRIAL:` lines from the finder and coders as caller observations, never notes. Make no repo edit until it ends. Then read its result block and act:

- `action: ask`: put the asks, blockers and failed checks to the user. Go to the loop's Step 6 with the rulings; leave the saved state untouched until it checks the tree. With a plan, record the rulings in `03-decisions.md` or `## Plan Deviations` after resuming that tree.
- A blocker, a failing check or an open finding: an open item; put its text under Open items.
- `credit` other than `recorded`: an open item; put its text under Open items.
- `strays` other than `none`: list each line in the recap.
- `criteria` of `NA`: not a pass; surface it to the user.
- `criteria` deferred rows: list each row in the recap.
- `criteria` gaps: list them. Offer `/review findings=` (or `/code` for net-new work) and rerun `/close-branch` after.

## Step 5: log the smell review

Log the smell-reviewer's run per `~/.claude/skills/_shared/refactor-rows.md`: the run row `branch-prep` printed and one finding row per smell-reviewer finding. Then go on to Step 6.

## Step 6: recap

Run Step 7 first and keep its status line for Open items.

Write the branch row, from the repo root, with `<base>` from Step 1 and `--task-dir <plan folder relative to the repo root>` whenever Step 1 resolved a folder, including ticket-only runs:

```bash
python3 ~/.claude/scripts/telemetry/log_branch_row.py --repo <repo> --base <base> [--task-dir <plan folder>]
```

On exit 4 a source or write failed. Put stderr under Open items and continue. Claim the recap row was written only when the output confirms the append.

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

<Lead with the result in ordinary use or the practical limit that matters most. Trace the main behavior path and link the code or doc to read first.>

<From the existing surprise read and review evidence, surface any material mismatch with a reasonable expectation, even if intentional. Give the trigger, who is affected, the consequence, any workaround and file:line evidence. Distinguish verified outcomes from open questions and intended trade-offs from defects. Omit if none.>

<Report material changes to test expectations and why, separately from review or verification gaps. Omit if none.>

### Change map                    (from git diff --stat)
### Close pass                    (findings by reviewer: fixed / shown wrong / deferred / ask; the loop's rounds, check, credit and criteria result; deferred close-pass rows)
### Helper search                 (the loop’s combined HELPER TRIAL: line, if any; not findings)
### Criteria changes              (each sign-off line rg printed: the AC, what changed, who signed, when)
### Concentration                 (largest module and branch counts, and the Diff split line)
### Deferred findings             (deferred_findings.py's line as printed, or each row triaged fixed / stale / carried)
### Companion branches            (<repo>@<branch> — <PR url, or "no PR", or "not pushed">; or "none")
### Smoke-test checklist          (the loop's criteria checklist, every human-only item with concrete steps)
### Open items                    (asks, one consolidated follow-up item for deferred non-blocking findings, Step 7's status line when it is not `adr: done`)
### Still unstaged                (from stage.mjs, blast-radius order)

Next: read the residue → run the smoke checklist → stage → /commit → open the PR → /adr <plan folder> → commit `adr finish`'s deletion of the plan folder, when it deleted one → `adr_flow.py status <plan folder>` (`adr: done` ends the branch).
```

Build Criteria changes from the `rg` output only. A sign-off that another session wrote, not the user, is listed as `not the user's sign-off: the AC stands`. Write `none` only when `rg` printed no line. Any report that says whether an AC was cut or narrowed, the hand-back included, repeats this section.

## Step 7: ADR after the PR

Run this before the Step 6 print, so its result lands in the recap. Once the PR exists, run `python3 ~/.claude/skills/adr/scripts/adr_flow.py status <plan folder>` first.

- `adr: no PR yet`: skip `/adr`; the recap's Next line leaves the step to the user.
- `adr: not finished`: run `/adr <plan folder>`, then rerun `status` once. On any line but `adr: done`, put that line under the recap's Open items.
- `adr: cannot tell: <reason>`: put the line under the recap's Open items.
- `adr: done`: nothing more to run.

The branch is not finished until `status` prints `adr: done`. When the plan folder was deleted, that deletion is committed too.

## What NOT to do

- Never edit code or tests yourself; the Step 3 coder does.
- Never `git commit` or open a PR.
- Never trust `Phase Status` checkboxes.

## Arguments

$ARGUMENTS
