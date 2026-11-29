# Design Decisions — land-lane-calls-1128

> Research: ./02-research.md
> Status: 11/11 resolved

Ruled by the fix/land-lane-launcher-options lane on 2026-11-28, under the lane brief's permission to rule on its own
recommended choices inside the Done when.

## Queue

- [x] DP1. Where the launcher option facts and their reader live — from backend-architect
- [x] DP2. Which launchers and options are covered — from backend-architect
- [x] DP3. Launched command text (`watch 'X'`, `flock f -c 'X'`, `parallel 'X {}'`) — from backend-architect
- [x] DP4. The "any Python word" start candidate — from backend-architect
- [x] DP5. How a launched command is judged — from backend-architect
- [x] DP6. Whether the first plain word stays a candidate — from backend-architect
- [x] DP7. Launchers told to exec, and joined text — from plan review
- [x] DP8. AC9 wording — from plan review

## Resolved

### 1. Where the facts live (DP1)

- **Choice:** a new `claude/.claude/scripts/lib/launched_command.py` holds the per-launcher option facts and the reader that gives the launched command. `land_lane_calls.py` imports it.
- **Reasoning:** `shell_command.py` has no launcher option table and is over 1000 lines, and the owner rules bar a per-gate table.
- **Alternatives rejected:** a table in `shell_command.py` (grows a file over the size limit); a table in `land_lane_calls.py` (a second gate that needs it would copy it and drift).
- **Trade-off accepted:** one more module, and one owner line for `claude/.claude/scripts/CLAUDE.md`. This lane never edits that file: the line goes to the orchestrating session as a proposal.

### 2. Coverage (DP2)

- **Choice:** xargs (GNU and BSD), watch and flock in full, with flock's lock word; parallel's common value options, the rest named as a known limit in the docstring. Exact long names and `--name=value` only; no abbreviated long options.
- **Reasoning:** these four are LAUNCHER_PROGRAMS, and all have the defect. flock with no option is the second real shape in the transcripts. No transcript step abbreviates a long option.
- **Alternatives rejected:** xargs and watch only (`flock /tmp/l land_lane.py` still lands a lane); every parallel option (about 80, for a program with no real use here).
- **Trade-off accepted:** an abbreviated long option (`xargs --max-a 1 land_lane.py`) and an unlisted parallel option still pass.

### 3. Launched text (DP3)

- **Choice:** the text that watch and parallel hand to a shell, and the text after flock's `-c`/`--command`, is read through `runs_land_lane`.
- **Reasoning:** the programs run that text, so `watch -n 1 'land_lane.py x'` lands a lane as the unquoted form does. The toolkit rule fixes every shape of one kind in one change. A command that only names the script in quotes (`echo`, `watch 'rg land_lane.py'`) stays allowed.
- **Alternatives rejected:** flock `-c` only, or none (a quoted command behind watch lands a lane with no denial).
- **Trade-off accepted:** a few lines past the ticket's two literal forms.

### 4. Any Python word (DP4)

- **Choice:** keep it as a backstop candidate.
- **Reasoning:** it denies a Python run behind an option the table does not list; it is today's behavior.
- **Alternatives rejected:** dropping it (a Python run behind an unlisted option lands a lane).
- **Trade-off accepted:** `xargs rg -e python3 land_lane.py` stays denied, as today.

### 5. How a launched command is judged (DP5)

- **Choice:** recurse into `step_runs_land_lane` on the launched words, in place of the `program_runs_script` and `nested_code_text` pair.
- **Reasoning:** one reader covers wrappers, nested launchers, shell `-c` text and hook-python.
- **Alternatives rejected:** changing the index only (`xargs env land_lane.py` and `xargs -n 1 timeout 5 land_lane.py` still land a lane).
- **Trade-off accepted:** none.

### 6. First plain word (DP6) (reversed by 11)

- **Choice:** replace it with the exact start; for find, only the words after `-exec` and `-execdir`.
- **Reasoning:** a lock file, an xargs argument file or a find path named land_lane.py runs nothing.
- **Alternatives rejected:** keeping it as an extra candidate (`flock land_lane.py rg x` is refused though it runs nothing).
- **Trade-off accepted:** none.

### 7. Launchers told to exec, and joined text (plan review BLOCKER)

- **Choice:** watch with `-x`/`--exec` (also in a cluster) and parallel with `-q`/`--quote` run `words`, not `text`. For plain watch and parallel, a shell `-c` text among the unjoined words is read too, as today, so no denial is lost. parallel's command ends at its `:::`-family words.
- **Reasoning:** joining loses the `-c` quoting, so `watch -x bash -c 'python3 land_lane.py x'` goes from deny to allow; that run reaches the script.
- **Alternatives rejected:** ruling the lost denials away (AC9 holds them).
- **Trade-off accepted:** plain `watch bash -c 'python3 land_lane.py x'` stays denied, though watch does not reach the script there.

### 8. AC9 wording (plan review GAP) (replaced by 11)

- **Choice:** AC9's last sentence: "The only exceptions run nothing: the AC8 forms, an option value that is land_lane.py or a shell name, a quoted watch or parallel text whose command is another program (`watch 'cat tools/land_lane.py'`), and `flock -c 'land_lane.py' /tmp/l`, which flock rejects." Ruled by this lane on 2026-11-28.
- **Reasoning:** AC8 and AC9 contradicted each other. AC9 is this lane's own derived criterion, not the ticket's Done when.
- **Alternatives rejected:** dropping AC8 (DP6 settles it).
- **Trade-off accepted:** none.

### 9. AC9 exception for a flock lock file named for ssh or eval (review finding) (allowed half replaced by 11)

- **Choice:** AC9's exception list gains "a flock lock file named for ssh or eval, when the command after it is not land_lane.py". Ruled by session agent-evals-c3-owner on 2026-11-28. Condition: `flock /tmp/ssh land_lane.py x` and `flock eval land_lane.py x` stay denied; `flock /tmp/ssh rg 'land_lane.py x'`, `flock ssh echo 'land_lane.py x'` and `flock eval echo 'land_lane.py x'` pass. A test in `LandLaneGateTest` pins all five.
- **Reasoning:** such a lock file runs nothing, and the command after it decides.
- **Alternatives rejected:** none.
- **Trade-off accepted:** none.

### 10. Change note failure count (review finding)

- **Choice:** the change note's count line is fixed to the measured numbers against base 2b911de22. Ruled by session agent-evals-c3-owner on 2026-11-28.
- **Reasoning:** the first count was wrong.
- **Alternatives rejected:** none.
- **Trade-off accepted:** none.

### 11. Strictly additive detector (second review cap)

- **Choice:** the launched-command candidates of base stay as they are, beside the new reader, so no denial is lost. DP6 is reversed and AC8 is withdrawn. AC9 reads "Every land_lane.py denial and allowance that held before this change still holds, except that AC2-AC6 forms become denied." The denied-to-allowed list is empty. This replaces block 8 and the allowed half of block 9; `flock /tmp/ssh land_lane.py x` and `flock eval land_lane.py x` stay pinned as denied. `shell_command.py` and its test go back to base and the process-substitution code goes. Ruled by session agent-evals-c3-owner on 2026-11-28.
- **Rework of AC9:** AC9 gains "and a launcher inside another launcher or its text is judged as the bare launcher is, over-denials included"; "its text" means only text the launcher itself runs (AC4, AC6), so a land_lane.py name in a quoted data string (`xargs rg 'land_lane.py'`, AC7) stays allowed. Ruled by session agent-evals-c3-owner, 2026-11-28; owner check prints session, no Done when line changes.
- **Reasoning:** the fix rounds grew into a shared parser and lost denials there.
- **Alternatives rejected:** fixing the seven findings in `shell_command.py` with a third AC9 reword.
- **Trade-off accepted:** forms such as `flock land_lane.py rg x` and `watch 'cat tools/land_lane.py'` stay denied as today, and redirect forms that pass today (`xargs -n 1 < list land_lane.py`, `timeout 5 < l land_lane.py`) keep passing, named in the Known limits.

## Direction & Constraints

- The architect found `shell_command.py` holds no launcher value options; only the program names.
- `LAUNCHER_PROGRAMS` and `runs_through_launcher` stay as they are: `git_commit_calls.py`, `wait_loop_gate.py`, `shell_statements.py` and `CODE_RUNNERS` read them.
- `xargs -in X` sets the replace string to `n`; `xargs -i`, `-e`, `-l` and watch `-d` take only an attached value. `skip_options(..., clusters_take_values=True)` alone reads `-in` wrong.
- No full suite on this machine (the user's ruling of 2026-11-28, from the lane brief). Automated Verification names only touched test files and lint. Every review launch passes `--skip-gate full-check`, as agent-evals-c3-owner asked on 2026-11-28; the GitHub script-tests run on the pushed hash is the suite result.
- Never run land_lane.py. Never edit a CLAUDE.md, `settings.json` or `orchestration.md`.
- Out of scope, queue candidates: `find -ok`/`-okdir`, `ssh host X` as separate words, `parallel ::: 'X'`, `su -c` and `script -c` text.
- Criteria walk, ruled by this lane on 2026-11-28: a cut-off launcher command (`xargs -n`, `flock f -c`, `watch -n`) runs nothing and is allowed; DP2's abbreviated long options and unlisted parallel options stay a known gap; AC6 stays (DP3); the DP4 over-denial stays.
