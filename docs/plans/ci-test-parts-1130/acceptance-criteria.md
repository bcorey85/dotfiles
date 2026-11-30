# Acceptance Criteria — ci-test-parts-1130

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — Running one part of the suite on a scratch repo runs its share of the tests, prints the usual per-file lines and a total, and writes one line of report for that part.
- **AC2** — Running all the parts of a scratch repo that holds one split file and some plain files runs every test exactly once, and checking their reports passes with the same total a single run gives.
- **AC3** — Checking the reports fails, with one line per problem, when a part's report is absent.
- **AC6** — A part whose tests do not pass exits non-zero.
- **AC8** — `bash tests/run.sh --part I/N --report FILE` runs the same steps for that part, never reads the markdown-only scope, and records no suite receipt.
- **AC10** — With no part named, `bash tests/run.sh` and `python3 tests/parallel_tests.py [files]` keep their output, exit codes, summary file and receipt.

## Manual only

- **AC11** — Every runner computes the same job order, so no test file is dropped or run twice when the parts are on different machines.
  Reason: a job list that differs between runners fails the final check loudly (job missing or reported twice), and a unit test of directory order depends on the filesystem.
- **AC4** — Checking the reports fails when a part's report is unreadable, repeated, names a different part count, or when a part ran no test.
  Reason: the test bar of the toolkit script rules; read in the code and tried by hand.
- **AC5** — Checking the reports fails when a test process ran fewer tests than it took, or when the files and shards in the reports differ from the full job list.
  Reason: the test bar; `count_problems` has its own tests, and the GitHub check runs it on every file.
- **AC7** — A part spec that is not "I/N" with 1 <= I <= N stops with exit 2 and says the expected form.
  Reason: the test bar; tried by hand.
- **AC9** — `bash tests/run.sh` with any other argument prints a usage line and exits 2 before any step.
  Reason: the test bar; tried by hand.
- **AC12** — The final job keeps the name `script-tests`, and the matrix job is named `part`.
  Reason: workflow text; read in the diff and in the GitHub run.
- **AC13** — A short page in `docs/` tells a reader how the run is split, what the final job proves, how to change the part count, and how to refresh the heavy-file list and the shard counts.
  Reason: a docs page; read.
- **AC14** — A GitHub matrix runs the job list in parts, one runner each, and one final job fails when any part fails, is cancelled or is missing.
  Reason: needs GitHub runners; shown by the branch's cancelled run, whose `script-tests` job must end failed (a failed part itself is not observed).
- **AC15** — The parts together run every test the single job runs: the summed count equals the single-run count on the same hash.
  Reason: needs a GitHub run; compared to the count unittest loads from every test file at that hash (9360 on 95af50315).
- **AC16** — The slowest part ends in under five minutes on two runs in a row.
  Reason: wall-clock time on GitHub runners.
- **AC17** — `pull_keep_index.py` and the CI wait scripts still read one verdict for the run.
  Reason: needs a real green run in parts and a real cancelled run; no verdict reader may call the cancelled run green.
