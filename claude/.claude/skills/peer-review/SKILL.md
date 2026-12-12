---
name: peer-review
description: Peer-review a colleague's PR or your own for acceptance criteria, maintainability and critical omissions. Report only, with an optional walkthrough. Never edits code or enters the fix loop.
allowed-tools:
  [
    Agent,
    Bash,
    Read,
    Write,
    Glob,
    Grep,
    LSP,
    Skill,
    mcp__jira__getJiraIssue,
  ]
---

# Peer Review

Assist a human peer review of a PR: a colleague's, or the user's own branch before others read it. Two hard differences from `/review`:

1. **Report-only.** NEVER dispatch `/review` or a coder, never edit files, never run the convergence loop, never log review metrics (that flywheel measures OUR loop).
2. **Orientation before judgment** — what changed and why, before any finding.

## Modifiers

- `+deep` — dispatch `code-reviewer` with no `model`, so its frontmatter's Opus pin applies. For security-sensitive, concurrent, or architecturally complex PRs.
- `+comment` — after the walkthrough, draft GitHub review comments and post ONLY after the user approves the exact text. Without it, nothing ever leaves the terminal.
- `+ephemeral` — skip the vault save below.

## Persist orientation to vault (default — `+ephemeral` skips)

After step 3, save the orientation block to `<vault>/orientations/<yyyy-mm-dd>-<repo>-pr<number>.md` (`$VAULT_DIR` else `~/vault`) + capture line via `~/.local/bin/note`. Same-day re-review overwrites. Findings are NOT saved — they belong to the PR thread.

## Instructions

### 1. Resolve the PR

Arg is a PR number, URL, or head branch. Resolve with `gh pr view <arg> --json number,title,body,author,baseRefName,headRefName,url,additions,deletions,changedFiles,statusCheckRollup,isDraft`. No arg → the current branch's PR; if none, ask the user which PR.

Set `caller`: `own-branch` when the PR author's login equals `gh api user --jq .login`, else `teammate`. Log the run once:

```bash
if "$HOME/.claude/scripts/telemetry/telemetry_enabled.sh" 2>/dev/null; then
  jq -cn --arg caller "<own-branch|teammate>" '{skill: "peer-review", caller: $caller}' \
    | "$HOME/.claude/scripts/telemetry/append-jsonl-row" review_scope >/dev/null || true
fi
```

Fetch existing review activity (for dedup in step 4):

```bash
bash "$(dirname "$CLAUDE_SKILL_DIR")/pr-comments/fetch-pr-comments" <number>
```

Then fetch the Jira ticket per `~/.claude/skills/_shared/jira-ticket.md` (read it) — **optional-ticket caller**: key from head branch, then title, then body; no key/MCP → note "reviewing without ticket context" and continue. Keep acceptance criteria verbatim (drives 4b).

### 2. Materialize the head without touching the working tree

Never `gh pr checkout` in the main tree, never stash. Use an isolated worktree:

```bash
git fetch origin "pull/<number>/head"
git worktree add "${TMPDIR:-/tmp}/peer-review-<number>" FETCH_HEAD
```

All file reads during review happen in the worktree. Compute the diff with `git diff "origin/<baseRefName>"...FETCH_HEAD` (name-only first for the file list, full diff for review). Remove the worktree in step 7 even on early exit.

### 3. Orientation (no judgment yet)

Present, in this order:

- **Intent vs diff**: PR + ticket claim, one line — then whether the diff matches. Drift is an observation, not a finding.
- **Ticket**: key, status, acceptance criteria verbatim (or "no ticket context" + why). Already-Done ticket → say so (follow-up or mislink).
- **Change map**: files by purpose, one line each, in **reading order** (core → callers → tests/config). Note the 1–3 files where the real change lives.
- **Risk surface**: only what's present — migrations, auth/permissions, public API or contract changes, concurrency, deleted code/guards, dependency bumps, config defaults flipped.
- **State**: CI status, draft/ready, who has already reviewed and how many open threads.

Then proceed directly to the full review (step 4) — no gate, no prompt.

### 4. Dispatch the review

Read `~/.claude/skills/_shared/severity-packs/peer.md` before dispatch.

Dispatch `code-reviewer` (no `model` with `+deep`; otherwise `model: "sonnet"`) and, in the same message, `docs-reviewer` (no `model`), each with:

- The worktree path as code root + exact changed-file list (never rediscover scope). >5 files → split on the largest natural boundary, parallel dispatch.
- PR description + ticket summary/AC when found, as intent context. (AC _reconciliation_ stays in 4b.)
- Existing review-thread locations from step 1, tagged: "already raised by another reviewer — do not re-report; note only if your disposition differs materially".
- Framing: "Report-only peer review. Use `~/.claude/skills/_shared/severity-packs/peer.md` after grading. For a blocker, give the precondition and exact input or steps that reproduce it. No findings is a valid result."

### 4b. Check the ticket and PR claims (main agent)

While the reviewers run, check the PR's claims against the full diff (peer:Q2). When there's a ticket, answer peer:Q1 for each AC and give one verdict with evidence:

- **Met** — cite the file:line(s) that satisfy it
- **Partial** — what's covered, what's missing
- **Not addressed** — nothing in the diff touches it
- **Not statically verifiable** — needs a runtime check or author confirmation; say which

Distinguish a deliberately deferred AC from a missing behavior the PR claims to deliver.

### 4c. Check the whole change

Across reviewer boundaries, trace changed behavior from a real caller through the result or stored state. Check what happens on a normal failure, including a failed external call. Look for decisions the next maintainer must now change in multiple places.

### 4d. Verify before reporting

Verify each claim yourself in the worktree, including AC verdicts and prior threads. Read the cited lines, callers and guards. Check counts and look for a test, contract or ticket decision that settles the question. Drop refuted claims silently.

Grade what holds by `~/.claude/skills/_shared/severity-core.md` and the matching pack in `~/.claude/skills/_shared/severity-packs/` (`code.md` for behavior and docs, `smell.md` for structure, `test.md` for tests). Then apply the peer pack before presenting anything, regardless of source or severity.

### 5. Report the review

Answer these three questions. Use a short table only for ACs.

1. **Acceptance criteria** — one row per AC: verdict, `file:line` evidence or missing behavior, and how QA can exercise it. Without a ticket, state the limitation and check the PR's stated intent.
2. **Maintainability** — for each, name the next change and the work or risk this structure adds.
3. **Critical omissions** — for each, name the entry point, triggering input or event, and the concrete consequence.

Number findings across the report, blockers first within each section. Give each once, in short prose with a `file:line` anchor. Put any question beside the finding it affects. Link an existing thread instead of repeating its comment.

If nothing warrants a comment, give the AC verdicts, say so and go to step 7. Otherwise offer **Walk through the findings** (step 6) or **Done for now** (step 7).

### 6. Walkthrough (on "walk through")

One finding per turn, blockers first. **Never batch.** Before each, jump the user's editor to its anchors with `nvim-jump` (`~/.claude/skills/_shared/nvim-jump.md`; main-checkout path, not worktree). Replies are conversation, not menu selection.

Recheck the evidence with the enclosing function and callers in the worktree (LSP; `rg` fallback). Withdraw a refuted finding and skip it in step 7. Otherwise show the trace, AC gap or maintenance cost.

End each by asking: continue, drop, or stop. Track done/dismissed/comment-wanted for step 7. Dismissed = dropped, not re-argued.

The user can also name numbers (`walk 1 3 5`) to walk a subset, or type `next` / `stop` at any point.

### 7. Wrap up

- `+comment`: draft one GitHub comment per comment-marked finding (never dismissed; describe, suggest, don't command). No niceties or human-sounding filler: no thanks, greetings, praise, sign-offs, or softeners ("Thanks for this", "Nice work", "Just a thought"). Start each comment and the review body with the substance. Show the full draft; only after explicit approval prepare one review per step 8.
- `own-branch` only: each `blocker`, `ask` or `fix` the user kept as a real defect (not dismissed, not REFUTED) got past the loop's gates. Invoke `/escape` once per defect with `stage_found=peer-review`. Skip nits, and code the branch never sent through the loop. A `teammate` run logs no escape.
- Always: `git worktree remove "${TMPDIR:-/tmp}/peer-review-<number>" --force` and confirm removal.

### 8. Post the accepted comments (`+comment` only)

The agent never posts: `bash-safety-gate` blocks every mutating `gh api` call, and `gh pr review` cannot attach inline comments. Posting is always the user's `!` command; never wrap it in a script or alias that slips past the gate.

1. Resolve the PR number and head SHA (`gh pr view <arg> --json number,headRefOid,url`) and the repo slug (`gh repo view --json nameWithOwner --jq .nameWithOwner`).
2. Write the payload with the Write tool to `<scratchpad>/review-<pr>.json`:
   `{"commit_id": "<headRefOid>", "event": "COMMENT", "body": "<scope questions and anything with no single anchor line>", "comments": [{"path": "<repo-relative>", "line": 42, "side": "RIGHT", "body": "..."}]}`
   - `event` is `COMMENT` unless the user said approve or request changes.
   - `line` is the head-file line (`side: RIGHT`); use `side: LEFT` only on deleted lines (old-file numbering). A range adds `start_line` (and `start_side`).
   - A finding whose line sits outside every diff hunk: anchor it to the nearest changed line that expresses it, or move it to `body`. Never drop it.
3. Validate: `bash "$CLAUDE_SKILL_DIR/check-anchors" <pr> <scratchpad>/review-<pr>.json`. Non-zero → fix the payload and re-run. A stale head means the PR was pushed since drafting: re-read the anchors at the new head and show the user any comment whose code changed.
4. Hand the user one line: `! gh api -X POST repos/<owner>/<repo>/pulls/<pr>/reviews --input <scratchpad>/review-<pr>.json`
5. After it runs, confirm with a GET only: `gh api repos/<owner>/<repo>/pulls/<pr>/reviews/<review-id>/comments --jq length` (the id is in the POST response). Report the review's `html_url` and whether the inline count matches the payload.

## Arguments

$ARGUMENTS
