# Claude Code toolkit

Agents, skills, hooks, and rules for Claude Code. Stowed to `~/.claude/`.
Why the agents have this shape: [docs/agent-evals.md](../../docs/agent-evals.md).
How the toolkit itself gets better: [docs/improvement-loop.md](../../docs/improvement-loop.md).

## Telemetry: off by default

Nothing in this toolkit records anything until you opt in. That covers two
parts:

- **Toolkit logs:** agent use, skill use, escapes, scans, gate blocks, and the
  ledger rows `spec_run`, `review_metrics` and `review_scope`. They are
  written only when `CLAUDE_TOOLKIT_TELEMETRY=1` is set. They never leave
  your machine.
- **The ledger:** Claude Code's own OpenTelemetry, received by `ledger`. The
  `SessionStart` hook runs `ledger hook session-start` only when `ledger` is
  on your PATH, and exits 0 silently when it is not.

Off, the toolkit works the same: gates, reviews and their output still run.
The deferred-findings queue (the ledger's `review_finding` and `review_run`
rows) is workflow state, not telemetry, so it is always written. The
three generated security gates have their own logging opt-in and ignore
this switch.

What it is for: measuring the toolkit, so its parts earn their cost. The
logs and the ledger answer:

- Where a tool call's time goes: approval, classifier, hooks, the run itself.
- What each agent, skill and model costs in tokens.
- Which review gates find issues that later get fixed, and which get dismissed.
- Which agents and skills go unused.

Those answers decide what gets tuned or cut here.

To opt in on your own machine:

1. Toolkit logs: add `export CLAUDE_TOOLKIT_TELEMETRY=1` to `~/.zshrc.local`,
   which stays out of git. Remove it to opt out.
2. The ledger: install `ledger` from [agent-ledger](https://github.com/bcorey85/agent-ledger)
   (private for now): `cargo install --path . --locked` in a clone.
3. Run `ledger init --machine <name>`. The data stays in a local git repo.
   To back it up, add `--remote <url>` pointing at a private repo you own.
4. Add these lines to `~/.zshrc.local`:

   ```sh
   export CLAUDE_CODE_ENABLE_TELEMETRY=1
   export OTEL_LOGS_EXPORTER=otlp
   export OTEL_METRICS_EXPORTER=otlp
   export OTEL_EXPORTER_OTLP_PROTOCOL=http/json
   export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:24318
   export OTEL_METRICS_INCLUDE_VERSION=true
   export OTEL_METRICS_INCLUDE_ACCOUNT_UUID=false
   ```

5. Open a new shell, then start Claude Code.

The receiver listens on loopback only. The ledger keeps allowlisted metadata:
no prompts, tool input or output, paths or commands.

## Ticket lifecycle, end to end

```
/triage → /eng-spec → /clear → /code (per phase: read queue → stage → /commit)
        → /close-branch → /commit → PR → /adr <plan folder> → adr_flow.py status <plan folder>
```

Small work skips the spec: `/triage` routes XS–M tickets directly to `/code`.
A bug with an unknown cause goes to `/debug` first, then back to `/triage`.

### 1. `/triage <TICKET>` — size and route

Read-only. It pulls the ticket (`/pull-ticket`), bounds the surface in 8 tool
calls or fewer, and prints an LoE bucket (XS–XL or `?`) plus the route:
`/eng-spec` with a depth (STANDARD or DEEP), `/code`, or `/debug`. It never
designs. If no ticket exists for L/XL work, it offers `/create-ticket`.

### 2. `/eng-spec <TICKET>` — plan, never implement

Create the branch first (`TICKET-NUM-desc`). `/commit` refuses to run on
master. All artifacts persist in `docs/plans/<slug>/`.

| Phase       | What happens                                                                                               | Agents                                                                           | Artifact                            |
| ----------- | ---------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- | ----------------------------------- |
| 1 Ticket    | Resolve the input                                                                                          | —                                                                                | `00-ticket.md`                      |
| 2 Research  | Goal-blind research. The research agent never sees the ticket                                              | `goal-blind-researcher` → `spec-questions` → `spec-leak-check` → `spec-research` | `01-questions.md`, `02-research.md` |
| 3 Scope     | Pick the depth: GO-LEAN, STANDARD, or DEEP                                                                 | —                                                                                | —                                   |
| 4 Explore   | Architects explore. No design yet                                                                          | `backend-architect`, `frontend-architect`                                        | —                                   |
| 5 Decisions | You resolve each design decision, one at a time                                                            | —                                                                                | `03-decisions.md`                   |
| 6 Finalize  | Architects finalize (backend first, then frontend with its contract). Planning checks. Acceptance criteria | architects, `spec-criteria`                                                      | `spec.md`, `acceptance-criteria.md` |
| 6.5 Review  | Fresh-eyes plan review. STANDARD 1 round, DEEP 2 rounds                                                    | `plan-reviewer`                                                                  | repairs to `spec.md`                |
| 7 Handoff   | Stop. Print the `/code` command                                                                            | —                                                                                | —                                   |

GO-LEAN skips phases 4 and 5. Research always runs before design.

Commit the plan directory here if you want it on the branch before code starts.

### 3. `/clear`, then `/code docs/plans/<slug>/spec.md` — one phase at a time

Each phase runs this sequence:

1. `coder` implements the phase and writes its tests.
2. the review loop script runs review → fix until it converges: `code-reviewer`, which
   covers correctness, security, query cost and structure.
3. Phase gates: drift gate, then `test-intent-reviewer` (when tests changed).
4. `/stage` stages the mechanical SAFE tier and orders the rest as a read queue.
5. The phase line in `## Phase Status` is checked off.

Then the phase boundary:

- **Stop for sign-off**: phase 1, `(risk: high)`, any gate exception, and the
  last phase. Read the queue, run the human-only checks, `git add` what you
  read, then `/commit`. Confirm to start the next phase.
- **Auto-advance**: `(risk: low)` phases with all gates green. Commit at the
  next stop.

`/commit` drafts the message from the staged diff, scans for secrets, commits,
and pushes. It never stages. `git-discipline-gate` denies a `git push` or
`gh pr create` whose HEAD changed code after the last converged review of
that repo. It also denies a `git push` that the gate can place and that sends the checked-out branch while that
branch holds an unruled phase ask, unless the open batch holds a user-only ask (a note instead); `gh pr create` and
a push after a `switch` or HEAD-moving `checkout` earlier in the same command and folder are not checked for asks. A lone plain
`git push` of one branch whose commits, none a merge, each change only notes paths passes.
With the suites-on-GitHub setting on, a lone plain `git push` to `origin` of a linked worktree's own lane branch passes the review check too, unless the branch is main, master, origin's default or a never-exempt branch; the ask check still applies.

### 4. Closing phase — after the last `/code` phase

`/close-branch` runs the whole closing pass once: scripts, four report-only reviewers on the branch diff, one coder
that fixes every finding, a gate on the fix diff, then a coder round for the gate's findings, then the recap sheet.

Read the residue queue, stage it, then `/commit`.

### 5. The PR, then `/adr`

Open the PR yourself. Then `/adr <plan folder>` collapses the task directory
into a decision record; `/commit` lands it on the open PR's branch. Run
`adr_flow.py status <plan folder>`: `adr: done` ends the branch.

### After merge

If a defect got past the gates, log it with `/escape`. `/audit review`
aggregates the escapes.
