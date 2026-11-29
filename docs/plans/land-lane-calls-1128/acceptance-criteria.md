# Acceptance Criteria — land-lane-calls-1128

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — A test in tests/scripts/test_git_discipline_gate.py denies `xargs -n 1 land_lane.py <path>` and `watch -n 1 land_lane.py <path>` and still allows a command that only names land_lane.py inside a quoted string.
- **AC2** — A session that runs land_lane.py behind an xargs option that takes a value (`-n 1`, `-n1`, `-I {}`, `-P2`, `-a list`, `--max-args 1`, `--max-args=1`) or behind `--` is refused with the same land_lane.py-pushes-to-master reason as a bare run.
- **AC3** — A session that runs land_lane.py behind a watch option that takes a value (`-n 1`, `--interval 1`, `--interval=1`, `-d`, `-dn`) is refused with the same reason.
- **AC4** — A session that runs land_lane.py behind flock, with or without its lock file and options (`flock /tmp/l land_lane.py`, `flock -w 5 /tmp/l land_lane.py`, `flock /tmp/l -c 'land_lane.py x'`), is refused.
- **AC5** — A session that runs land_lane.py behind a launcher plus a wrapper or shell (`xargs env land_lane.py`, `xargs timeout 5 land_lane.py`, `xargs -n 1 bash -c 'land_lane.py x'`, `find . -exec env land_lane.py {} \;`, or one launcher inside another) is refused.
- **AC6** — A session that hands land_lane.py to watch or parallel as one quoted command (`watch -n 1 'land_lane.py x'`, `parallel 'land_lane.py {}' ::: a`) is refused, because those programs run that text.
- **AC7** — A launcher that only names land_lane.py as data stays allowed: `xargs rg land_lane.py`, `xargs -n 1 echo "land_lane.py x"`, `watch -n 1 'rg land_lane.py'`, `flock /tmp/l -c 'rg land_lane.py'`, `parallel -j 4 'rg land_lane.py' ::: a`.
- **AC8** — Withdrawn (03-decisions.md, 11).
- **AC9** — Every land_lane.py denial and allowance that held before this change still holds, except that AC2-AC6 forms become denied, and a launcher inside another launcher or its text is judged as the bare launcher is, over-denials included. "Its text" means only text the launcher itself runs (AC4, AC6); a land_lane.py name in a quoted string that is data (`xargs rg 'land_lane.py'`, AC7) stays allowed.

## Manual only

None.
