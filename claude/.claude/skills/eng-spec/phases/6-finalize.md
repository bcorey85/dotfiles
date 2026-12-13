# Phase 6: Architect finalization and acceptance criteria

15. **Continue the `architect` via `SendMessage`.** Send `03-decisions.md` by path only.
    Request the full plan per its Output Format, leaving interchangeable implementation details to the coder.
    Only on failure, re-dispatch fresh with the verbatim brief, `02-research.md` and `03-decisions.md`.

    **Fullstack:** design the frontend against the same plan's backend API
    contract (endpoints, methods, request/response shapes, status codes).

16. **Synthesize and save `<task dir>/spec.md`.** Read and follow both
    `~/.claude/skills/eng-spec/templates/spec-template.md` and `~/.claude/skills/_shared/plan-format.md`.

    - Apply **Scope warning** in `5-decisions.md` before saving the full design,
      even after skipping Phase 5. Reapply on new costs from revisions, criteria
      or coverage repairs before the next owner call or review dispatch.
    - **`DESIGN GAPS`**: resolve each with the user in prose per step 14, append
      its decision block to `03-decisions.md`, then return the ruling to that
      architect. Get revised sections in full and write them yourself.
    - **Testability lint:** can a reader decide each Success Criterion from the
      plan alone (command, output or test)? Resolve underspecification with the
      user as a `DESIGN GAP`. For behavioral checks ask: would a real regression
      fail and an equivalent rewrite pass? Replace misleading checks before sign-off.
    - `## Approaches Considered and Not Taken`: only the architect's rejected
      approaches and failure modes. Include their count if under three; never pad.
    - `## Decisions`: one line per resolved block (number, Choice, code-affecting
      Trade-off). Explain an empty list. Keep research and ledger beside the spec.
    - State facts once. Put edge cases in their owning phase, user-only facts
      in sibling files. Refer back by path.
    - Write `## Constraints` (including `## Direction & Constraints` from the ledger)
      and `## External Contracts` yourself with the template instructions open.
    - Slice fullstack work vertically by verifiable user behavior. Reserve
      single-layer phases for single-layer work.

    Save without asking. After each write run `python3 ~/.claude/scripts/code/plan_check.py check <task dir>/spec.md`,
    then `python3 ~/.claude/scripts/code/spec_surfaces.py research <task dir>` and
    `python3 ~/.claude/scripts/code/spec_surfaces.py census <task dir>`
    (`--access` for access/visibility, `--lock <guarded models>`
    for locks/invariants). Exit 1: fix each line and rerun.

16b. **Dry-run verification.** Resolve defects with the user before Phase 7.

    - Run `python3 ~/.claude/scripts/tools/criteria_dry_run.py <task dir>/spec.md`
      before implementation and after changing verification commands. Pass
      `--skip <n>` for each writing command. CLOSING is listed only.
      Expect meaningful RED for new behavior. Resolve every GREEN with the user:
      for retained behavior explain which regression the existing check catches.
      Resolve BROKEN, UNPARSED and every `FLAG`. For ENV first correct the
      environment (tool/version, variable or service) and rerun.
    - For file/diff criteria, open the target. Confirm the content and that the
      phase changes that path or container. Use `rg -U` with `\s+` for wrapped prose.

16c. **Falsify factual claims before Phase 7.** Resolve misses as `DESIGN GAPS`.
    STANDARD checks counts and names everywhere, the rest only on architect-flagged
    surfaces. Batch in at most two Bash calls (first three bullets, then remainder);
    rerun ambiguous probes alone.

    - Counts and inventories: run each producing command; show actual beside claimed.
    - Names, spellings and paths: `rg` every quoted identifier, token, key, flag
      and path against the tree (`--help` also works for flags).
    - Verify command, flag and library-version behavior and each new value's
      validator/parser with `--help` or a one-line run.
    - Reconcile repeated quantities and check later assertions against frozen literals.
    - For every member, helper or rule changing SQL, name or wording, `rg` its
      name repo-wide. Assign each hit to a phase or exclude with a one-line reason.
      Count view description overrides that restate or hide cube text.
    - `rg` plan SQL for `= false`, `= true` and bare `NOT` before helper calls.
      Use `IS [NOT] TRUE` or `COALESCE` on warehouse booleans: CDC can turn false into NULL.
    - `rg` phase bodies and change lists for hook-protected directories.
    - Check each deliverable against current base. Rebuilding shipped work is a plan defect.

17. **If the ticket has behavioral criteria**, dispatch `spec-criteria` with `00-ticket.md`, `03-decisions.md`,
    saved `spec.md` and the task directory. Only that agent drafts `acceptance-criteria.md`
    and returns unresolved damage-path questions. Rerun `plan check` now and after
    each criteria edit. `AC<n>` refers to that file; use `ticket AC<n>` for ticket numbering.

    **Read back** inputs, outputs, rules and effects on existing data in the
    owner's words (≤15 lines; no files, phases or code terms). Resolve corrections
    as `DESIGN GAPS`.

    **Walk the draft with the user.** Take strikes and corrections on every line.
    Ask all damage-path questions together. Require explicit ticket-owner rulings,
    never defaults or silence. Log out-of-scope rulings under `## Direction & Constraints`.
    No Phase 7 before owner sign-off.

    **Coverage sweep after sign-off.** Map each behavioral AC (including prose
    the LLM reads) to a phase's `#### Automated Verification:` test. For grep-only,
    manual or missing coverage, add a test-verified line or move the AC to
    `## Manual only` with its reason. Report `coverage: <n> mapped, <m> fixed of <total>`.

Carry `gaps` and `falsified` into Phase 6.5 (fresh-eyes review and planning log).
