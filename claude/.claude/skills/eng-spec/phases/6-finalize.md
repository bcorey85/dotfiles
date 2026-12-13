# Phase 6: Architect finalization and acceptance criteria

15. **Continue the `architect` via `SendMessage`.** Send `03-decisions.md` **by path only** plus the instruction to produce the full plan per its Output
    Format.

    Attempt `SendMessage` first — never assume unreachable. Only on failure, re-dispatch fresh with brief verbatim + `02-research.md` + `03-decisions.md`.

    **Fullstack plans**: define the **API contract** (endpoints, methods,
    request/response shapes, status codes) in the backend sections and design
    the frontend sections directly against it in the same plan.

16. **Synthesize and save `<task dir>/spec.md`** (`<task dir>` = the task directory phase 1 step 3 opened). Read
    `~/.claude/skills/eng-spec/templates/spec-template.md` and use its format.

    - Apply **Scope warning** in `5-decisions.md` to the full design before
      saving it, even if Phase 5 was skipped. If revisions, draft criteria or
      coverage repairs reveal new costs, apply it before the next owner call
      or review dispatch, whichever comes first.
    - **`DESIGN GAPS` returned by an architect**: resolve each with the user in
      prose (step 14's rule holds), append it to `03-decisions.md` as a decision
      block, **then send the resolution back to that architect** and take its
      revised plan. Architects cannot edit files: get each changed section's
      full text and write it in yourself.
    - **Testability lint**, one question per Success Criteria line: could a reader of
      ONLY the plan decide it pass/fail (named command, output, or test)? A
      failure is UNDERSPECIFIED — resolve with the user like a `DESIGN GAP`, never
      left to the coder's reading. (Falsifiability is checked in step 16b.)
    - **Carry the counter-priming into `## Approaches Considered and Not Taken`**
      — the ruled-out approaches the architect actually named, each with its
      failure mode, and its own count where it named fewer than three. Never top
      the list up.
    - **Write `## Decisions` as one line per resolved block in `03-decisions.md`**:
      its number, the Choice, and the Trade-off only where it changes code. The
      full block stays in the ledger. If none exist, state why. Its
      `## Direction & Constraints` feeds `## Constraints`. Keep the ledger and
      research beside the spec.
    - **State each fact once.** A fact that a coder needs goes in one section,
      and other sections point to it. An edge case that a phase handles lives in
      that phase, not in a second list. A fact that only the user needs at the
      gate stays in its sibling file, named by path.
    - **Write `## Constraints` and `## External Contracts` yourself — both are mandatory.** Rules live in those sections' comments in the spec template; write with the template open, not from memory.
    - **Fullstack: weave, don't concatenate.** "Backend phases, then frontend
      phases" is the horizontal anti-pattern `plan-format.md` forbids. Interleave
      vertical slices, each one verifiable increment of user-observable behavior.
      Single-layer phases only when the work genuinely is.

    Write before step 16b, without a save question. After each write run
    `python3 ~/.claude/scripts/code/plan_check.py check <task dir>/spec.md`, then `spec_surfaces.py research <task dir>`
    and `spec_surfaces.py census <task dir>`, `--access` for an access or visibility rule, `--lock <guarded models>`
    for a lock or invariant rule (both in `~/.claude/scripts/code/`); exit 1: fix each line, rerun.

16b. **Dry-run the verification criteria** — two failure modes of the plan's
`#### Automated Verification:` commands survive reading. Resolve each with the user before Phase 7.

    - **Falsifiability run**: run
      `python3 ~/.claude/scripts/tools/criteria_dry_run.py <task dir>/spec.md`
      once. It runs every Automated Verification command of every phase against
      the pre-implementation tree and prints `CHECK <n> RED|GREEN|BROKEN|ENV|UNPARSED|CLOSING`
      plus `FLAG` lines. Clean RED is good; GREEN, BROKEN, ENV or UNPARSED lets the coder
      pass with no check running. CLOSING items are listed, not run.
      A `FLAG` is a criteria defect (a `pgrep -f` that matches its own shell, a count
      differing from the plan's code), except `environment failure` (ENV): install the
      missing tool or version, set the variable, or start the refused service,
      then re-run first. Pass `--skip <n>` for each command
      that writes.
    - **Criteria that read a file or a diff**: open the file and confirm it holds
      what the line looks for, and that the container or path is the one the
      phase changes. An `rg` over prose uses `-U` and `\s+`, or a wrapped phrase
      passes unseen.

16c. **Falsify the plan's factual claims against the tree.** Step 16b checks the
verification commands; this checks the assertions the plan reasons FROM. Run
these before Phase 7 and resolve every miss with the user like a `DESIGN GAP`.

    - **Counts and inventories** — every number the plan states about the tree
      (files, tests, rows, entries, views, measures, indexes) gets its producing command, run now; state returned vs claimed side by side.
    - **Names, spellings, and paths** — every identifier, token, flag, config
      key, and path the plan quotes gets one `rg` against the tree, or one
      `--help` for a flag.
    - **Tool and dependency behavior** — every claim about what a command, flag,
      or library version does gets its `--help` or a one-line run. So does the validator or parser each new value meets.
    - **Internal agreement** — any quantity the plan states in more than one
      place must agree everywhere, and a frozen literal must match every later assertion.
    - **Batch the probes** in at most TWO Bash calls: counts + names +
      tool-behavior, then the rest. Re-run an ambiguous result solo.
    - **Consumers of every changed member** — for each member, helper or rule
      whose SQL, name or wording the plan changes, `rg` its name across the whole
      repo (model, views, tools, tests, oracles, docs). Every hit is named in a
      phase or ruled out in one line. Count view-level description overrides:
      they restate or hide cube text.
    - **Predicates on nullable flags** — `rg` the plan's SQL for `= false`,
      `= true` and a bare `NOT` before a helper call. Each one on a warehouse
      boolean is written `IS [NOT] TRUE` or wrapped in `COALESCE`, since a CDC
      flag can be NULL where the source says false.
    - **Work the hooks will block** — `rg` phase bodies and change lists (not just `**File**:` lines) for hook-protected directories.
    - **Superseded deliverables** — check whether each phase's deliverable already landed on base while the spec was written. Re-building shipped work is a plan defect, not a merge conflict.

    STANDARD path: counts + names only; the rest run only on surfaces the architect flagged.

17. **If the ticket has behavioral criteria**, dispatch **`spec-criteria`**
with `00-ticket.md`, `03-decisions.md`, the saved `spec.md`, and the task directory.
It writes `<task dir>/acceptance-criteria.md` and returns the damage-path
questions it refused to default.

    Do not write the list yourself, and do not ask the architect to. Then rerun
    `plan check` on the spec (and after every edit to the list): it fails an `AC<n>` that is not
    that AC's id; write `ticket AC<n>` for the ticket's number.

    **Open the walk with a read-back.** In 15 lines or fewer, say what the
    system will do after this ticket, in the ticket owner's words: what goes in,
    what comes out, the rules that decide it, and what happens to data that
    already exists. Leave out files, phases and code terms. A correction
    resolves like a `DESIGN GAP`.

    **Then walk the draft with the user and take strikes and corrections.** They
    hold authority over every line: put damage-path questions to them in ONE turn — policy is the ticket-owner's call, never defaulted; "out of scope" is an answer (log under `## Direction & Constraints`); silence is not. **No Phase 7 before they respond.**

    **Coverage sweep, after the user signs off the list.** For each behavioral AC, name the phase whose `#### Automated Verification:` will produce a test for it. Prose text the LLM reads counts as behavior. An AC that only a `rg` check, a manual step or nothing covers gets one of two fixes: add a test-verified line to the owning phase, or move the AC to `## Manual only` with its reason. Report it as `coverage: <n> mapped, <m> fixed of <total>`.

Plan saved. Go to Phase 6.5 (fresh-eyes review + planning-lane log row) — carry `gaps` and `falsified` forward.
