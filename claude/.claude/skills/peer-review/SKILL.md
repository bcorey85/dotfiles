---
name: peer-review
description: Peer-review a PR, a colleague's or your own — orient first (intent, change map, risk surface), then a report-only tiered review (blocking / suggestions / nits), then an optional one-at-a-time walkthrough with discussion. Never edits code, never enters the fix loop.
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

1. **Report-only.** NEVER dispatch `/fix`, never edit files, never run the convergence loop, never log review metrics (that flywheel measures OUR loop).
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

Dispatch `code-reviewer` (no `model` with `+deep`; otherwise `model: "sonnet"`) and, in the same message, `docs-reviewer` (no `model`), each with:

- The worktree path as code root + exact changed-file list (never rediscover scope). >5 files → split on the largest natural boundary, parallel dispatch.
- PR description + ticket summary/AC when found, as intent context. (AC _reconciliation_ stays in 4b.)
- Existing review-thread locations from step 1, tagged: "already raised by another reviewer — do not re-report; note only if your disposition differs materially".
- Framing: "Report-only peer review of a colleague's PR. Label each finding `blocker`/`ask`/`fix`/`nit` with concrete failure scenarios; each `blocker` states its firing precondition (realistic inputs/state, else not blocking) and its reproduction (exact input, command, or sequence). No fixes follow." Do NOT include a category checklist — the agent defines its own calibration.

### 4b. Acceptance-criteria reconciliation (main agent, when a ticket was found)

While the reviewers run, reconcile each acceptance criterion against the full diff yourself (you hold the whole diff from orientation; per-reviewer scopes are partial). Per criterion, one verdict with evidence:

- **Met** — cite the file:line(s) that satisfy it
- **Partial** — what's covered, what's missing
- **Not addressed** — nothing in the diff touches it
- **Not statically verifiable** — needs a runtime check or author confirmation; say which

Unmet ≠ automatically blocking (may be a deliberate first slice) — but an AC the description _claims_ done and the diff doesn't deliver → surface prominently.

For each criterion, also answer peer:Q1 in `~/.claude/skills/_shared/severity-packs/peer.md`: can QA exercise it on a deployed build today, through the product?

### 4c. Surprise audit (always, before presenting findings)

This pass answers a different question — **"does this code do something a description-trusting reviewer would not expect?"** Runs on every full review, unasked; part of the first pass.

Main-agent, over the held diff + findings (no new dispatch). The frame is description-vs-operation, not more category sweep:

- **Hidden runtime dependencies** — a feature that silently hinges on something the description never mentions (a browser tab being open, a specific caller, an external timer).
- **Silent / permanent failure modes** — paths where a transient error, a swallowed exception, or an ordering choice (e.g. state written _before_ a best-effort side effect) loses data or work with no retry and no signal.
- **Scope surprises** — a limit, cap, default, or deletion that's broader or narrower than the description implies.
- **"Technically conforms but sharper than implied"** — edges meeting AC on paper while behaving in ways the author likely didn't intend discovered.

**Verify every candidate against the worktree first** — read enclosing code, check for the assumed-absent guard/retry, confirm cap scope. Not optional.

Merge survivors into step 5's tiers tagged `(surprise-lens)` (Blocking ones state preconditions, as in step 4). Drop refuted candidates silently.

### 4d. Verify every finding (always, before step 5)

Every finding goes to the user only after you check it yourself in the worktree: each reviewer finding, each AC verdict, your own surprise-lens findings, and your read of each prior-reviewer thread. A reviewer's report is a claim, not evidence.

For each one:

- Read the cited lines and the code around them. Look for a guard, test, doc or PR-body line that already answers it.
- For a question that the source settles (Centerbase, the ticket, the PR body, a rule file), read the source and settle it. Ask only what the source leaves open.
- Check each number and count the finding states.
- Set a verdict: **CONFIRMED** (keep), **REFUTED** (drop it, and list it in one line under "Dropped after checking"), or **PLAUSIBLE** (keep it as a question and name what would settle it).

Downgrade a finding whose effect turns out smaller than the reviewer said. Never present an unchecked finding.

Then grade every survivor, your own included, by `~/.claude/skills/_shared/severity-core.md` and its pack, and pass it through `~/.claude/skills/_shared/severity-packs/peer.md`. A finding on its drop floor is not presented; a reroute goes under "Questions for you".

### 5. Present findings, tiered

**Never a markdown table for a finding** — terminals collapse wide tables. One finding = short heading + prose. Tables only where every cell is a few words.

```
## Peer Review — PR #<n>: <title>

### Acceptance criteria — <KEY> (when a ticket was found)
| Criterion | Verdict | Evidence |     <- short cells only

### 🔴 Blocking (`blocker`)

**1. `path/file.ext:409-427` — <≤10-word title>**
<1-3 sentences: what's wrong, the concrete failure it produces, and the precondition that makes it fire. Cite file:line inline.>

### 🟠 Questions (`ask`)

**2. `path/file.ext:146-159` — <title>**
<1-2 sentences of context, then the question the author has to answer, as a question.>

### 🟡 Suggestions (`fix`, non-blocking)

**3. `path/file.ext:88` — <title>** <one sentence.>

### ⚪ Nits (`nit`)

**4. `path/file.ext:12` — <title>** <one clause.>

### Questions for you (not for the author)
**5. <title>** <the unmeasured fact or decision only the user can settle.>

### Already raised by others
| Author | File:Line | Overlaps finding # |
```

Suggestions/nits: one line each. No `Issue:`/`Failure scenario:` labels — the table in disguise; fold into prose.

Number continuously across tiers. Then **offer the next step** (two options):

- **Walk through the findings** — one at a time, with discussion; proceed to step 6.
- **Done for now** — stop; the user acts on the findings as-is.

(`+comment` stays a re-invocation modifier, not a menu option.)

### 6. Walkthrough (on "walk through")

One finding per turn, tier order, blocking first. **Never batch.** Before each, jump the user's editor to its anchors with `nvim-jump` (`~/.claude/skills/_shared/nvim-jump.md`; main-checkout path, not worktree). Replies are conversation, not menu selection.

Before presenting each: read enclosing function + callers in the worktree (LSP; `rg` fallback — no installed deps there) and check for an elsewhere-guard. Then finding + concrete failing input + verdict:

- **CONFIRMED** — the trace from input to wrong behavior, quoting lines.
- **REFUTED** — quote the guard/invariant that makes it impossible. Say it plainly.
- **PLAUSIBLE** — reachable but depends on state you can't verify statically; say what would settle it (a test to run, a question to ask the author).

End each by asking: continue, drop, or stop. Track done/dismissed/comment-wanted for step 7. Dismissed = dropped, not re-argued.

The user can also name numbers (`walk 1 3 5`) to walk a subset, or type `next` / `stop` at any point.

### 7. Wrap up

- `+comment`: draft one GitHub comment per comment-marked finding (never dismissed; describe, suggest, don't command; PLAUSIBLE as questions). No niceties or human-sounding filler: no thanks, greetings, praise, sign-offs, or softeners ("Thanks for this", "Nice work", "Just a thought"). Start each comment and the review body with the substance. Show full draft; after explicit approval, post it as one review per step 8.
- `own-branch` only: each `blocker`, `ask` or `fix` the user kept as a real defect (not dismissed, not REFUTED) got past the loop's gates. Invoke `/escape` once per defect with `stage_found=peer-review`. Skip nits, and code the branch never sent through the loop. A `teammate` run logs no escape.
- Always: `git worktree remove "${TMPDIR:-/tmp}/peer-review-<number>" --force` and confirm removal.

### 8. Post the approved comments (`+comment` only)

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
