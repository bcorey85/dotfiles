# Review loop: no backend suite for a frontend diff, and a caller switch that skips the full-check gate

Scripts live in `claude/.claude/scripts/`; tests in `tests/scripts/`, paths from `tests/scripts/toolkit_paths.py`.

## Scope

- In: `code/check_discovery.py`, `review/full_check.py`, `review/full_check_gate.py`, `review/review_loop_main.py`,
  `review/review_loop_prompt_file.py`, `review/review_launch.py`, `code/code_review_start.py`,
  `lib/full_check_receipt.py` (docstring only), and their tests.
- Out: skill and agent prompt text; `review/review_fix.py` and `review/review_loop_script.py` (at or near 1000 lines).

## Phase Status

- [x] Phase 1: a frontend diff with plan docs runs no backend part (risk: low)
- [x] Phase 2: `--skip-gate full-check` turns the loop's full check off and records it as skipped (risk: medium)

## Phase 1: a frontend diff with plan docs runs no backend part

Bug: `check_discovery.parts_to_run` ends `return selected or parts`. When the changed paths name only package-kind
paths and the repo has no root package part (a frontend in a subfolder, its package.json not at the root), `selected`
is empty and every part runs: the Python part, so Django's `manage.py test`. Also the notes paths a repo declares in
`.claude/notes-paths` are not read (`is_notes_path(path, ())`), so a plan doc outside docs/ widens the check to every
part.

1. `parts_to_run`: a change with source kinds that match no existing part runs no guessed part (the repo's own test
   command part still runs). A change of notes paths only still runs every part.
2. `discovered_parts`: read the declared notes paths with `notes_paths.committed_notes_list(repo_dir)`; a bad list
   prints its errors on stderr and uses no entries.
3. Update the module and function docstrings and the existing test that pinned the old fallback.

#### Automated Verification

- `tests/scripts/test_check_discovery.py`: a Django repo with `frontend/package.json` and a change of
  `frontend/src/App.tsx` plus `docs/plans/x/plan.md` discovers no command; a declared notes path beside a frontend
  file does not widen the check.

## Phase 2: `--skip-gate full-check` turns the loop's full check off and records it as skipped

1. `review_loop_prompt_file.py`: header key `skip-gates: <gate>, <gate>`, `FULL_CHECK_GATE = "full-check"`,
   `SKIPPABLE_GATES`, and `header_skipped_gates(header)` that raises PromptFileError on an unknown name.
2. `review_launch.py` and `code_review_start.py`: `--skip-gate <gate>` (choices `SKIPPABLE_GATES`) writes the header
   line and is kept for a detached child.
3. `full_check.run(..., skipped=False)`: runs no command, writes a satisfied receipt and returns the named result
   `NOT_RUN_CALLER_SKIPPED`.
4. `full_check_gate`: the loop passes `skipped` when `full-check` is in its skipped gates; lint still runs; the packet's
   `full_check` reads the skipped result.

#### Automated Verification

- A loop run with a `skip-gates: full-check` header runs no check command, its packet's full check reads
  `not run (skipped by the caller)`, and it returns its packet; an unknown gate name stops with the header error.

## Plan Deviations

- Phase 2 also carries the two rejected Phase 1 asks (own named result `NOT_RUN_NO_PART` in full_check.py for a discovered check narrowed to no part, no "add a Quality check line" note, satisfied receipt; check_discovery.py docs): user instruction on resume of /code, 2026-11-27. Serves Phase 1 AC1; full_check.py is in Phase 2 scope.
- ruling, session (orchestrating /code session), 2026-11-27: PLAN-IMPACT that skills (review/SKILL.md, code/SKILL.md) do not pass `--skip-gate` stays unapplied; the plan's Scope puts skill text out, and AC2 names only the two launch scripts.
- ruling, session (lane session), 2026-11-27: /verify-branch ask accepted: a frontend path under a folder with a non-root package.json (JSON, HTML, lock and config files too) counts as the package kind only; serves Ticket #1.
- ruling, session (lane session), 2026-11-27: /verify-branch ask accepted: a caller-skipped receipt counts only for the review loop's hand-back gate; every other reader treats the tree as not checked.
- ruling, session (lane session), 2026-11-27: /verify-branch PLAN-IMPACT that close-branch/SKILL.md's fallback does not fire on `not run (the change touches no part of the discovered check)` stays unapplied (skill text is out of Scope); reported to the orchestrating session as an open item.
- ruling, session (agent-evals-6b), 2026-11-27: AC3's 2 failures in tests/scripts/test_review_fixes.py do not count against this branch: origin/master 3196c9811 fails the same 2 and the branch touches neither file.
- ruling, session (agent-evals-74), 2026-11-28: the v3 branch-wide /verify-branch ask that review/SKILL.md and code/SKILL.md pass `--skip-gate` stays out of this branch per the 2026-11-27 Scope ruling; queued as agent-evals item review-and-code-skills-pass-skip-gate-on-a-resumed.
