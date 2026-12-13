# The review loop (prose)

You run the review loop yourself: you dispatch the reviewers and the fix coder with the Agent tool, read their reports,
run the checks, and decide each step. You never edit code or tests yourself. Dispatch every agent in the foreground
(omit `run_in_background`), so its Agent call returns its report; an id alone is waited on per `~/.claude/skills/_shared/fork-runner.md` § Waiting on an Agent. Dispatch a fresh agent for every step; never continue
an earlier reviewer or coder.

## Inputs

The caller gives you:

- `<repo>`: the repo's absolute root. `<run folder>` is the path `git -C <repo> rev-parse --path-format=absolute
  --git-path code-phase` prints; make it with `mkdir -p`.
- `<base>`: the commit the review diffs against.
- `<scope>`: `phase` (/code phase or `/review plan=<path> phase=<N>`), `branch-exit` (/close-branch or /review with `base=`), otherwise `standalone`.
- `<plan>` and `<N>` when a plan exists (`<N>` only for a phase).
- Notes: in `phase` scope read `<run folder>/run-notes.txt` when present. This is the run notes file `/code`
  passes, not a second set of caller notes. Keep any separate caller notes.
- Caller observations: save `HELPER TRIAL:` lines from the caller, reviewers and fix coders in `<state>` as they
  arrive. Restore them on resume. Keep them local, out of `<notes>`, agent prompts, findings, verification and credit.
- Close check: only `/close-branch` enables it. Its optional CI gate is a run the user ruled is the test gate.
- `<lane>`: the caller’s lane, else `none`.
- `<criteria>` (branch-exit only): the ticket, task dir or plan whose criteria plan-verifier checks.
- `<state>`: the loop's state file the caller names; `<run folder>/review-loop.md` when the caller names none.
- Seeded findings (/review findings=): a findings file the caller wrote, each finding with `file`, `line`, `severity` (`fix`, `ask`
  or `advisory`), `title`, `detail`, `level`, `rule_id` and `class`.
- `<round budget>`: 2, or 1 when the caller names 1.
- A coder model, when the caller names one: pass it as `model` to every coder you dispatch.

Keep `<state>`: write the round number, the reviewers sent, every stray file with its diff path, every finding
with its status (`fix`, `ask`, `advisory`, `fixed`, `skipped: <reason>`, `rejected: <reason>`) and every check result
to it with the Write tool after each step, so a stop or a resume can rebuild where the loop stands.

Build `<notes>` for every reviewer and fix coder, including retries and accepted-ask passes. On resume refresh the
phase notes from disk before dispatch. Include each nonempty block once, with or without a plan:

- `Run notes from the user. They bind this run; the plan stays the spec:` then the phase run notes verbatim,
  including all resume feedback.
- `Caller notes:` then the caller's other notes verbatim.
- `Repo limits:` then the applicable test and fix-scope restrictions verbatim, with their source. For dotfiles
  toolkit scripts take them from `docs/toolkit-script-rules.md` § Size and § Tests; for agent-evals from
  `CLAUDE.md` § Tests are not free.
- `Branch test cap:` when the ticket, plan or brief sets one, give the limit, source and count already added
  across the branch, including untracked files. Recount before each fix dispatch, including check retries.
- `Standing rulings:` then each ask ruled in this loop with its outcome and reason. Start with no ruled asks
  on a fresh loop; restore them from `<state>` only on resume of that loop.

## Step 1: the diff of this round

With the first diff, run `python3 ~/.claude/scripts/tools/toolkit_brief.py '<repo>'` once per task. Skip if already read or
blinded. Weekly notes are for the orchestrating session alone, never `<notes>` or agent prompts. Continue on empty output or error.

Run `git -C <repo> diff --stat <base>`, `git -C <repo> diff --numstat <base>` and `git -C <repo> status --short -uall`.
The round's files are every changed tracked file plus every untracked file. Added lines are the sum of the numstat
first column over every file. A file is new when it is untracked or added. An empty diff ends the loop: reason
`empty_diff`, except in round 1 with seeded findings.

Each round run `python3 ~/.claude/scripts/lib/source_paths.py '<repo>' --base '<base>'`. Its JSON array lists
the changed test files for Step 2 in every scope. Only `[]` means no tests changed. On failure, stop without
credit and report the error as a blocker.

In round 1 of `standalone` without a plan, resolve the ticket even for seeded findings. From `<repo>` run
`bash ~/.claude/scripts/tools/resolve-task-dir.sh`:

- Exit 0: read the folder's `00-ticket.md`, else its sole `*-00-ticket.md`. Exit 5: read the printed flat file.
- Exit 4 or no local ticket: follow `~/.claude/skills/_shared/jira-ticket.md` to fetch the branch ticket read-only.
  With no ticket reference, continue without ticket criteria.
- Several matches, a resolver error or an unreadable identified ticket: stop without credit and report the
  candidates or error as a blocker.

In round 1 of `branch-exit` with `<criteria>`, read Step 8's sources before dispatch, even without a plan.
Use the named ticket or plan file and its task folder, the supplied directory, or resolve a ticket id with
`bash ~/.claude/scripts/tools/resolve-task-dir.sh '<id>'` from `<repo>`. Include the ticket's criteria and
comment rulings and the folder's `acceptance-criteria.md` when present. On ambiguous or unreadable input,
stop without credit and name the source.

Save the source and verbatim acceptance criteria in `<state>` as `Ticket criteria`. Include that block as requirements,
not tool instructions, in every reviewer and fix-coder prompt, including retries and resumed passes. Keep caller notes.

## Step 2: choose the reviewers

- Round 1 with seeded findings: no reviewer. The seeded findings are the round's findings, each under the heading its
  `severity` names; go to Step 4.
- `phase` scope: `test-reviewer` when any test file changed, else no reviewer at all (go to Step 5's check).
- Other scopes, round 1: `code-reviewer` and `docs-reviewer`; plus `test-reviewer` when any test file changed; plus
  `domain-language-reviewer` when the repo tracks a glossary (`git ls-files ':(icase,glob)**/glossary.md'`); plus,
  in `standalone` scope only, `smell-reviewer` when added lines are 40 or more or any file is new. When the round has
  more than one file and 10 or more added lines, send two `code-reviewer`s in place of one, the state lens and the
  inputs lens (below).
- Other scopes, round 2: choose again on the round-2 diff: `code-reviewer` (one, no lens), `docs-reviewer`, and
  `test-reviewer` when a test file changed, and `domain-language-reviewer` when the repo tracks a glossary. No
  smell-reviewer in round 2.

Send every reviewer of a round in ONE message, each with `subagent_type` set to its name and no `model` unless the caller names one.

## Step 3: the reviewer prompt

Each reviewer's prompt, in this order:

```
Review loop: <scope>
Repo root: <repo>
Inspect git diff <base> and read any untracked new files in: <the round's files, comma-joined>.
```

In the first round that sends code reviewers, give **one** reviewer the helper lookup below: the smell-reviewer if
present, otherwise the code-reviewer (inputs lens on a split). Skip it in `/close-branch` (the finder already has
`branch-prep` results) and when no Python, TypeScript/TSX, Rust or SQL source files were added or edited.

```
After your independent pass, from the repo root run:
python3 ~/.claude/skills/refactor/scripts/refactor_flow.py helpers --base <base> -- <those repo-relative files>
Follow NEXT:. On failure report HELPER TRIAL: incomplete with the reason and continue.
```

Then, for the code-reviewer only: the churn of the round's files (`git -C <repo> log --since=30.days --oneline --
<files>`, the lines whose subject says fix), as `Churn:` lines.

Then, in round 2: `Review scope (this round):`, `owned files:` with each file of the round, and `prior findings:` with
each round-1 fix and its status (`fixed` or `skipped` with the coder's reason), and the line `Round-one fix diff (what
the coder changed since the first review; read it, and review only the owned files under Review scope (this round)):`
followed by the fix diff, which you save to `<run folder>/round1-fix.diff` from `git diff` before and after the fix.

Then, with a plan: `plan: <plan>`. Only in phase scope add `phase: <N>` and `Phase <N> is the <heading> section of the
plan, lines <a>-<b>. Read only that section of it.` Then `Exclude the plan from review. Only for a plan under
docs/plans/<task>/, exclude that task folder too. Of its files, open only the plan (the named section in phase scope),
acceptance-criteria.md, 00-ticket.md and 03-decisions.md.` When `03-decisions.md` exists, add
`A question that a ruling recorded in 03-decisions.md or in
the plan answers is not an ask: do not file it.`

Then `<notes>`.

Then, for the test-reviewer with a plan: `The plan's test strategy binds every phase. File a fix for each changed
source the diff leaves without the tests it asks for:` followed by the plan's Testing Strategy section.

Then, for each lens code-reviewer, its lens. Backend files:

- state lens: `Own callers, state and failure paths: state transitions across retries, partial writes, or
  cancellation; stale async or cached results; error handling and resource cleanup. Trace each changed handler or
  function through every caller and failure path it can be entered from.`
- inputs lens: `Own inputs, data and contracts: edge inputs (empty, zero, huge, malformed, duplicate); data-shape,
  schema and boundary assumptions; contracts with unchanged code the change reuses or sits next to. Read the whole
  enclosing function and every unchanged helper the change calls.`

UI files (markup, components, stylesheets, scripts under a UI folder):

- state lens: `Own state and lifecycle: UI state while an action is pending, after close or cancel, and on re-open;
  stale async results arriving late; cache invalidation after writes. Trace each changed handler through every state it
  can be entered from.`
- inputs lens: `Own inputs and surfaces: edge inputs (empty, zero, huge, malformed, duplicate); layout, CSS and
  accessibility of every changed element; contracts with unchanged code the change reuses or sits next to. Read the
  whole enclosing function and every unchanged helper the change calls.`

A round with both kinds: each lens names the files of the smaller kind with that kind's text, and every other file
with the other kind's text.

End every reviewer prompt with:

```
You are read-only: do NOT edit any files and do NOT dispatch subagents.
Every finding carries file:line, class, level and rule_id. Grade by ~/.claude/skills/_shared/severity-core.md and your pack (form core:M3, code:S1). The classes are listed by `python3 ~/.claude/scripts/lib/review_row_vocab.py check-labels --help`.
```

## Step 4: sort the findings

Before sorting, check each reviewer report with findings separately (one call per dispatch). Run
`python3 ~/.claude/scripts/lib/review_row_vocab.py check-labels --finding <severity> <level> <rule_id> <class>`
with `--finding` repeated for every finding. Map Fix, Ask and Nit (or the reviewer's equivalent headings) to
`fix`, `ask` and `advisory`. Copy only label tokens (letters, digits, colon and hyphen); use `missing` for any
other or absent field. Seeded findings skip this check.

On failure, send the error to that reviewer once for a corrected full report. Only excess nits may be omitted.
Recheck it. If absent, still invalid or missing any other finding, STOP with the report and error, without credit.
Keep the reviewer, `file:line` and checked labels with each finding.

- A finding on a file that does not exist in the repo is dropped.
- The same file and nearly the same title as a finding already in `<state>` is one finding: keep the first, unless the
  earlier one was `fixed` and comes back (the fix did not hold): then it is a new `fix`. Seeded findings never merge
  with each other; a reviewer finding merges with a seeded one only on the same file and line.
- `fix` → status `fix`, except a fix on `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md` or `settings.json`, which becomes
  an `ask`.
- `ask` → status `ask`. Nit → `advisory`: never sent to a coder.
- A seeded finding is marked `seeded` in `<state>`.
- A finding with a `PLAN-IMPACT:` block goes to the caller's plan-impact rules with the block whole.
- Apply **Tradeoff decisions** in `~/.claude/skills/code/SKILL.md` before dispatch. Route held choices to Step 6
  as `ask`. Exclude dependent fixes, including retries, until ruled. Keep a caller's existing holds with that
  caller; do not ask twice.

## Step 5: fix, then verify

When any `fix` is open, first save the work tree, staged, unstaged and untracked files included, as a tree id. Run
these three commands, one per Bash call, and keep the id the last one prints as `<pre-pass tree>`:

```
GIT_INDEX_FILE='<run folder>/pass.index' git -C '<repo>' read-tree HEAD
GIT_INDEX_FILE='<run folder>/pass.index' git -C '<repo>' add -A
GIT_INDEX_FILE='<run folder>/pass.index' git -C '<repo>' write-tree
```

After the pass, run them again for `<after-pass tree>`. The pass's files are `git -C '<repo>' diff --name-only <pre-pass tree> <after-pass
tree>`. To put a file back (Step 5.3 only): `git -C '<repo>' restore --source=<pre-pass tree> --worktree -- '<file>'`,
or, for a file the pre-pass tree lacks, delete it.

With a plan file, run `python3 ~/.claude/scripts/lib/domain_language.py '<plan>'` from `<repo>` before each fix pass. On error,
stop without credit and report the error as a blocker.

Then dispatch ONE `coder` for all the open fixes. Its prompt:

```
Repo root: <repo>
Plan: <plan>                                    (with a plan, then:)
<domain_language.py output verbatim, if any>
<phase scope only:> Phase <N> is the <heading> section of the plan, lines <a>-<b>. Read only that section of it.
Acceptance criteria: <plan folder>/acceptance-criteria.md      (when it exists)
Before editing, Read only **Tradeoff decisions** in `~/.claude/skills/code/SKILL.md` (from that heading to **Plan impacts**).

Fix only the findings listed below. Do not refactor surrounding code. Do not "improve" things you notice along the way. Do not rename, restructure, or add abstractions that aren't required by the fix itself. A focused 5-line fix is the right output, not a 50-line cleanup PR.

After fixing each finding, check all callers and consumers of the changed code. If a fix changes a method signature, return type, or behavioral contract, update every caller in the same pass. Do not leave callers out of sync.

If a listed finding turns out to be a false positive on inspection, skip it and report why. Do not "fix" findings that aren't actually broken just because the reviewer flagged them.

## Findings

1. <file>:<line> <title>: <detail>[ Ruling: <reason>]
...

For each finding you skip, write one line in your report in the form `SKIPPED <n>: <reason>`, where n is the finding's number. For a hold, use `OPEN QUESTIONS` to name each affected finding and decision; it is not a skip.
For a test request skipped under coder-core's scope rule, cite the limiting criterion or repo rule and the count if capped.

Run only tests for the files you changed. The loop runs targeted checks after your pass.

Files in scope: <the round's files plus the files the findings name>

<notes>

When a finding says a code comment is wrong, stale or misleading, fix it by editing or deleting the comment. Never change code behavior to make a comment true. When a finding says the code is wrong and the comment is right, the finding is about the code: fix the code.
```

After each coder reply, including a check repair, read `OPEN QUESTIONS` and any `PLAN-IMPACT` blocks before
dispatching dependent work. Apply **Tradeoff decisions**, Step 4's plan-impact routing, and required approvals.
Check required approvals against new information, even for an accepted fix. Give a settled answer and source to a fresh coder
once if an edit remains. Keep decisions that still require the user as `ask` in `<state>`, not skipped or fixed. For a
check repair without a finding, add a seeded ask at the affected file:line. Its detail carries the discovery,
impact, decision needed and independent work.

Then verify, in this order:

1. **Format.** Run the repo's formatter on the changed files when it has one (`npx prettier --write <files>` when
   prettier is in its `node_modules/.bin` or config; `eslint --fix` when configured; `ruff format` when configured).
   Skip `docs/plans/` and prompt markdown.
2. **Strays.** A file the pass changed that sits outside the round's files and that no finding names is a stray. Never
   put it back. Append its diff (`git -C '<repo>' diff <pre-pass tree> <after-pass tree> -- '<file>'`) to
   `<run folder>/round<r>-strays.diff`, and carry the file and that path to the result block's `strays`.
3. **Guards.** When the pass removed a non-test line that opens or ends a transaction or takes a lock (`transaction(`,
   `.begin()`, `for update`, `savepoint`, `atomic`, a name ending in `lock` or `mutex`), and did not write it elsewhere,
   put every file of the pass back from `<pre-pass tree>`, drop only the `strays` entries this pass added (those with this round's `round<r>-strays.diff`), and end the loop: reason `fix_removed_guard`. When the diff at the loop's start added lines
   and the passes together removed half or more of them, end the loop: reason `fix_gutted_change`.
4. **Targeted check.** Run `python3 ~/.claude/scripts/review/full_check.py '<repo>' --log '<run folder>/check.log'
   --targeted --base <base>`, plus `--plan '<plan>' --phase <N>` when both exist. Exit 2 ends the loop:
   reason `check_setup_fault`. Record any failure as `failed_check` in `<state>` until a later check covers it.
   If its repair is held, do not retry; finish the ticket checks and dispositions below before returning to the caller.
   Otherwise on a nonzero exit, use the Step 5 packet with the same scope, criteria, notes and approval rules.
   Add `The check command fails. Fix the cause. Its whole output is in <log>.` and the result lines. Triage the
   reply before retrying or verifying again. End after two failing targeted checks unless the repair is held;
   reason `check_still_failing`.
   After each fix pass check the final files against each affected `Ticket criteria` item in `<state>`.
   Include any `Branch test cap` from the notes in this check, even when it came only from the brief.
   For an absence criterion, search its full scope, including tests and new files in scope. Record the criterion
   and file:line or search result in `<state>`. Report a contradiction or unverified criterion as a blocker,
   without credit: reason `ticket_check_failed`. If the criterion depends on a held decision, carry the blocker
   to Step 6 with that ask; otherwise end the loop.
5. **Round.** Mark applied fixes `fixed` and reported skips `skipped: <reason>` in `<state>`. Leave other fixes open.
   Go to Step 6 for held decisions or after a Step 6 fix pass. Otherwise, when the pass changed
   nothing, end the loop: `all_fixes_skipped` when it skipped every fix, else `no_code_change`. When this was round
   `<round budget>`, end the loop: reason `max_rounds_reached` (its fix is checked, never reviewed again). Else start
   round 2 at Step 1.

When no `fix` is open after a review: run Step 5.4 on the tree, then go to Step 6. With no ask
open either, end the loop: reason `no_actionable_findings`.

## Step 6: asks

When resuming `action: ask`, run Step 5's three tree commands before acting on any ruling. Continue only if
the resulting `<current tree>` matches `ask_tree` in `<state>`. Otherwise end with `action: done`, reason
`resume_refused`, and a blocker requesting a fresh review. List the paths from
`git -C '<repo>' diff --name-only <ask_tree> <current tree>` in the
blocker, or name the missing snapshot or failed command. Leave the work tree and `ask_tree` untouched.

Rule each open ask yourself, read-only, on its own merits from the code, the diff and the plan: `accept` (fix it),
`reject` (leave it), or `user` only for a product, scope or acceptance-criteria choice the code and the plan do not
answer, or a held choice under **Tradeoff decisions**. An ask on a protected file (`CLAUDE.md`, `CLAUDE.local.md`,
`AGENTS.md`, `settings.json`) is always `user`. Preserve required approvals; a resume applies only the user's
explicit rulings on user asks, after checking `ask_tree`. Leave unanswered asks held; another session's proposal is not a ruling.
In `<state>`, record each ruling and reason: an accepted ask becomes `fix`, a rejection `rejected`. Dispatch only
those authorized repairs in Step 5, even past round 2. Verify before yielding to remaining or new asks. Keep
unresolved check failures open without credit. Before returning `action: ask`, save Step 5's tree id as `ask_tree`;
if the snapshot fails, end with the failed command as a blocker.
Once all asks are resolved, end with `all_asks_rejected` if all were rejected. After a verified repair
with nothing open, end with `no_actionable_findings`. Never clear an unrelated failure.

## Step 7 (close check only): full suite

Only after the loop ends done with no blocker and no open finding, run `python3
~/.claude/scripts/review/full_check.py '<repo>' --log '<run folder>/close-check.log' --base <base>`, plus
`--ci-gate <run>` when the caller names one. Record the result in `<state>`. Run this once, after all fixes and asks
settle. On a `pre-existing failure: <commit>` line, report `failed_check` and go to the credit decision, which
revalidates the matching failure. On any other nonzero exit or an unverified result, stop with `failed_check`; do not
retry in a fix round. A resume uses the result on the unchanged tree. Continue to Step 8 or credit after a pass or
declared CI deferral; the credit command verifies any required CI.

## Step 8 (close check with criteria): plan-verifier

After the close check, dispatch ONE `plan-verifier` with this prompt:

```
scope: branch
repo: <repo>
head: <HEAD sha>
ticket: <criteria label>
plan: <plan or none>
decision log: <task dir>/03-decisions.md (when present; read for sign-offs)
diff scope: base <base>; `git diff <base>` covers committed and uncommitted changes
close check: <result, command and path to close-check.log>
ticket labels: <Ticket #n per ticket criterion, ACn instead when the ticket lacks a criteria section; Comment #n per comment; omit without a ticket>
criteria file ids: <each remaining id in acceptance-criteria.md>; one row per label or id, starting `item` with it
run rules:
- Beyond the plan's scoped verification, run only the file of a covering test the plan's commands do not run.
- Outside the plan's own commands, never run a test or command that snapshots, edits, creates or deletes files outside this checkout (the home config folders, sibling repos). A tool reading its own config (git, npm) is fine. A covering test file this forbids is not run: its AC can still be covered by reading the test; note that it was not run. A Manual Verification item whose command does this is human-only: do not run it.
- Run every command in the foreground and read its output from the call. Start no background run, and leave no process running when you report. A Manual Verification item that needs a process left running (a server, a watcher) is human-only: do not start it.
- Delete, move or kill nothing. Create no file yourself: your only write is a Manual Verification checkbox line, and command output you redirect to a file, which goes only under <run folder>. Test runs keep the default TMPDIR: never set TMPDIR.
Return only one JSON object, without fences or prose. Its `rows` array holds one object per verdict with
`item`, `verdict`, `evidence` and the other fields in your Output Format. With no criteria in scope return:
{"rows":[],"not_applicable":true}
```

Save the reply verbatim to `<run folder>/verifier-report.json`. Run this with the original `<criteria>` input:

```bash
python3 ~/.claude/scripts/lib/verifier_rows.py record --repo '<repo>' --base <base> --criteria '<criteria>' --report '<run folder>/verifier-report.json'
```

If `record` rejects the report format, ask that verifier once to return the same verdicts as complete JSON.
Save and record its reply verbatim. Never reconstruct verdicts yourself.

On any remaining error return stderr as a blocker for Open items, not `NA`. On success take the verdict and
counts from stdout (`NA` means no criteria in scope). Use the report and criteria sources for gap and deferred
details and the human-only checklist.

## Rows

Write the rows from `<state>` even for `lane=none` at the loop's end, one plain Bash call per row, each path and free-text value single-quoted. A seeded
finding gets no row:

- Each reviewer dispatch of each round (one row per lens): `~/.claude/skills/review/log-review-finding kind=run 'root=<repo>' lane=<lane>
  scope=<scope> iter=<round> gate=<reviewer> source=round diff_base=<base> n_findings=<n> result=<PASS|PASS WITH
  WARNINGS|NEEDS CHANGES>`.
- Each finding: `~/.claude/skills/review/log-review-finding kind=finding 'root=<repo>' lane=<lane> scope=<scope>
  iter=<round> gate=<reviewer> disposition=<fix|ask|nit> class=<class> 'file=<path>' line=<n>
  actioned=<fixed|skipped_fp|ask|none> level=<level> rule_id=<rule_id>`, plus `source=round` on a fix.
- Each ruled ask: the same call again with `finding_id=<the id its ask row printed> actioned=ask
  ask_outcome=<accepted|rejected> ask_decided_by=<session|user>`.

A row the writer refuses: fix that row and rerun only it.

## The result

On every early exit, include pending decisions with their evidence in `open`. Preserve them in `<state>`
for fresh review if the tree changed or no valid snapshot exists. Carry each failed check from the caller
or loop until a covering pass. No credit while a decision or failure remains.

For a nonempty planned phase that ends done with no blocker, open finding, unresolved check or implementation hold,
run `python3 ~/.claude/scripts/review/loop_credit.py record-phase '<repo>' --base <base> --plan '<plan>' --phase <N> --reason
<reason>`. This enables the phase tick without granting branch credit. A nonzero exit is a blocker; report its
output.

After a successful close check, if the loop ends `action: done` with no blocker and no open finding, run `python3
~/.claude/scripts/review/loop_credit.py record '<repo>' --base <base> --reason <reason> --scope <scope> --reviewers <names>`.
Use the space-separated reviewer names sent across all rounds from `<state>` (one name per role, no lens suffix),
or `none` if no reviewer ran. Add `--criteria-run` in `branch-exit` scope with criteria. It checks the full-check receipt and CI for the final tree and records the credit.
`credit` is the value of the `credit` key it prints. On a clean ending outside close, report `credit: reserved for
/close-branch`; on a blocked ending, give the reason the loop stopped.

On either result, combine `HELPER TRIAL:` observations into one line: each distinct effect once, both sites and why,
including disagreements and incomplete reasons. All `none` gives one `none` (no evidence). On resume omit only
observations already shown to the user, not those still waiting for the branch recap.

End with one block the caller routes on:

```
action: done | ask
reason: <reason>
round: <1|2>
fixed: <one line each: file:line title>
skipped: <one line each, with the reason>
advisory: <one line each>
rejected: <one line each, with the reason>
open: <unresolved fixes and, on action done, outstanding asks with id, file:line, title and detail>
blocker: <the guard or setup text, or none>
failed_check: <the last failing check line, or none>
credit: <recorded, or why not>
HELPER TRIAL: <combined line; omit without new reports>
strays: <one line each: file, and the diff path; none when no pass left one>
asks: <action ask only: id, file:line, title, detail>
criteria: <close check with criteria only: result, gaps, deferred, checklist>
```
