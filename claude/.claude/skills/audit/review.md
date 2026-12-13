# Lane: review — the review flywheel

Analyze the flywheel from five logs. Before you count a log, read its writer's usage header for the fields, and get its file from `~/.claude/scripts/telemetry/append-jsonl-row --local-path <type>`.

- **Catches**: `review_metrics`, by `~/.claude/skills/review/log-review-metrics`. Never report `comment_noise`, nor `class_closed` or `fixed_classes` on rows dated before 2026-09-01.
- **Per-finding rows**: `review_run` and `review_finding`, by `~/.claude/skills/review/log-review-finding`. Keep only the newest row per `finding_id` before any count; use append order for rows with the same `date`.
- **Escapes**: `review_escape`, by `~/.claude/scripts/telemetry/log_escape.py`. Read current `level` and `rule_id` from the primary escape row, not `escape_text`. Use `severity` on legacy rows only.
- **Scans**: `scan_run`, by `~/.claude/scripts/telemetry/log-scan`.
- **Plans**: `spec_run`, by `~/.claude/scripts/telemetry/log-spec-run`.

## Instructions

1. **Locate the rows**: if the catches file is missing or empty, say so and stop. If the escapes file is missing or empty, analyze catches and say no escapes are logged yet; never read an empty escape log as proof of trust. On a machine that had a ledger, mark windows before 2026-12-08 as partial for the escapes, scans and plans files, and never read a low or zero count there as a result.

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
- **missed** = live escape rows of that class with no `failed` entries, listed by `stage_found`.
- **recall** = caught / (caught + missed), with both numbers beside it, never alone.

Read it by class, not by gate:

- Attribute legacy misses only to the source named by `gate_missed`. Use walkthrough comparisons only for legacy rows. Count legacy `gate_missed=eng-spec` rows separately in step 1d.
- **A class with zero escapes is not a gate with perfect recall.** With no downstream capture point for the class, report recall as unmeasured and name the missing capture point.
- **A class with no value in the logging vocabulary cannot be scored.** Report a domain that scores under `other` as an instrument defect, never a recall number.

Headline = the LOWEST-recall class a reviewer owns. Never propose retiring a gate on unmeasured recall; propose the missing capture point first.

1d. **Planning denominator** — from the plans file. Skip with one line if it is missing or thin. Use `gate=plan-reviewer` findings to report current plan-review catches per finalized plan and per AC (`sum(criteria)`). Report `sum(falsified)` beside them. For comparable legacy windows only, show `gate_missed=eng-spec` counts and compute `falsified / (falsified + eng-spec escapes)`. Count `verdict=abandoned` rows separately, never drop them.

2. **Aggregate the catches** with jq/awk in a single pass (redirect to a temp file if long), scoped to the repo filter when one was passed. Compute:
   - **Run count** total and per repo. Exclude `lane=stage`, `lane=phase-gate` and `lane=test-audit` rows from all loop math; they feed only their own metrics below.
   - **Iteration distribution**: runs at `iter=0`, `1`, `2`. Read `2` beside the share of runs with `fixed > 0`. Count rows at `3` or `oneshot` apart: they predate the present counter.
   - **Disposition totals and per-run averages**: `fix` / `ask` / `nit`, plus `blocker` as a share of `fix`.
   - **False-positive rate**: `sum(skipped_fp) / sum(fixed + skipped_fp + ask)` across runs where triage ran. This is the key calibration signal.
   - **Ask rate**: `sum(ask)` over the same denominator. Exclude rows carrying `ask_outcome` from every yield denominator here; report their split (`accepted`/`rejected`/`modified`) beside the ask rate, counting only the newest `ask_outcome` row per `finding_id`. Rejected-heavy means the gate cries wolf.
   - **Test-intent yield**: firings = rows with `test_intent_ran=1`; findings = sum(`test_intent`). Findings-per-firing, split by `lane`. Only `/test-audit` writes these rows now (`lane=test-audit`); `lane=phase-gate` rows are history. The Close pass dispatches the test-intent reviewer but logs no test-intent row, so report its firings as unobserved, never as zero.
   - **Cull volume**: sum(`culled`) and per-run average.
   - **Smell yield**: sum(`smells`) and findings per run. Compare against `class=smell|duplication` escape volume.
   - **Complexity escapes**: count `class=complexity` escape rows apart from `smell`/`duplication`. Measure `/refactor simplify` activity from its `gate=complexity-reviewer` run rows, not the number of complexity escapes.
   - **Result distribution**: `PASS` / `PASS WITH WARNINGS` / `NEEDS CHANGES`, with `NOT DISPATCHED` as its own bucket. Any other value on a pre-2026-09-01 row counts as no-verdict-recorded.
   - **Escapes**, from the escapes file: use live rows with no `failed` entries for escape counts and ratios. Count by `class`, `stage_found`, `miss_reason`, level, repo and lane. For legacy rows use `severity` and compare catch volume only with the source named by `gate_missed`. Report the credited share (`credit_at`). Report live rows with nonempty `failed` separately as instrument failures: give their count, share of live rows, and failed facts.

3. **Interpret** — flag every hit:

| Signal                                              | Threshold            | Action                                                                                                                                                                                                                                       |
| --------------------------------------------------- | -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| FP rate                                             | > 30%                | reviewer over-flagging; name the false-finding class from the transcripts before any suppression rule goes into code-reviewer                                                                                                                |
| nit volume                                          | avg > 4/run          | reporting bar too low                                                                                                                                                                                                                        |
| blocker share                                       | > 15% of `fix`       | flag used for emphasis; check the tagged lines against the must-fix rules in `severity-core.md`                                                                                                                                              |
| test_intent (`test-audit` rows)                     | frequent > 0         | bug-pinning recurring; reinforce spec-first test writing in coders                                                                                                                                                                           |
| culled                                              | not trending to 0    | the coder overproducing tests; name the test class from the transcripts before any budget rule goes into `coder-core`. Sustained 0 at healthy volume = the coder's test volume holds                                                        |
| test-intent yield                                   | ≈ 0 over 10+ firings | tighten the `/test-audit` trigger or drop that half; Close-pass firings are unobserved, so no verdict on them                                                                                                                                       |
| legacy drift escapes (`gate_missed`)               | recurring            | phase drift gates untrustworthy; raise more phases to `risk: high` until zero                                                                                                                                                                |
| cc / pr-human `class=bug`             | any cluster          | reviewer missing real bugs; name the missed class from the escape rows before any rule goes into code-reviewer                                                                                                                               |
| pr-bot escapes                                      | recurring class      | fold that class into the in-loop reviewer's domain (the lens runs too late)                                                                                                                                                                  |
| legacy eng-spec escapes                             | any volume           | never a review miss; remediate upstream in `/eng-spec` only. `plan-drift` clusters = criteria written un-runnable; `bug` clusters = wrong domain model in spec. Healthy shape = caught at phase-gate; arriving at `verify` / pr-human is not |
| legacy walkthrough share of escapes                 | rising               | the skim dial: near-zero at healthy catch volume = walkthrough redundant, skimming safe; rising = walkthrough is load-bearing                                                                                                                |
| smell / duplication escapes                         | dominating           | smell gate not closing its gap; check its size trigger fires before re-tuning its prompt                                                                                                                                                     |
| escapes ≈ 0 with healthy catches                    | sustained            | gates earning trust; low-risk phase boundaries stay mechanical                                                                                                                                                                               |
| smell yield ≈ 0 over 10+ firings with smell escapes | —                    | specialist prompt or prior-art search too weak; read transcripts before tuning                                                                                                                                                               |
| smell never firing                                  | healthy volume       | size trigger miscalibrated; recheck the smell-reviewer's added-lines trigger in `_shared/review-loop.md` Step 2                                                                                                                              |
| one smell category dominating                       | —                    | strengthen matching coder-core write-time rule (cheaper to prevent)                                                                                                                                                                          |

4. **Report**: a short table of the numbers, then the flags from step 3 (or "calibration looks healthy"). Note once that metrics are counts only: refining the reviewer's rules needs the review transcripts.
