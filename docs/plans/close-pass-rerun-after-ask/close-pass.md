## Branch recap — dotfiles @ fix/close-pass-rerun-after-ask

`verify-log` refuses a `done` row for a close pass whose criteria boxes are open. A /code run that ticked the close pass cannot end without a `/close-branch` call in that run, or with a counted criteria box open. Base f5f5bd98f.

### Change map

At d0b8d2d99 against base f5f5bd98f, before the merge into weekend-toolkit-fixes-v3: 28 files, +1699 -46: `lib/close_pass_boxes.py` (new, 72), `lib/fork_close_pass.py` (new, 194), `review/verify-log` (+38), `lib/fork_review.py`, `lib/loop_transcript.py`, `lib/plan_format.py`, `lib/script_utils.py`, `lib/unread_overwrite.py`, `code/coder_gate.py`, `code/fork_children.py`, `gates/staged_claim_gate.py`, one owner line in `scripts/CLAUDE.md`, two change notes, six test files and the helper `toolkit_paths.py`.

### Close pass

- code-reviewer: PASS, no finding.
- smell-reviewer: 2 nits, both fixed. Sweep finding (five stderr prints): shown wrong, the plan requires them.
- test-intent-reviewer: 18 WEAK, all fixed. 0 CULL, 0 REQUIRES-MUTATION.
- plan-verifier: Ticket #1 and AC1 to AC8 covered. Phases 1 and 2 done.
- Gate round 1: FAIL (incident fixture unfixed, 5 low). Round 2: PASS, 2 nits, both fixed.
- Full check: not run here (the caller passed `--skip-gate full-check`). Test run: 521 tests in 8 test files (the branch changes 6 test files), 0 failed; lint clean.

### Criteria changes

- Finished-pass clause of the Done when narrowed to a pass whose boxes are ticked: ruled by session agent-evals-6b, 2026-11-29. Not the user's sign-off: the criterion stands. prep's `criteria owner:` line is `session`, which allows a session ruling.
- `manual_level_after` in `lib/plan_format.py`: session agent-evals-6b, 2026-11-29 (a plan constraint, no criterion).

### Concentration

Largest module `claude/.claude/scripts/lib`: 350 added lines (trigger 100). Branch: 415 (trigger 300). TRIGGERED (concentrated). Diff split: docs 363 (24%), tests 760 (49%), code 414 (27%) of 1537. No OVERSIZED part.

### Deferred findings

None.

### Companion branches

None.

### Smoke-test checklist

- [ ] Ticket #1: nothing interactive. With a scratch plan whose close pass has an open box, run `verify-log --rows` with a `done` row for it: it exits 2 and names the box. Tick the box and rerun: it logs done.

### Open items

- `adr: no PR yet`
- Queue item `the-close-pass-coder-ticks-each-criteria-box-it` (the standing prose gap behind ruling A).

### Still unstaged

None: every change is committed.

Next: agent-evals-6b merges into `weekend-toolkit-fixes-v3`; the ADR step runs once a PR exists.
