DUCK     Phase 1: Adds `lib/launched_command.py` (option tables plus a reader that returns words or shell text), replaces `land_lane_calls.launched_command_starts` with it, keeps the any-Python-word backstop, and adds gate tests, reader tests and a change note.
DUCK     Phase 2: Close-branch review, one fix pass, fix-diff gate, recap. It adds no behavior.

BLOCKER  Phase 1 #2 (`watch -x` and `parallel -q` read as joined text)  Commands that run land_lane.py and are denied today start passing the gate. This breaks AC9 and AC5. `watch -x bash -c 'python3 land_lane.py x'`: old = True, new = False, because joining loses the `-c` text. Plain `watch`/`parallel` forms with an inner `bash -c` are AC9 denials lost as well. The join newly denies allowed commands: `watch -x rg 'a|land_lane.py' docs`, `watch -x rg '(land_lane.py)' docs`, `parallel rg {} docs ::: 'a;land_lane.py'`. Remedy: with `-x`/`--exec` (watch, also in a cluster such as `-tx`, `-xn 1`) or `-q`/`--quote` (parallel) return `words`; for plain watch/parallel keep the old unjoined `nested_code_text` read too, or rule those denials away. Tests: `watch -x bash -c 'python3 X x'`, `watch --exec sh -c 'env X x'`, `watch -tx bash -c 'timeout 5 X'`, `watch -x rg 'a|X' docs` (allowed). Enumerated: 28 of 42 launcher front x inner shell forms go from denied to allowed. Exercised for watch, declared-only for parallel -q.

GAP      AC9 against AC8  AC9 holds every denial; AC8 allows three forms denied today. AC9 needs an "except the AC8 forms" wording. `flock -c 'land_lane.py' /tmp/l` also goes from denied to allowed (real flock rejects it, rc 64).

NIT      Phase 1 #6  No owning criterion for the sweep; say which difference classes stop the phase. A denied-to-allowed difference outside AC8 stops it.

NIT      Phase 1 #2  `runs_through_launcher` (`shell_command.py:153`) keeps its own exec-word literal; pre-existing, stays.

VERDICT: NEEDS CHANGES (1 blocker, 1 gap)
