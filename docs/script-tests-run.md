# The script-tests GitHub run

The workflow `.github/workflows/script-tests.yml` runs the suite as parts.

## How it is split

- Job `part` is a matrix of six legs, one runner each. Leg I runs `bash tests/run.sh --part I/6 --report FILE`.
- `tests/suite_parts.py run` takes every Nth job of the job list, starting at the Ith. The list is `build_jobs()` in
  `tests/parallel_tests.py`: heaviest file first, then largest, then by name, so every runner computes the same list.
- A part never reads the markdown-only scope, and writes no suite receipt.
- Each leg writes its report, one line of JSON: the jobs it ran with their test counts. A leg that passes publishes it as the
  job output `part-I`.

## What the final job proves

Job `script-tests` runs after every leg, even a failed or cancelled one. It fails when any part did not succeed.
Then `python3 tests/suite_parts.py check` reads the reports and fails unless every part of 1..N reported once, no
part was empty, the jobs together are exactly the job list, and each file's processes ran every test it holds.
Its last line is the total test count, which equals a single run's count.

## Change the part count

1. Edit `matrix.part` in the `part` job: one number per part.
2. Edit the `outputs` list of the `part` job: one `part-I` line per part.

The count N reaches the script through `strategy.job-total`.

## Refresh the heavy list and the shard counts

- `HEAVY_FIRST` in `tests/parallel_tests.py` lists the slowest files in order of measured seconds per process. Take
  the seconds from the per-file lines of the six part logs, where a sharded file's line is one process; in a single
  run the line is the sum over its processes, so divide it by the file's `SHARDS` count. Then reorder the list.
- `SHARDS` names the files that run as several processes; a process of a file must never run no test. Raise a file's
  count when it ends last, and keep every part under five minutes.
