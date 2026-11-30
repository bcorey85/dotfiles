# Decision log

## Research notes (Phase 2, 2026-11-28, lane session)

Lane run: no user in this pane. The research summary was read in the lane and not stepped through with the user.

- git-discipline-gate rule 12 (`check_land_lane`) denies every session call of land_lane.py. AC3 reverses that for the gate's own run. The gate script is itself on the AC2 excluded list, so this branch lands through the user.
- `verify_common.branch_review_covers` already answers "is /verify-branch done for this tree". It has no production caller yet. The gate is its first one.
- No script reads rule-meter counts from a change file's Result. `build_changes.py --check` (agent-evals) checks kind fields. `.githooks/change-file-check` checks that a toolkit diff carries a change file.
- `rule-anchors.sh check` exists and exits 1 on STALE, UNANCHORED or MISSING FILE.
- Excluded files are not listed in any one place. write-edit-safety-gate names settings.json and ~/.claude/scripts and hooks. CLAUDE.md and orchestration.md appear only in rules text.

## Orchestrator ruling: one change class first

Ruled by agent-evals-15 (orchestrating session) at 2026-11-28. The AC owner is session (an agent-evals queue item). The gate auto-merges one named change class first: scripts under `claude/.claude/scripts/`, with their tests in `tests/scripts/`. A branch whose diff holds any other path stays on the user's approval. Widening the class list is a config change with its own change file. Basis: agent-evals research note 2026-11-28-software-factory-basics-what-large-companies.md.

## Scope and depth

Backend only: scripts under `claude/.claude/scripts/` and their tests. Depth STANDARD: one layer, at most 3 phases, nothing destructive beyond the push land_lane.py already makes.

# Design Decisions — lane-landing-1128

> Research: ./02-research.md
> Status: 23/23 research decisions resolved; later rulings are numbered 24 and up

## Queue

- [x] D1. Gate form: new script or a land_lane verb — from backend-architect
- [x] D2. How rule 12 knows the gate's own push — from backend-architect
- [x] D3. Report every failure or stop at the first — from backend-architect
- [x] D4. ~/agent-evals missing — from backend-architect
- [x] D5. Pull before push — from backend-architect
- [x] D6. Rule edit and meter evidence — from backend-architect
- [x] D7. Which diff the gate classifies — from backend-architect
- [x] D8. Class config location and format — from backend-architect
- [x] D9. Coder callers — from backend-architect
- [x] D10. Suite receipt skip — from backend-architect
- [x] Q1. Change files outside the class — from backend-architect
- [x] Q2. Owner-line edits of scripts/CLAUDE.md — from backend-architect
- [x] Q3. Gate dependencies excluded — from backend-architect
- [x] Q4. Which settings.json — from backend-architect
- [x] Q5. Who may run the gate — from backend-architect
- [x] Q6. Existing literal-name push gaps — from backend-architect

## Resolved

Lane run: the D items are ruled by this lane session on 2026-11-28 from the architect's recommendations, under the lane brief (stop only for a decision the plan cannot settle). The Q items are rulings by orchestrator agent-evals-15 on 2026-11-28.

### 1. Gate form (D1)
- **Choice:** a new script `tools/merge_gate.py` that imports land_lane's steps and adds the checks. land_lane.py stays the user's manual tool.
- **Reasoning:** rule 12 gets one name to allow and keeps one to deny.
- **Alternatives rejected:** a verb on land_lane.py. Rule 12 would have to read arguments, and a flag is spoofable, so any session could push through land_lane.
- **Trade-off accepted:** a second entry script.

### 2. Gate identity in rule 12 (D2)
- **Choice:** rule 12 allows only the resolved path of the main checkout's `~/.claude/scripts/tools/merge_gate.py`. The gate refuses to run when its own file or any toolkit module it imports differs from the main checkout's HEAD.
- **Reasoning:** closes the lane-copy route and the edit-the-work-tree route.
- **Alternatives rejected:** a basename allow. A lane's own copy, which the lane can edit, would pass.
- **Trade-off accepted:** a main checkout with uncommitted script edits cannot run the gate until they are committed or put away.

### 3. Failure report (D3)
- **Choice:** run every static check and print each failure. The suite runs only when all of them pass; otherwise the gate prints `suite: not run (N checks failed)`.
- **Reasoning:** AC1 asks for each failed check. The static checks are cheap.
- **Alternatives rejected:** stop at the first failure. The lane fixes one check, reruns, and meets the next.
- **Trade-off accepted:** a suite failure stays unseen until the static checks pass.

### 4. ~/agent-evals missing (D4)
- **Choice:** fail closed. No merge; print what was not checked.
- **Reasoning:** the gate stands in for the user's approval.
- **Alternatives rejected:** warn and pass like pre-commit. A machine without agent-evals would land with no kind-field check.
- **Trade-off accepted:** a machine without agent-evals never auto-merges.

### 5. Pull before push (D5)
- **Choice:** run `pull_keep_index.py <lane>` before the fetch and merge. Keep the pull of main after the push.
- **Reasoning:** matches AC1 and the global rule's reason (another machine pushes to the same branch).
- **Alternatives rejected:** keep land_lane's order. A lane commit pushed from another machine would be left out.
- **Trade-off accepted:** one more git call per run.

### 6. Rule-meter check (D6)
- **Choice:** a check named `rule-meter` that fails closed when the diff holds a rule file (the toolkit_drift prose pattern), and passes otherwise. No Result grammar yet.
- **Reasoning:** no prose rule file is in the class, so meter evidence never applies today. The check keeps the AC visible and guards a later class widening.
- **Alternatives rejected:** parse counts from Result prose. 4 of 563 November notes hold a count table, so the grammar would rest on four samples.
- **Trade-off accepted:** widening the class to prose needs a real meter-evidence grammar first.

### 7. Classified diff (D7)
- **Choice:** `git diff --name-status -z --no-renames <remote_base> <push commit>`, recomputed on every retry.
- **Reasoning:** only what lands is classified. A rename away from an excluded path counts as a delete of it.
- **Alternatives rejected:** the diff against the lane's fork point. It holds commits master already has and misses the merge result.
- **Trade-off accepted:** none named.

### 8. Class config (D8)
- **Choice:** `.claude/merge-gate-paths`, a line list like notes-paths, read from `<remote>/<base>`. Its owner is a new lib module `lib/merge_gate_paths.py` with a `check` verb.
- **Reasoning:** matches the notes_paths grammar and owner pattern. Reading from the remote base stops a lane widening its own class.
- **Alternatives rejected:** a TOML file. It is a second format for the same kind of list.
- **Trade-off accepted:** a class change lands only after master holds it.

### 9. Coder callers (D9)
- **Choice:** rule 12 denies the gate when `agent_type` is a coder (`script_utils.CODERS`).
- **Reasoning:** rule 6 already denies coders a merge.
- **Alternatives rejected:** none real.
- **Trade-off accepted:** none.

### 10. Suite receipt skip (D10)
- **Replaced by decision 26 (agent-evals-15, 2026-11-28).**
- **Choice:** keep land_lane's skip on a green receipt for the merged tree.
- **Reasoning:** the repo rule (CLAUDE.md suite_receipt line) already trusts it for merges.
- **Alternatives rejected:** always rerun the suite. Adds a full suite run to every landing.
- **Trade-off accepted:** the receipt rests on honesty: any session can append a green row.

### 11. Change files in the class (Q1)
- **Choice:** the class is `claude/.claude/scripts/`, `tests/scripts/` and `docs/changes/` (notes plus generated pages). `docs/rule-anchors.md` stays out.
- **Reasoning:** ruled by orchestrator agent-evals-15, 2026-11-28. As first worded, 0 of the last 40 master merges would pass; with docs/changes/, 8 of 40.
- **Alternatives rejected:** the class as first worded. No branch could ever pass.
- **Trade-off accepted:** prose-rule evidence still goes to the user.

### 12. Owner lines (Q2)
- **Choice:** a scripts/CLAUDE.md edit passes only when every hunk touches owner lines only (`lib/owner_lines.owner_lines_only`). Any hunk on a non-owner line excludes the branch.
- **Reasoning:** ruled by orchestrator agent-evals-15, 2026-11-28. The global rule already lets the orchestrator rule owner lines.
- **Alternatives rejected:** exclude the file outright. Most new scripts add an owner line, so they would all wait on the user.
- **Trade-off accepted:** the gate depends on owner_lines' grammar.

### 13. Trust chain excluded (Q3)
- **Choice:** excluded: merge_gate.py, land_lane.py, lib/land_lane_calls.py, lib/merge_gate_paths.py, tools/suite_receipt.py, tests/run.sh, .claude/merge-gate-paths, bash-safety-gate.sh, write-edit-safety-gate.sh, gates/git_discipline_gate.py. Shared lib/ modules stay in the class. A class widening edits the config, so it goes to the user.
- **Reasoning:** ruled by orchestrator agent-evals-15, 2026-11-28. Editing any of these weakens the gate without naming a gate file.
- **Alternatives rejected:** exclude every lib module a gate imports. Most script changes would wait on the user.
- **Trade-off accepted:** a lib edit can still change a safety gate's behavior; the suite is the guard there.

### 14. settings.json (Q4)
- **Choice:** any path whose basename is settings.json or settings.local.json is excluded.
- **Reasoning:** ruled by orchestrator agent-evals-15, 2026-11-28.
- **Alternatives rejected:** only claude/.claude/settings.json. Master merges have touched pi/.pi/agent/settings.json.
- **Trade-off accepted:** none.

### 15. Who runs the gate (Q5)
- **Choice:** any session except coders.
- **Reasoning:** ruled by orchestrator agent-evals-15, 2026-11-28. Rule 12 cannot tell a main session from a lane session.
- **Alternatives rejected:** orchestrator only. No signal tells it apart.
- **Trade-off accepted:** a lane can land its own branch when the gate passes.

### 16. Literal-name push gaps (Q6)
- **Choice:** out of scope. Known gap, filed as agent-evals queue item git-discipline-gate-misses-a-master-push-whose.
- **Reasoning:** ruled by orchestrator agent-evals-15, 2026-11-28. The gap is older than this plan.
- **Alternatives rejected:** close it here. It widens a safety-gate change this plan does not need.
- **Trade-off accepted:** a push built at run time stays unseen by rule 7 and the bash gate.

## Design gaps from the finalized plan

Lane run: G1, G2 and G4–G7 are ruled by this lane session on 2026-11-28 from the architect's calls. G3 adds a file to the Q3 list; accepted by orchestrator agent-evals-15 on 2026-11-28.

### 17. Main checkout (G1)
- **Choice:** no `--main` argument. The main checkout is the top of the repo that holds `realpath(__file__)`.
- **Reasoning:** the D2 tamper check only means something for the checkout the script runs from.
- **Alternatives rejected:** keep land_lane's `--main`. It lets the gate land into a checkout it never checked.
- **Trade-off accepted:** the gate lands only into the checkout it lives in.

### 18. Rule-12 allow form (G2)
- **Choice:** only `python3 <trusted path> args`: no wrapper, assignment, interpreter option, launcher, nested code, `-m`, or `/`-path interpreter.
- **Reasoning:** `PYTHONPATH=` or another interpreter would run code other than the trusted copy.
- **Alternatives rejected:** allow land_lane's wrappers (`env`, `timeout`, `systemd-run`).
- **Trade-off accepted:** a session runs the gate in the background, not under `timeout`. An exported environment from an earlier call stays unseen, the same honesty trust as D10.

### 19. path_list excluded (G3)
- **Choice:** add `claude/.claude/scripts/lib/path_list.py` to the excluded list.
- **Reasoning:** it decides which paths match `.claude/merge-gate-paths`, the same reason Q3 excludes `merge_gate_paths.py`.
- **Alternatives rejected:** leave it in the class as a shared lib module.
- **Trade-off accepted:** a notes-paths grammar change goes to the user.

### 20. Exit 3 for a user branch (G4)
- **Choice:** exit 3 when the `paths` or `excluded` check fails; exit 1 for every other failure.
- **Reasoning:** the caller tells "fix and rerun" from "hand the user the land_lane line" without parsing text.
- **Alternatives rejected:** exit 1 plus a `user:` line.
- **Trade-off accepted:** none.

### 21. Credit after an earlier run's merge (G5)
- **Choice:** `verify-branch` fails and tells the lane to rerun /verify-branch.
- **Reasoning:** honest about what was reviewed, and destroys nothing.
- **Alternatives rejected:** undo the merge on failure (destructive); credit the lane's first parent.
- **Trade-off accepted:** a rerun after a post-merge failure needs one /verify-branch run.

### 22. Excluded names (G6)
- **Choice:** the excluded basenames take every name in `format_files.PROMPT_MARKDOWN_NAMES` (CLAUDE.md, CLAUDE.local.md, AGENTS.md), plus settings.json, settings.local.json and orchestration.md.
- **Reasoning:** `PROMPT_MARKDOWN_NAMES` already owns approval-only files.
- **Alternatives rejected:** a second CLAUDE.md literal.
- **Trade-off accepted:** none.

### 23. Rule-prose pattern copy (G7)
- **Choice:** `merge_gate_paths.RULE_PROSE_PATTERN` copies `.githooks/pre-commit` `drift_pattern`; a test pins the two equal.
- **Reasoning:** Python cannot import a bash variable.
- **Alternatives rejected:** read the hook file at run time: the gate would parse bash.
- **Trade-off accepted:** an edit to one copy fails the test until the other matches.

## Direction & Constraints

- Ticket premise corrected: excluded files are listed nowhere today; this plan makes the exclusion list part of `lib/merge_gate_paths.py`.
- Counter-primed and ruled out: a `--gate` flag on land_lane, running the lane's own copy of the gate, checking verify credit after the base merge (a moved base changes the fingerprint).
- Verify credit is read on the lane HEAD before the base merge.
- This branch touches git_discipline_gate.py, an excluded file, so it lands through the user.
- Known gap: the push inside the gate is seen only by rule 12; rules 7 and 8 and the bash gate never see it.

## Acceptance-criteria sign-offs

Ruled by orchestrator agent-evals-15 (AC owner: session) on 2026-11-28:
- Narrowing of ticket AC1: a rule-prose edit never lands through the gate, whatever its Result holds (AC15). Signed off.
- Narrowing of ticket AC2: an owner-lines-only edit of the scripts CLAUDE.md lands; every other CLAUDE.md edit goes to the user (AC16). Signed off.
- AC6 and AC7 (the class limit), AC26 (three push attempts), and a crashed kind-fields checker counting as a failed check: approved.
- A failed run after the base merge keeps the merge commit on the lane: approved.
- Uncommitted edits in the main checkout to files neither trusted nor incoming do not stop the gate: approved.
- AC24 reworded: the existing land_lane tests pass with the local-suite switch on, bodies unchanged; with it off, the default, land_lane starts no local suite and lands only on a green script-tests run for the exact merged sha. Only shared setup may set TEST_SOURCE; no test is dropped or skipped. The constant with no environment variable or argument is accepted. The session's ruling, not the user's (`plan_check.py owner`: session).
- AC27: a failed pull of main after a good push exits 4, never 1 or 3, and prints `master pushed <hash>; main checkout pull failed: <cmd>`. Changed from the lane's proposal (pull_keep_index's own exit code), because a lane that reads 1 reruns and pushes again.

## Plan review round 1 (2026-11-28)

Report: ./review-round1-shard-a.md. 4 GAP, 0 BLOCKER, 6 NIT.

### 24. Trusted tools excluded (review GAP 2) — accepted by agent-evals-15, 2026-11-28
- **Choice:** add `tools/hook-python`, `tools/pull_keep_index.py`, `tools/rule-anchors.sh`, `tools/repo-name` and `review/verify_common.py` to `EXCLUDED_FILES`. A test pins every file the gate trusts outside lib/ into the list.
- **Reasoning:** each is a file the gate trusts, or the launcher of git-discipline-gate (settings.json runs it through hook-python). Landing an edit to one through the gate weakens every later run.
- **Alternatives rejected:** keep them in the class under Q3's "shared modules stay in" rule; Q3 covered lib/ only.
- **Trade-off accepted:** an edit to any of the five goes to the user.

### 25. Review fixes in the lane's call (GAPs 1, 3, 4)
- **Choice:** the change file is written in Phase 0 (pre-commit refuses a toolkit commit with none); the pull-failure test makes the real pull of main conflict, as test_land_lane does, with no `PULL_SCRIPT` override; the pulled-from-another-clone case asserts a `verify-branch` failure, and a merge left by an earlier run is its own case (AC14).
- **Reasoning:** each is a test or ordering fix with no design choice.
- **Alternatives rejected:** an env override of `PULL_SCRIPT` (a new trusted-input bypass); a credit-ahead fixture.
- **Trade-off accepted:** none.

## GitHub runs the tests (2026-11-28)

As agent-evals-15 reported it, the user ruled on 2026-11-28 that no test suite or CI runs on this machine for now and GitHub runs them. Orchestrator agent-evals-15 ruled on 2026-11-28 how the plan meets that (decisions 26 to 28). No AC changes wording.

### 26. GitHub run in place of the suite (A; replaces D10) — agent-evals-15, 2026-11-28
- **Choice:** the gate needs a successful script-tests run on the exact merged sha, matched on head_sha. Missing, pending past a timeout, cancelled and failed all stop. It polls every 30 seconds or slower, pushes only the lane branch before the run is green, and pushes master after it. When master moves during the wait, it retries from the merge with a new run. merge_gate.py reads GitHub itself and never trusts a ci-gate receipt.
- **Reasoning:** the user's ruling. A ci-gate run that has not run is reported to be recorded as a passed check. "For now" can be undone, so the test source sits behind one function. (First ruled with land_lane.py keeping its local path; decision 29 replaced that part.)
- **Alternatives rejected:** the local suite or its receipt (D10).
- **Trade-off accepted:** each attempt waits for a GitHub run.
- **Lane's own calls:** `lib/github_run.py` joins `EXCLUDED_FILES`; only `push` and `workflow_dispatch` runs count, since a `pull_request` run tests a merge ref; 45 minutes to finish, 2 minutes to appear.

### 27. No run for the sha (B) — agent-evals-15, 2026-11-28
- **Choice:** add `workflow_dispatch` to script-tests.yml; the gate starts the run when none appears. It starts only once the file is on master, so until then a path-filtered lane stops and goes to the user. No run never counts as green.
- **Reasoning:** the workflow's path filters leave some pushes with no run.
- **Alternatives rejected:** counting no run as green.
- **Trade-off accepted:** path-filtered lanes wait on the user until master holds the trigger.

### 28. Plan checks (C) — agent-evals-15, 2026-11-28
- **Choice:** the Phase 2 and Phase 3 suite items read the GitHub run. One local test file at a time stays allowed.
- **Reasoning:** the user's ruling.
- **Alternatives rejected:** `bash tests/run.sh` on this machine.
- **Trade-off accepted:** a phase's full result comes only after its push.

### 29. land_lane's test source — agent-evals-15, 2026-11-28
- **Choice:** land_lane.py gets its test result from the same one function as the gate, so no line handed to the user starts a suite here. A ci-gate or skipped receipt never counts as tests passed. One switch restores the local run. Both sources are tested.
- **Reasoning:** the user's ruling covers the by-hand landing line too.
- **Alternatives rejected:** land_lane.py keeping its local path; an environment switch (lane's own call: a session could set it).
- **Trade-off accepted:** land_lane.py pushes the lane branch and waits for a run. A merge left on the lane by a pending timeout needs /verify-branch again (accepted).
- **Landing this branch:** master's land_lane.py still runs the suite, so the lane gives no landing line; agent-evals-15 asks the user at branch end.

### 30. Phase review — agent-evals-15, 2026-11-28
- **Choice:** the /code order stays. Each phase is reviewed with `--skip-gate full-check`, recorded as skipped, never passed; the phase's own test files run one at a time. The user's commit-and-push starts script-tests; that run is read for the pushed sha before the next phase, and a red one is fixed first. No run because of the path filter is reported. Branch end needs one green run on the final sha. ci-gate is passed only with a green run on the exact reviewed sha.
- **Reasoning:** a review runs before its commit, so no run exists on that sha.
- **Alternatives rejected:** commit and push before each review (changes the /code order).
- **Trade-off accepted:** a red phase shows only after its push.

### 31. Phase 1 cap rulings — agent-evals-15, 2026-11-28
- **Choice:** (1) Ask 1 accepted: a refused workflow dispatch prints its own `user:` line (`<lane> has no script-tests run and the gate cannot start one; start it by hand on the lane branch, then rerun`), not the land_lane line. (2) Ask 2 accepted: the scripts CLAUDE.md owner lines name the green GitHub run (`TEST_SOURCE` switches to the local suite) and `tools/merge_gate.py` and `lib/github_run.py`; owner lines only. (3) The trusted-main list in spec section 2 adds `tools/repo-name` and the modules `pull_keep_index.py` imports; AC18 text is unchanged. (4) Review findings 1-4 applied: the missing-field test uses the lane's own sha, nested calls bound to names in the tests, the land_lane note file restored to the committed text, printed paths in `git -C ... status` quoted.
- **Reasoning:** the user line and the owner lines must say what the code does; the spec's trusted list must match `trusted_files`.
- **Alternatives rejected:** changing AC text.
- **Trade-off accepted:** none.

### 32. Phase 1 blocker rulings — agent-evals-15, 2026-11-28
- **Choice:** (1) Scope accepted: `lib/script_utils.py` (`agent_evals_dir`), `gates/settled_lessons_hook.py` and `tests/scripts/test_script_utils.py` are Phase 1 files, logged under Plan Deviations; the 17-line `AgentEvalsDirTest` is restored. (2) Ask accepted: `github_run.py` reads `git remote get-url <remote>` and passes `--repo <url>` to `gh run list` and `gh workflow run`; the plan's gh argument lists say so; no AC text changes. (3) The change note names the gate command, the GitHub-run source and `workflow_dispatch`, and its back-out lists `merge_gate.py`, `github_run.py` and the land_lane hook point.
- **Reasoning:** gh's default repo can differ from the repo the commit was pushed to, and a run read from the wrong repo is no proof for this commit.
- **Alternatives rejected:** leaving gh to pick the repo; changing AC text.
- **Trade-off accepted:** none.

### 33. Phase 1 review cap ruling — agent-evals-15, 2026-11-28
- **Choice:** Phase 1 review cap reached after 2 fix rounds; the one remaining finding (test_merge_gate.py:673 uses assert_failed_check) accepted, ruled by session agent-evals-15, 2026-11-28. Full check recorded as skipped, never passed.

### 34. Lane commits and pushes — user, relayed by agent-evals-b9, 2026-11-29
- **Choice:** A dotfiles lane commits and pushes its own branch itself, with no wait for the user; the user approves master only (agent-evals CLAUDE.md, f98ca30c). It covers every commit of `feature/auto-merge-gate`, the Phase 1 fix of run 46271338419 included. Per phase, after its review converges: stage only the branch's own files, commit, run `pull_keep_index.py`, push the branch, and go on only when the script-tests run on that sha is green. A hook denial of a commit or push is a stop, reported to agent-evals-b9.
- **Not covered:** master, `settings.json`, any CLAUDE.md outside the approved owner lines, and the landing.

### 35. Phase 2 cap rulings — agent-evals-b9 (session), 2026-11-29
- **Choice:** (A) Scope accepted: `lib/shell_command.py`, `lib/shell_command_words.py`, `lib/shell_expansion.py`, `tests/scripts/test_shell_command.py` and `tests/scripts/test_toolkit_self_location.py`, only for the raw-word reader and the allowlist lines. (B) Accepted: `gate_steps` reads unpeeled words; only a literal `cd` stands beside the gate step (the second is agent-evals-b9's ruling, not the fork's). (C) One fix round, then one converged review with the full-check gate skipped: read `-S` and `--split-string` as code only when the program is `env`; drop the `<` and ssh-tail guesses unless their first word is an interpreter or the script; each false deny found, plus `git log -S` and `rg -S`, gets a test that passes it; `-mmerge_gate` and `-mland_lane`, with and without arguments, are denied, the only land_lane change; `env -S`, `--split-string=` and the backtick span are denied, each with a test; the four helpers move only if the review confirms the module owner; docstrings and Back-out are fixed. Deleting reader code is preferred to adding it. No third round: a round that does not converge is a stop. (D) Known limit, glob and brace script words only: AC19 and AC20 each gain the exception sentence, and the rule 12 docstring carries it. agent-evals-b9 reports it to the user with the landing.
- **Reasoning:** no parser sees every expanded script word; the script's own AC18 checks run in every form.
- **Alternatives rejected:** more reader code for expanded words.
- **Trade-off accepted:** a glob or brace form of the gate is not denied, for a coder included.

### 36. Phase 1 review asks recorded — agent-evals-b9 (session), 2026-11-29
- **Choice:** the two open phase asks of Phase 1 are recorded as accepted session rulings, as decision 31 items 1 and 2 ruled them.

### 37. Phase 2 cut, replacing 35 A, C and D — agent-evals-b9 (session), 2026-11-29
- **Choice:** (1) The expansion reading, `GateNaming`, the module-set check and the embedded code beyond HEAD's plus `env -S` and backticks are deleted. land_lane's verdicts change only by `-mland_lane`, `env -S` and backticks; a cProfile run keeps HEAD's verdict. (2) The three unruled asks are dropped with the code; `shell_expansion.py` and its test, and each `shell_command*.py` line the kept forms do not use, return to HEAD. (3) AC19, AC20 and the rule 12 docstring take this exception: "except a run whose script word the reader does not resolve: one reached through a variable, glob or brace expansion, or through a program the reader does not model; land_lane.py has the same limit. The committed script still runs AC18's checks; an altered copy does not." AC19's word "variables" stays for a path whose last part is the literal name. (4) Tests: every spec Denied, Allowed and Mentions line, the five earlier false denies, `env -S`, `--split-string=`, backtick, `-m` joined and split, and the three false denies of the last review. (5) One cut round, then one review; no new form to detect. A finding blocks only if it breaks a listed test, the trusted-path check, the bare-form coder deny or land_lane's HEAD verdicts, or denies a command that does not run the gate. Any other is recorded as a ruling under item 3's limit. (6) No convergence is a stop, and agent-evals-b9 takes it to the user.
- **Reasoning:** each round of added reader code brought new false denies and new missed forms; an edited copy does not run AC18's checks, so the earlier exception text claimed too much.
- **Alternatives rejected:** another round that adds forms to the reader.
- **Trade-off accepted:** a run the reader does not resolve is not denied, for a coder included, the same as for land_lane.py.

### 38. Decision 37 item 3's text widened — agent-evals-b9 (session), 2026-11-29
- **Choice:** in AC19, AC20 and the rule 12 docstring, "one reached through a variable, glob or brace expansion" becomes "one reached through a variable, glob, brace expansion, process substitution or quoted command substitution, or a path built by command substitution".
- **Reasoning:** the cut lets these forms pass, and HEAD's land_lane reader misses them too. agent-evals-b9 queues the gap for both scripts as a separate item; it is not fixed here.

### 39. Phase 2 scope, replacing 37 and 35 A, C and D — the user, 2026-11-29, as agent-evals-b9 reported it; the build list and the review terms are agent-evals-b9's (session)
- **Choice:** (the user) Phase 2 uses land_lane's detector as committed at f20d45bec, with only the script and module name as parameters. A session must use the gate's exact form, and coders are denied. Forms the reader misses are a listed limit. (agent-evals-b9) `shell_command.py`, `shell_command_words.py`, `shell_expansion.py` and their tests stay at f20d45bec. `land_lane_calls.py` gains `gate_steps`, the plain check with the literal-cd rule and `is_trusted_gate_path`, and land_lane's verdicts differ in 0 commands. The tests are the spec's Phase 2 list only. AC19, AC20, the rule 12 docstring, the spec and the change note carry one limit sentence, which replaces decision 38's text.
- **Review:** (agent-evals-b9) one review with the full-check gate skipped. A finding blocks only if it breaks a listed test, the trusted-path check, the plain-form coder deny or a land_lane verdict; any other is recorded as ruled here, with no code. A repair pass for an unblocking finding is reverted and the run stops.
- **Reasoning:** each round of added reader code brought new false denies and new missed forms.
- **Alternatives rejected:** the `-m` joined, `env -S`, backtick, cluster and `-ok` readers.
- **Trade-off accepted:** the user was told the cost: a missed form can run the gate, or an altered copy or environment that skips its checks.

### 40. Phase 2 takes the converged tree — agent-evals-b9 (session), 2026-11-29
- **Choice:** the review converged on the tree its two fix rounds left, and Phase 2 commits that tree. This changes decision 39's "test list only" and "revert and stop", which were agent-evals-b9's terms. `names_script` is replaced by `shell_command_words.word_names_command`, `runs_land_lane` by `runs_script(command, SCRIPT_NAME)`, and `MergeGateRuleTest` gains six denied forms. The land_lane verdicts differ in 0 of 1955 commands. The review fork's rejection of the owner-line ask is overruled: the scripts CLAUDE.md owner line names `runs_script` in Phase 3.
- **Recorded, no code:** the plain form passes with no lane argument; a trailing `&` passes as plain; only the literal `python3` is plain; tests pin only `coder` of `CODERS`; each command is parsed twice.
- **Reasoning:** both replacements keep the detector's behavior, which is what the user ruled on.
- **Alternatives rejected:** hold until a review converges with no fix pass.

### 41. Size accepted — agent-evals-b9 (session), 2026-11-29
- **Choice:** the branch's 2608 added code and test lines (980 and 1628, docs not counted) stand against the ~1300 estimate. Decision 39 is settled in the close pass: a finding that asks the reader to see more forms is recorded, not fixed. No structure change to `github_run.py` or the reader without a ruling, and a fix that grows the reader or changes a land_lane verdict stops the run.
- **Reasoning:** the total is 8 lines over twice the estimate, and decisions 26 to 29 account for 483 of them.
- **Alternatives rejected:** cuts before the review.

### 42. Close-pass rulings — agent-evals-b9 (session), 2026-11-29
- **Choice:**
  1. `BranchCredit` gains `merge_base`, and the verify-branch check fails when it is empty or is not an ancestor of the remote base.
  2. Decision 6 and AC15 stand for ticket item 1's rule-meter words: a rule-prose edit fails and goes to the user route, which is stricter than the ticket asks.
  3. Spec lines that say no CLAUDE.md is edited now except the owner lines of `claude/.claude/scripts/CLAUDE.md` (decisions 31 and 40).
  4. Test findings W1 to W11 and the one deletion are fixed. W12 to W24 are recorded. A form W5 or W6 finds allowed today is recorded, not fixed.
  5. The six structure asks get no code. `github_run.py`'s own gh JSON read is settled at the merge.
  6. origin/master is merged into this branch before the close, with no rebase. At the merge, `land_lane_calls.py` and the gate start from master's text, and the land_lane verdicts equal master's over the 1955 commands.
  7. For a coder, the land_lane deny text leaves out the sentence that names merge_gate.py, with one test.
- **Reasoning:** the review showed that a credit measured from an unreviewed commit lands that commit. The branch conflicts with master, so the review and the script-tests run cover what lands.
- **Recorded, no code:** the structure asks on `github_run.py` (gh JSON read, `limit = -1.0`), `merge_gate_paths.py` (None checks), `land_lane.py` (`tests_pass` prefix strip, `pull_main`) and `notes_paths.py` (three unused aliases); test findings W12 to W24.
- **Known limit:** with the committed path list, a rule-prose edit fails `paths` too and exits 3 with the user line. Only a widened list makes `rule-meter` fail alone, and that stop exits 1 with no user line.

### 43. Merge of origin/master 653bf62d9 — carried out under decision 42 item 6, 2026-11-29
- **Choice:** `land_lane_calls.py` and the gate are master's text with the script-name parameter, `gate_steps`, the plain check, the trusted path and the coder deny re-applied. land_lane verdicts equal master's on the 1955 commands and on the 2337 strings of the merged test files: 0 differ. Each way the limit sentence names still has a form the merged reader misses, so the sentence stands. The Mentions and Allowed lines of Phase 2 hold.
- **gh JSON read (A1):** recorded, no code. `ci_run.read_gh_json` changes the failure messages and the environment of each gh call, and `gh_call` stays for the dispatch.
- **Wording:** `github_run.py` and its owner line no longer claim to be the one reader of GitHub, because master has `ci_run.py` and `branch_ci.py`.
- **Spec line 261 read with this entry:** `require_green_run(lane, remote, branch, sha, base)` is the gate's only source of the test result. `pull_keep_index.py` also prints CI lines from `branch_ci`, which change no exit code.
- **Not edited, reported to agent-evals-b9:** `docs/improvement-loop.md` (new on master) says the user approves every merge, that `land_lane.py` runs the suite or takes a receipt, and that auto-merge is in progress. This branch makes those lines false once it lands. Ruled by agent-evals-b9 (session), 2026-11-29: no edit in this lane; queued as `the-improvement-loop-page-still-says-the-user`.
- **Recorded, no code:** `lib/launched_command.py`, part of the reader since the merge, is not on the excluded-file list; neither are the `shell_command*.py` files it stands on.

### 44. Red run on 3b5bb57f3 — agent-evals-b9 (session), 2026-11-29
- **Choice:** `tests/changed_scope.py` gains one `SIGNAL_BUT_NO_PROMPT_READ` line for `test_merge_gate_paths.py`. Any other growth still stops.
- **Reasoning:** script-tests run 46333004630 failed only `test_prompt_reader_list.py`. `test_merge_gate_paths.py` names `rule-anchors.sh` as a string and reads no prompt.
- **Recorded, no code:** `COMPLETED` and `SUCCESS` in `github_run.py` repeat `branch_ci.py` and literals in `ci_run.py`.

### 45. Merge of origin/master 5fd969ede — agent-evals-b9 (session), 2026-11-29, under decision 42 item 6
- **Choice:** origin/master moved from 653bf62d9 to 5fd969ede (three commits of agent-script-cap) and is merged into this branch, with no rebase. No file conflicted: the merge driver rebuilt the built pages, and `claude/.claude/scripts/CLAUDE.md` merged by text. Those commits change no script under `claude/.claude/scripts/`. land_lane verdicts equal master's on the 1955 commands (157 denied by both) and the 2337 test-file strings (28 by both): 0 differ.
- **Reasoning:** f3099d745 no longer fast-forwarded master, so the landing failed and nothing was pushed.

## Phase 0 test waiver (2026-11-28)

Ruled by orchestrator agent-evals-15 (owner session) on 2026-11-28:
- The 2 comment-bloat failures in tests/scripts/test_review_fixes.py (`IdeographicSpaceTest.test_comment_bloat_gate_reads_an_ideographic_space_as_indent` and `InvalidUtf8StdinTest.test_comment_bloat_gate_blocks_an_added_comment_next_to_invalid_utf8`) are waived for Phase 0. They fail the same at base 2661a823e and the comment-gate lanes own them. Not fixed here.
