# One command prints the weekly usage percent the status line shows

The weekly percent reaches this machine only on the status line's stdin, so a session that needs it reads a lane's
pane by hand. The status line now saves its weekly reading, and `--weekly` prints the saved one. Criteria owner:
session (queue item `orchestrator-backlog-checks-cannot-read-the-weekly`).

## Scope

- In: `claude/.claude/statusline-command.sh`, a new `tests/scripts/test_statusline_command.py`, one owner line in
  `claude/.claude/scripts/CLAUDE.md`, one change file under `docs/changes/`.
- Out: `settings.json`, `.gitignore`, every other CLAUDE.md, `git_discipline_gate.py`, `phase_asks.py`,
  `review_asks.py`, `review_fix.py`, `script_utils.py`, `pull_keep_index.py`, `tests/parallel_tests.py`, the
  memory-cap gate. No credential file or auth token is read, no service is called, no package is added.

## Phase Status

- [x] Phase 1: save the weekly reading and print it (risk: medium)

## Phase 1: save the weekly reading and print it

1. The existing jq call is the one parser. Put it in a function that takes the JSON text, and add two fields to it:
   `.transcript_path` and `.reading_at`. A render parses with one jq call, as now. Clear the variables it sets first,
   so a value in the environment never stands in for a field.
2. A render whose input has a weekly percent and reset time saves the reading to
   `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/state/usage-limits.json`: a temp file in that folder, then `mv`. The file
   keeps the stdin shape and holds only these fields:
   `{"rate_limits":{"seven_day":{"used_percentage":63.4,"resets_at":1796000000}},"reading_at":1795900000}`.
   Build it with `printf` from the parsed values, with no jq call, and only when the percent is a number and both
   times are whole numbers.
3. The reading time is the transcript's mtime, `stat -c %Y` or else `stat -f %m` (macOS). No transcript path, or a
   file that is gone: save nothing. Never use now.
4. Before saving, read the saved file through the parse function (a render then makes a second jq call; skip it when
   no file exists). Keep the saved reading when its window is later (a larger `resets_at`), or when the window is the
   same and its percent is higher. A bad saved file is replaced. The same percent in the same window is replaced only
   by a newer reading time. Compare percents without bash integer math, since they can be decimal.
5. The save runs in a subshell with its output discarded and its failure ignored. It never changes the status line's
   stdout, stderr or exit code. A missing state folder is created.
6. `bash statusline-command.sh --weekly` reads no stdin, writes nothing, and reads the saved file through the same
   parse function, rounding and reset-time text as the status line (split these out of `rate_limit_info` into
   functions both use). It prints `weekly: 63% used, resets in 2d4h, reading 3m old` and exits 0. Otherwise it prints
   one line that says which case holds, with no percent, and exits 1: no saved reading; a saved file that is bad
   (name the file); a reset that has passed (with the reading's age). Any other argument keeps today's render.
7. The age uses the same duration text as the reset time.
8. Owner line in `claude/.claude/scripts/CLAUDE.md`: the weekly usage percent and reset time are read with
   `statusline-command.sh --weekly`, never from a pane's status line.
9. Change file (kind fix): `python3 ~/agent-evals/bin/build_changes.py new "<title>" --by
   claude-code/claude-opus-5-5 --root /home/brandon/dotfiles-weekly-percent-command/docs/changes`, then
   `build_changes.py` with the same `--root`. Name each new test as `file::test`. Its Result says what the toolkit can
   delete: the by-hand pane read of a lane's status line.

Keep the script working under bash 3.2 (macOS) and Linux.

Size estimate: 60 lines of script, 170 lines of tests.

### Test cases

In `tests/scripts/test_statusline_command.py`. Each runs the real script with a sample stdin JSON, a temp
`CLAUDE_CONFIG_DIR` and `HOME`, and a transcript file whose mtime the test sets.

- A render then `--weekly`: the same rounded percent and reset text in both outputs, and the age of the transcript.
- The render's stdout equals a fixed expected byte string, with the save working and with a state path that cannot be
  written (a file where the folder must be); stderr is empty both times.
- The saved JSON holds exactly the three values.
- No saved reading; a saved file that is not JSON; one with fields missing; a reset that has passed: each prints its
  own line with no `%`, exit 1.
- `--weekly` leaves the config folder unchanged.
- A lower percent in the same window, and an earlier window: the saved file keeps its bytes. A higher percent and a
  later window with a lower percent each replace it.
- No transcript path, and a transcript that is gone: no file is saved.
- Input with no rate limits saves nothing.

#### Automated Verification

- [ ] **Status line tests**: the cases above - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_statusline_command.py`
- [ ] **Lint**: the changed files - `bash tests/lint.sh tests/scripts/test_statusline_command.py`

## Plan Deviations

- Ruling by session agent-evals-6b, 2026-11-28: the design is approved with three changes: only the seven-day
  percent, its reset time and the reading time are saved; the checkout's `git status` stays clean after a save, with
  no `.gitignore` edit; no transcript file means no save.
- Ruling by session agent-evals-6b, 2026-11-28: the script's size (+130/-25, then +137/-25 after the jq fix, against the estimate of 60) stands. Nothing
  further is added, and the review looks for lines to cut in the save rule.

- 2026-11-28: Adopt plan change. Ruled by the session, not the user at 2026-11-28 21:28.

  The ruling: AC4 exempts input where a field holds an array; the jq guard and its test stay. It stops input text from running as a command, and the saved file adds a second input to that eval. Ruled by agent-evals-6b (session, 2026-11-28), relayed by this lane.

  The disagreement:
  PLAN-IMPACT: claude/.claude/statusline-command.sh:13 [plan-drift] — `def scalar: if type == "array" then error("array")` contradicts AC4, "The status line prints the same bytes as before on the same input". Any array value now aborts jq at that field, so every later field is blank (cases above). It also prints a new stderr line, `jq: error (at <stdin>:1): array`. Rejecting arrays is right: in the old parse, `@sh` on a multi-item array reached `eval` as `x='1' 'touch' …` and could run it as a command. Byte parity there would mean running that command again. AC4 should exempt array values. This input is malformed. I found no sign that Claude Code sends arrays in these fields. acceptance_criteria: AC4 kind: narrow

- Ruling by session agent-evals-6b, 2026-11-28: AC4 is narrowed. It exempts input where a field holds an array; the
  jq guard and its test stay. The guard stops input text from running as a command, and the saved file adds a second
  input to that eval.
- Ruling by session agent-evals-6b, 2026-11-28: the ask for a lock around the save is rejected, and AC7 is narrowed.
  AC7 holds between renders that do not overlap; an overlapping pair can leave a real, slightly lower reading until
  the next render of the higher session.
- Ruling by session dotfiles-weekly-percent-command, 2026-11-28: the review stop's two weak-assertion findings in
  `tests/scripts/test_statusline_command.py` are accepted. Both are fixed.
