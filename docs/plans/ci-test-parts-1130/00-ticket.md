# Split the dotfiles GitHub test run across parallel jobs

Source: ~/agent-evals/queue/split-the-dotfiles-github-test-run-across-parallel.md

## Split the dotfiles GitHub test run across parallel jobs
## Context

Files: dotfiles `.github/workflows/script-tests.yml` and `tests/parallel_tests.py`.

The last script-tests runs took 11 to 17 minutes. Run 46352593257: 9256 tests in 276 files, 962.8 s wall clock, 3840.8 s summed, one job on one runner. Four files hold 1848 s of it: test_review_loop_script 646 s, test_review_fix_script 626 s, test_git_discipline_gate 363 s, test_verify_branch_script 212 s. Full suites now run only on GitHub, so each landing waits for this run, and the user called the wait unacceptable on 2026-11-30.

`tests/parallel_tests.py` already splits a heavy file by position (`SHARDS`). It has no way to run one part of the whole job list on one machine.

What it lets the toolkit delete: nothing.

## Done when
- A GitHub matrix runs the job list in parts, one runner each, and one final job fails when any part fails, is cancelled or is missing.
- The parts together run every test the single job runs: the summed count equals the single-run count on the same hash.
- The slowest part ends in under five minutes on two runs in a row.
- `pull_keep_index.py` and the CI wait scripts still read one verdict for the run.

## Comments

none
