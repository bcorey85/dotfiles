# Lane: review — the review flywheel

Analyze the flywheel from five logs. Before you count a log, read its writer's usage header for the fields, and get its file from `~/.claude/scripts/telemetry/ledger-write --local-path <type>`.

- **Catches**: `review_metrics`, by `~/.claude/skills/review/log-review-metrics`. Never report `comment_noise`, nor `class_closed` or `fixed_classes` on rows dated before 2026-09-01.
- **Per-finding rows**: `review_run` and `review_finding`, by `~/.claude/skills/review/log-review-finding`. Keep only the newest row (latest `date`) per `finding_id` before any count.
- **Escapes**: `review_escape`, by `~/.claude/scripts/telemetry/log-escape`. Read `level` and `rule_id` from its `escape_text` file; `severity` is on legacy rows only.
- **Scans**: `scan_run`, by `~/.claude/scripts/telemetry/log-scan`.
- **Plans**: `spec_run`, by `~/.claude/scripts/telemetry/log-spec-run`.

## Instructions

1. **Locate the rows**: if the catches file is missing or empty, say so and stop. If the escapes file is missing or empty, analyze catches and say no escapes are logged yet; never read an empty escape log as proof of trust. The escapes, scans and plans files get a row only when `ledger-write` finds no ledger or its write fails (read its header). When it finds one, mark every number from those files partial, give each file's newest `date`, and never read a low or zero count from them as a result.

1a. **Per-gate contribution** — from the per-finding file. Skip with one line if it is missing or thin. Otherwise, per `gate`, with each `-deep` tier kept apart from its base agent:

- **Yield and denominator**: findings per run, and the share of runs with `n_findings=0`. Report the raw pair; read it with the next two before judging.
- **Action rate**: `actioned=fixed` over all its findings. `skipped_fp` is the false-positive rate; `deferred` is the branch-exit queue this gate is feeding.
  **Never rank a queue-output gate by cost-per-`fixed`.** Score `1 − skipped_fp/total` and cost per **real** finding (everything not `skipped_fp`) instead.
- **Marginal contribution**: for each finding, whether another gate named the same `file` within ±5 lines in the same branch. Mostly-shared = redundant with the loop; mostly-unique = not, whatever its cost.
- **Yield against `diff_loc`**: bucket runs by reviewed-diff size and report the buckets, never a pooled rate.

1b. **Scan precision** — from the scans file. Skip with one line if it is missing or empty. Score only the `prohibition` and `acceptance-stub` scans; report rows of any other `scan` as history, never as a current rate. Per active scan, reported beside the agent-gate numbers and never merged into them:

- **Precision**: `sum(confirmed) / sum(candidates)`, always with the raw pair. Trending toward zero → propose tightening or retiring the scan.
- **Did-not-run rate**: share of rows with `exit=2`. Any non-trivial rate makes every clean report since suspect.

1c. **Per-class recall** — join `kind=finding` rows and escape rows on `class`. Per class report the raw pair:

- **caught** = `kind=finding` rows of that class, listed by `gate`.
- **missed** = escape rows of that class, listed by `gate_missed`.
- **recall** = caught / (caught + missed), with both numbers beside it, never alone.

Read it by class, not by gate. Three corrections:

- **Attribute a miss only to a gate that could have caught it.** Read `gate_missed=eng-spec` rows in step 1d, never here.
- **A class with zero escapes is not a gate with perfect recall.** With no downstream capture point for the class, report recall as unmeasured and name the missing capture point.
- **A class with no value in the logging vocabulary cannot be scored.** Report a domain that scores under `other` as an instrument defect, never a recall number.

Headline = the LOWEST-recall class a reviewer owns. Never propose retiring a gate on unmeasured recall; propose the missing capture point first.

1d. **Planning denominator** — from the plans file. Skip with one line if it is missing or thin. The numerator is the `gate_missed=eng-spec` escapes from step 1c's missed side. Report defects per finalized plan AND per criterion (`sum(criteria)`). Report `sum(falsified)` beside them: sweep yield is `falsified / (falsified + eng-spec escapes)`; a yield trending to zero over 10+ plans means the sweep is not running or checks the wrong claims. Count `verdict=abandoned` rows separately, never drop them.

2. **Aggregate the catches** with jq/awk in a single pass (redirect to a temp file if long), scoped to the repo filter when one was passed. Compute:
   - **Run count** total and per repo. Exclude `lane=stage`, `lane=phase-gate` and `lane=test-audit` rows from all loop math; they feed only their own metrics below.
   - **Iteration distribution**: runs at `iter=0`, `1`, `2`. Read `2` beside the share of runs with `fixed > 0`. Count rows at `3` or `oneshot` apart: they predate the present counter.
   - **Disposition totals and per-run averages**: `fix` / `ask` / `nit`, plus `blocker` as a share of `fix`.
   - **False-positive rate**: `sum(skipped_fp) / sum(fixed + skipped_fp + ask)` across runs where triage ran. This is the key calibration signal.
   - **Ask rate**: `sum(ask)` over the same denominator. Exclude rows carrying `ask_outcome` from every yield denominator here; report their split (`accepted`/`rejected`/`modified`) beside the ask rate, counting only the newest `ask_outcome` row per `finding_id`. Rejected-heavy means the gate cries wolf.
   - **Test-intent yield**: firings = rows with `test_intent_ran=1`; findings = sum(`test_intent`). Findings-per-firing, split by `lane` (`phase-gate` = bug-pinning half, `test-audit` = cull + coverage-net + weak half).
   - **Cull volume**: sum(`culled`) and per-run average.
   - **Smell yield**: sum(`smells`) and findings per run. Compare against `class=smell|duplication` escape volume.
   - **Complexity escapes**: count `class=complexity` escape rows apart from `smell`/`duplication`. Zero rows means `/refactor simplify` has not run: check that before reading the count.
   - **Result distribution**: `PASS` / `PASS WITH WARNINGS` / `NEEDS CHANGES`, with `NOT DISPATCHED` as its own bucket. Any other value on a pre-2026-09-01 row counts as no-verdict-recorded.
   - **Escapes**, from the escapes file: counts by `gate_missed`, by `class`, by `stage_found` and by `miss_reason`; level mix (legacy rows by `severity`); per repo; by `lane` (`eng-spec` vs bare `code`); `guard` distribution split by `gate_missed`. Headline per gate: **escape ratio** = its escapes vs. its catch volume over the same period.

3. **Interpret** — flag every hit:

| Signal                                              | Threshold            | Action                                                                                                                                                                                                                                       |
| --------------------------------------------------- | -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| FP rate                                             | > 30%                | reviewer over-flagging; name the false-finding class from the transcripts before any suppression rule goes into code-reviewer                                                                                                                |
| nit volume                                          | avg > 4/run          | reporting bar too low                                                                                                                                                                                                                        |
| blocker share                                       | > 15% of `fix`       | flag used for emphasis; check the tagged lines against the must-fix rules in `severity-core.md`                                                                                                                                              |
| test_intent                                         | frequent > 0         | bug-pinning recurring; reinforce spec-first test writing in coders                                                                                                                                                                           |
| culled                                              | not trending to 0    | the coder overproducing tests; name the test class from the transcripts before any budget rule goes into `coder-core`. Sustained 0 at healthy volume = the coder's test volume holds                                                        |
| test-intent yield                                   | ≈ 0 over 10+ firings | tighten trigger at the dead lane's dispatch site (`code` phase gate or `test-audit`) or drop that half                                                                                                                                       |
| drift-gate escapes                                  | recurring            | phase drift gates untrustworthy; raise more phases to `risk: high` until zero                                                                                                                                                                |
| walkthrough / cc / pr-human `class=bug`             | any cluster          | reviewer missing real bugs; name the missed class from the escape rows before any rule goes into code-reviewer                                                                                                                               |
| pr-bot escapes                                      | recurring class      | fold that class into the in-loop reviewer's domain (the lens runs too late)                                                                                                                                                                  |
| eng-spec escapes                                    | any volume           | never a review miss; remediate upstream in `/eng-spec` only. `plan-drift` clusters = criteria written un-runnable; `bug` clusters = wrong domain model in spec. Healthy shape = caught at phase-gate; arriving at `verify` / pr-human is not |
| walkthrough share of escapes                        | rising               | the skim dial: near-zero at healthy catch volume = walkthrough redundant, skimming safe; rising = walkthrough is load-bearing                                                                                                                |
| guard `none` share, plan-stage rows                 | rising               | finalization sweep waved through. Weight rungs 1–2 (`type` / `convention`); `rule`-heavy = guards parked in prompt budget                                                                                                                    |
| smell / duplication escapes                         | dominating           | smell gate not closing its gap; check its size trigger fires before re-tuning its prompt                                                                                                                                                     |
| escapes ≈ 0 with healthy catches                    | sustained            | gates earning trust; low-risk phase boundaries stay mechanical                                                                                                                                                                               |
| smell yield ≈ 0 over 10+ firings with smell escapes | —                    | specialist prompt or prior-art search too weak; read transcripts before tuning                                                                                                                                                               |
| smell never firing                                  | healthy volume       | size trigger miscalibrated; recheck `SMELL_MIN_ADDED_LINES` in `scripts/review/review_core.py`                                                                                                                                               |
| one smell category dominating                       | —                    | strengthen matching coder-core write-time rule (cheaper to prevent)                                                                                                                                                                          |

4. **Report**: a short table of the numbers, then the flags from step 3 (or "calibration looks healthy"). Note once that metrics are counts only: refining the reviewer's rules needs the review transcripts.
