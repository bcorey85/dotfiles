# Design Decisions — commit-gate-pipeline-1129

> Research: ./02-research.md
> Status: 17/17 resolved

Every choice below is ruled by this lane session (fix/piped-check-commit) on 2026-11-29: the lane brief from
agent-evals-74 lets the lane rule on recommended choices inside the Done when. The ticket's owner is `session`
(`plan_check.py owner`). No acceptance criterion is cut or narrowed.

## Queue

- [x] D1. Which commit kinds count — from backend-architect
- [x] D2. Pipelines inside `$(...)` — from backend-architect
- [x] D3. `a | tail || b && git commit` — from backend-architect
- [x] D4. `{ a | tail; } && git commit` — from backend-architect
- [x] D5. Which pipefail spellings count — from backend-architect
- [x] D6. Nested `-c` and eval code — from backend-architect
- [x] D7. PIPESTATUS test after `&&` — from backend-architect
- [x] D8. Informational pipelines — from backend-architect
- [x] D9. Position of the rule in the gate — from backend-architect
- [x] D10. Text the readers cannot read — from backend-architect
- [x] D11. Module layout — from backend-architect
- [x] D12. Compound-command bodies after `&&` — from plan-reviewer (BLOCKER)
- [x] D13. An `||` before the pipeline — from plan-reviewer (GAP)
- [x] D14. Every spelling that turns pipefail on — from plan-reviewer (GAP)
- [x] D15. Compound commands in the chain — from the Phase 1 read
- [x] D16. Pipefail in a shell-heredoc body — from the Phase 1 read
- [x] D17. Size of the compound reading — from the review cap

## Resolved

### 1. D1 Commit kinds
- **Choice:** `git commit` only.
- **Reasoning:** the Done when names a git commit.
- **Alternatives rejected:** merge, cherry-pick and rebase --continue too: 12 of the 13 extra denials in history are merges after a piped `git status` or `git log`, which are no checks.
- **Trade-off accepted:** `build | tail && git rebase --continue` (1 in history) passes.

### 2. D2 Pipelines inside `$(...)`
- **Choice:** strip substitution bodies before the read.
- **Reasoning:** a pipeline in a substitution is not the step the commit follows.
- **Alternatives rejected:** reading them: it denies `f=$(ls | head -1) && git add "$f" && git commit`, where nothing was checked (2 in history).
- **Trade-off accepted:** `x=$(check | tail) && git commit` passes.

### 3. D3 An `||` between
- **Choice:** pass; `runs_only_after_success` is used as it is.
- **Reasoning:** 0 of 5,941 candidate commands in history hold it; the lane adds code only for shapes a session hit or the Done when names.
- **Alternatives rejected:** a second chain reader for `||`: more code in a gate for a shape nobody wrote.
- **Trade-off accepted:** `check | tail || x && git commit` runs.

### 4. D4 Brace group that ends in the pipeline
- **Choice:** deny `{ a | tail; } && git commit`, like `( a | tail ) && git commit`.
- **Reasoning:** the Done when says a commit that follows `&&` after such a pipeline, with no word about the group's spelling; the brief lists the brace form.
- **Alternatives rejected:** pass: one spelling of the refused command walks by.
- **Trade-off accepted:** a few lines that step over a closing `}` step after the pipeline.

### 5. D5 Pipefail spellings
- **Choice:** `set -o pipefail` in any option cluster or with several `-o`, `set +o pipefail` to turn it off, a shell's own `-o pipefail` options before `-c`, and `setopt pipefail` / `unsetopt pipefail`.
- **Reasoning:** the Done when passes a command with pipefail set, and the Bash tool's shell here is zsh.
- **Alternatives rejected:** `set` and `-o` only: a zsh command with pipefail on is denied against the Done when.
- **Trade-off accepted:** `shopt -so pipefail` is denied; the deny text names the approved form.

### 6. D6 Nested code
- **Choice:** recurse into `nested_code_text` (`bash -c`, eval) with a depth limit. A child shell starts with the pipefail of its own options; eval keeps the outer state.
- **Reasoning:** `bash -c` and `bash -o pipefail -c` are common spellings of a commit line and cost a few lines.
- **Alternatives rejected:** skip: a commit inside `bash -c` goes unread while every other rule of the gate reads it.
- **Trade-off accepted:** code passed to ssh is read too.

### 7. D7 PIPESTATUS after `&&`
- **Choice:** deny.
- **Reasoning:** the Done when exempts pipefail only; 0 in history. The `;` form with PIPESTATUS passes because no `&&` joins it to the pipeline.
- **Alternatives rejected:** recognize a PIPESTATUS test: a reader for a shape nobody wrote.
- **Trade-off accepted:** one correct guard must be respelled with `;`.

### 8. D8 Informational pipelines
- **Choice:** deny `git status | head && git commit` too.
- **Reasoning:** the Done when says a pipeline whose last stage is tail or head, whatever runs before it.
- **Alternatives rejected:** a list of exempt first stages: it narrows the criterion, and a list of "real checks" misses build_changes.py and build_queue.py, 426 of the 619 hits.
- **Trade-off accepted:** about 50 of 619 past hits were no check; each is fixed with `;` or the approved form.

### 9. D9 Position
- **Choice:** the last check before the push-notes output.
- **Reasoning:** every deny text of today keeps its precedence.
- **Alternatives rejected:** earlier: a command that two rules deny would change its deny text.
- **Trade-off accepted:** none.

### 10. D10 Unread text
- **Choice:** the rule uses the readers that do not raise. It fails open on text the readers cannot split, except that a `git commit` whose own arguments hold an unclosed quote is still refused (`a | tail && git commit -m 'x`); the shell rejects such a command. The gate's catch-all stays.
- **Reasoning:** the catch-all denies on an exception, so a raising reader would deny unrelated commands.
- **Alternatives rejected:** refuse every unreadable line: a raising reader would deny unrelated commands.
- **Trade-off accepted:** a commit hidden inside an unclosed quote passes (`a | tail && bash -c 'git commit`); the shell rejects that line too.

### 11. D11 Module layout
- **Choice:** `lib/shell_pipelines.py` holds the last-stage and pipefail-state readers; `lib/masked_commit_pipelines.py` holds the tail/head and commit rule; the gate holds one thin check.
- **Reasoning:** logic sits by what it knows. shell_command.py is over 1000 lines and takes no code; the gate stays thin.
- **Alternatives rejected:** one module: the generic pipefail reader would sit with a git rule, and the next gate that needs it would copy it.
- **Trade-off accepted:** two small files.

### 12. D12 Compound-command bodies after `&&`
- **Choice:** a commit inside a `for`, `while`, `if` or shell-heredoc body opened after the `&&`, and a pipeline inside such a body followed by `&&` after its end, pass; the two test rows put the whole chain inside the body, which is refused. The passes are listed under "What We're NOT Doing" and in the gate docstring.
- **Reasoning:** 0 of 619 past hits; the commit does not itself follow the `&&`, so AC1's text does not name it.
- **Alternatives rejected:** keyword depth tracking in `group_depth_change`: a change to a shared module that other gates read.
- **Trade-off accepted:** `check | tail && for f in x; do git commit; done` runs.

### 13. D13 An `||` before the pipeline (supersedes D3 for this shape)
- **Choice:** refuse `b || a | tail && C` and `x || { a | tail; } && C`: `runs_only_after_success` is asked over the steps from the pipeline on. `a | tail || b && C` and the other rows with an `||` after the pipeline still pass.
- **Reasoning:** in AC1's words the commit follows `&&` after the pipeline; a slice costs no reader.
- **Alternatives rejected:** pass: AC1 would need a reword.
- **Trade-off accepted:** `b || a | tail && C` is refused also when `b` succeeds.

### 14. D14 Every spelling that turns pipefail on (extends D5)
- **Choice:** option names compare in lower case with `_` removed in every form. Read: `set` and `emulate` `-o`/`+o`, a shell's `-o`/`+o`, `setopt`/`unsetopt`, `shopt -so`/`-uo` (clusters or separate letters). A `no` prefix flips the sense. This replaces D5's `shopt` trade-off.
- **Reasoning:** AC1 exempts a command with pipefail set, in any spelling.
- **Alternatives rejected:** rewording AC1 for the odd spellings: more process than the few lines cost.
- **Trade-off accepted:** `set -opipefail`, `zsh --pipefail -c` and `options[pipefail]=on` stay refused; a few lines more in the reader; a `set` in a later stage of a pipeline does not count (it runs in a subshell).

### 15. D15 Compound commands in the chain (supersedes D12)
- **Choice:** read a `for`, `while`, `until` or `if` command as a brace group in the chain check, so `a | tail && for f in x; do y; done && git commit` is refused. The code fork's 2026-11-29 reading of AC2 as simple `&&` steps is rejected: it cut the criterion. The D12 shapes (a commit in a body opened after the `&&`, a pipeline that ends a body with the `&&` after it) are refused by the same reading. `case` is not read.
- **Reasoning:** 1 distinct command in history, run in 2 forms (build_queue.py piped to tail, then a `for` loop, then the commit), is this shape and passed the fork's code. AC1 and AC2 name it.
- **Alternatives rejected:** keep the pass: an AC cut. Change `group_depth_change`: other gates read it.
- **Trade-off accepted:** a commit in a loop body behind a piped check is refused, also where the check was informational (D8).

### 16. D16 Pipefail in a shell-heredoc body
- **Choice:** the body is read with the outer shell's pipefail state: `bash -o pipefail <<EOF` is refused, `set -o pipefail` before `bash <<EOF` passes.
- **Reasoning:** 0 in history; a heredoc-owner reader for a shape nobody wrote.
- **Alternatives rejected:** a heredoc reader.
- **Trade-off accepted:** both wrong readings, named in the gate docstring.

### 17. D17 Size of the compound reading (how D15 is built)
- **Choice:** three regexes at a step's start and one loop: `do`, `then`, `else`, `elif` cut; a leading `for`, `while`, `until`, `if` becomes `{ `; a leading `done` or `fi` becomes ` }` after the text that follows it. No end-word matching, no `|&` splitting, no text reading inside a step. Production total stays under the plan's 410-line stop.
- **Reasoning:** measured on 26,341 candidate commands: the same 625 refusals as the 190-line reading, 0 differences, and every row of the spec's case table right. The long one grew a new edge per review round.
- **Alternatives rejected:** keep the long reading: over the size stop, 0 past commands gained.
- **Trade-off accepted:** 0 in history each: `if x; then a | tail; else b; fi && C`, the `elif` form, a keyword after `!`, `time` or `|&`, a second end word in one step and a zsh short form are read wrongly. They are limits like D3 and D4, listed in the gate docstring; the AC text stays. agent-evals-74 is told.

### Ruling on D16 and D17 (criteria owner: session)
- agent-evals-74 (session ruling, not the user's), 2026-11-29: accepted. The shapes narrow AC1, and AC2 where they sit in a `&&` chain; the AC text stays. Shapes, 0 of 26,341 candidate commands each: `if x; then a | tail; else b; fi && C` and the `elif` form; a `for`, `while`, `until` or `if` after `!`, `time` or `|&`; a second end word in one step; a zsh short form; pipefail set on or around a `bash <<EOF` body. A partial mark on them at /verify-branch is logged as overridden with this sign-off, not done.
- D15's shape stays refused, with its test. The docstring and the change note list each limit.
- Found after that ruling, then accepted by agent-evals-74 (session ruling, not the user's), 2026-11-29, on the same terms: a `${...}` redirect target after an end word that holds a `;` or a blank before its `}` (0 of 43,478 past commands); a `case` arm (2 of 43,478 hold a `case` with a piped tail and a commit, both rightly passed, 0 misread).

## Direction & Constraints

- The third sighting is in scope (brief, agent-evals-74, 2026-11-29): a pipeline two or more `&&` steps before the commit is refused.
- Every denial and allowance the gate has today stays.
- Code only for shapes a session hit or the Done when names.
- No local suite, `tests/run.sh` or `full_check.py` (user's ruling of 2026-11-28, relayed in the brief): only the touched test files, under the memory cap.
- The owner lines for `claude/.claude/scripts/CLAUDE.md` go to agent-evals-74 as proposed text, never edited here without its go-ahead.
- Known passes, 0 in history: `bash -c "a | tail" && git commit`, pipefail set inside a brace group in a pipeline, pipefail set behind a failed `&&`.
- Known denies of good commands, 0 in history: `a | tail && { x; } > log; git commit` (group_depth_change does not see a `}` with a redirection; queued apart).
- With pipefail on, `cmd | head` can exit 141, so the deny text leads with the rc form.
- Criteria list: AC2 to AC6 (behavior drawn from the decisions) accepted by this lane session on 2026-11-29; the damage-path question on unreadable commit lines is D10. Coverage: 6 mapped, 0 fixed of 6.
- 619 hits among 43,478 distinct Bash commands collected from transcript lines that mention git, commit and tail or head. The Stage 1 detector ran over 5,941 candidates of them, the Stage 2 one over the 17,231 whose text holds commit and tail or head; both gave the same 619, also with D12 to D14.
- Ruling on D10 (this lane session, 2026-11-29): the code is right and D10's old wording was wrong; text the readers cannot split passes, except a `git commit` whose own arguments hold an unclosed quote, which is refused.
- Ruling on three pipefail shapes under D14 (agent-evals-74, session ruling, not the user's, 2026-11-29): accepted as limits on the D16 and D17 terms; the AC text stays, and a partial mark on them is logged as overridden with this sign-off. 0 real hits each in 17,231 past commands with tail or head and commit: (1) `eval 'set -o pipefail'; a | tail && git commit` is refused (the eval text is read with its own state); (2) a false pass: `bash -c 'a | tail && git commit' -o pipefail` passes (words after the `-c` code are read as options of the shell); (3) `(set -o pipefail; case x in a) y;; esac; a | tail && git commit)` is refused (a case arm's `)` is counted as the group close). The docstring and the change note list each.
- Accepted under D14 (this lane session, 2026-11-29): `set -opipefail`, `zsh --pipefail -c` and `options[pipefail]=on` stay refused; 0 in history, and the deny text names the form that passes.
- Rulings at the v3 merge (agent-evals-6b, formerly agent-evals-74, session ruling, not the user's, 2026-11-29): a process substitution is now stripped like `$(...)`, so a pipeline inside `<(...)` or `>(...)` no longer refuses a commit; a commit inside `$(...)`, backticks or `<(...)` after the pipeline passes, an accepted limit with no history count; the owner line in `claude/.claude/scripts/CLAUDE.md` was added by the orchestrating session itself.
- Close pass, complexity-reviewer ask on 83f575d50 (this lane session, 2026-11-29): accepted. A `|&` is split once, at the end of `command_steps`, and `pipe_parts` goes. By the reviewer's run, 0 of 717 commands from the test constants change verdict, and two hand-made shapes do, each to the right one: `( set -o pipefail; a ) |& tail && git commit` becomes refused, and `a | tail && { x; } |& cat; git commit` becomes passed. Each gets a test row.
- Close pass, smell-reviewer ask on 83f575d50 (this lane session, 2026-11-29): accepted as a reword, no code change. `without_process_substitutions` stays in `shell_command.py`; the line is in the spec's Plan Deviations.
- Close pass, test cull on 83f575d50 (this lane session, 2026-11-29): accepted. Three groups of missing rule-table rows are added, and five reader tests in `test_shell_pipelines.py` that repeat a rule-table row are deleted.
- Close pass, code-reviewer ask on 83f575d50, sign-off (agent-evals-6b, session ruling, not the user's, 2026-11-29): `a | tail && [[ p || q ]] && git commit` passes, accepted as a limit on the D16 and D17 terms; the AC text stays, and a partial mark on it is logged as overridden with this sign-off. 0 real hits in 18,639 distinct past commands with a piped tail or head and commit. The docstring and the change note list it. The `select` half of the ask is fixed in code.
- Close pass, fix-diff gate ask, sign-off (agent-evals-6b, session ruling, not the user's, 2026-11-29): the `|&` split stays. `a | tail && y |& { z; } > log; git commit` is now refused, accepted under the "a `}` with a redirection" limit; the AC text stays. 0 of 18,639 distinct past commands with a piped tail or head and commit hold `|& { ... } >`. A third correct verdict change: `a | tail && y |& { z; git commit; }` becomes refused. After the last gate, no further simplification: findings only.
- Close pass, OVERSIZED docs check (this lane session, 2026-11-29; new docs files 42%, limit 40%): 8 new docs files, none cut. `00-ticket.md`, `01-questions.md`, `02-research.md`, `03-decisions.md`, `acceptance-criteria.md`, `review-round1-shard-a.md` and `spec.md` are the files /eng-spec and its review write; the change note is the plan's step at `spec.md:188-189`.
- Plan-review nits, all fixed in 479b9ccc0: nit 1 (`with_closers_joined` prefix match) at `spec.md:107`; nit 2 (`pipefail_states`, which part of a pipeline stage) at `spec.md:114`; nit 3 (619 over two populations) at `spec.md:52`.
- Close pass, last gate's ask on `select` after `!`, `time` or `|&` (this lane session, 2026-11-29): the note line stands. The count now ran: 0 of 627,864 distinct past commands hold that shape.
- Close pass, last gate's nit on rows for the keyword after `|&` and for `a | tail && y |& { z; } > log; git commit` (this lane session, 2026-11-29): not taken. Both are accepted wrong verdicts, and a row would pin the wrong verdict.
- Close pass fix-diff gates on the v3 tree (2026-11-29). Round 1 (`git diff bd4c5b838 a27689f59`): PASS WITH WARNINGS, no critical or high, 4 low fixes and 1 medium ask, all handled. Round 2 (`git diff 691409975 e9c09af4c`, all 7 items fixed, AC1 to AC6 covered, none MISSING): PASS WITH WARNINGS, 1 low fix, 1 low ask, 1 nit. Check of the last fix (`git diff e9c09af4c 7656f63bd`, the same reviewer resumed): PASS, no new defect. Only plan files changed after it.
- Close pass simplify triage (`refactor simplify --diff f5f5bd98f` on the three `claude/.claude/scripts/lib` files, 2026-11-29): one ask, accepted. `log --mode simplify` ended in STOP: added lines rose from 1734 to 1778 (gate +3, shell_command.py +6, shell_pipelines.py +11, this file +9, spec.md +2, rule tests +20). The pass is not reported as a simplification.
- Code review of cd8e5ee8a, ruling on its ask (agent-evals-6b, session ruling, not the user's, 2026-11-29): a tail, a commit or a `bash -c` text behind `systemd-run` passes, accepted as a limit on the D16 and D17 terms; the AC text stays. A regex count over 627,864 distinct past commands found 0 of the three shapes. The same holds for `flock`, `xargs`, `parallel`, `watch`, `npx`, `mise exec`, `direnv exec`, `script -c` and `su -c`, with no count run. The docstring and the change note list them. The simplify log's growth from 1734 to 1778 added lines is accepted; the pass is not called a simplification.
