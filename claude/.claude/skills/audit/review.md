# Lane: review — the review flywheel

Analyze both sides of the flywheel:

- **Catches** — what the review loop (`/code`, `/fix`, `/review`, `/close-branch`) logs once per run (via `log-review-metrics`): repo, iter, disposition counts (`fix`/`ask`/`nit`/`blocker`), outcome buckets (`fixed`/`skipped_fp`), `test_intent`, `culled`, `result`, `level_must_fix`, `level_should_fix`, `level_nit`. Every row also carries `comment_noise`, always 0 and not reported. Rows dated before 2026-09-01 also carry `class_closed` and `fixed_classes`; do not report either.
- **Escapes** — what got PAST the gates (`~/.claude/review-escapes.jsonl` via `~/.claude/scripts/telemetry/log-escape`, fed by `/cc`, `/refactor`, `/close-branch`, and manual `/escape`): `stage_found`, `gate_missed`, `class`, `severity` (legacy rows), `guard`, `miss_reason`, `file`. `level` and `rule_id` are in `~/.claude/escape-text.jsonl`.
- **Scans** — what the deterministic scans found and how much was real (`~/.claude/scan-runs.jsonl` via `~/.claude/scripts/telemetry/log-scan`, fed by `/code` prohibition scans): `scan`, `stage`, `exit`, `candidates`, `confirmed`, `fixed`, `fp`.
- **Plans** — one row per finalized (or abandoned) plan (`~/.claude/spec-runs.jsonl` via `~/.claude/scripts/telemetry/log-spec-run`, fed by `/eng-spec`): `verdict`, `phases`, `criteria`, `decisions`, `research_q`, `gaps`, `falsified`.
- **Per-finding rows** — the same catches at finding granularity (`~/.claude/review-findings.jsonl` via `~/.claude/skills/review/log-review-finding`, fed by the review loop (`/code`, `/fix`, `/review`, `/close-branch`) and `/refactor`): `kind=run` rows carry `gate`, `scope`, `diff_loc`, `n_findings` including the silent runs; `kind=finding` rows carry `gate`, `disposition` (+ optional `blocker`), `class`, `level`, `rule_id`, `file`, `line`, `actioned`. A finding has one `kind=finding` row per field change: keep only the newest row (latest `date`) per `finding_id` before counting. This is the only source with a per-gate denominator and a per-finding join key.

## Instructions

1. **Locate the rows**: read `~/.claude/review-findings.jsonl`, `~/.claude/review-metrics.jsonl`, `~/.claude/review-escapes.jsonl`, `~/.claude/scan-runs.jsonl`, and `~/.claude/spec-runs.jsonl`. If `review-metrics.jsonl` is missing or empty, say so and stop. If `review-escapes.jsonl` is missing or empty, analyze catches and note that no escapes have been logged yet — don't interpret an empty escape log as proof of trustworthiness until catch volume is substantial.

1a. **Per-gate contribution** — read `~/.claude/review-findings.jsonl`. Skip with one line if missing or thin. Otherwise keep only the newest row (latest `date`) per `finding_id`, then per `gate`:

- **Yield and denominator**: findings per run, and the share of runs with `n_findings=0`. Report the raw pair; read it with the next two before judging.
- **Action rate**: `actioned=fixed` over all its findings. `skipped_fp` is the false-positive rate; `deferred` is the branch-exit queue this gate is feeding.
  **Never rank a queue-output gate by cost-per-`fixed`.** Its `fixed` stays near zero however well it performs; score `1 − skipped_fp/total` and cost per **real** finding (everything not `skipped_fp`) instead.
- **Marginal contribution**: for each finding, whether another gate named the same `file` within ±5 lines in the same branch. Mostly-shared = redundant with the loop; mostly-unique = not, whatever its cost.
- **Yield against `diff_loc`**: bucket runs by reviewed-diff size and report the buckets, never a pooled rate — a weak-looking gate may be reading oversized diffs.
- Keep the `-deep` tiers separate from their base agents throughout.

1b. **Scan precision** — read `~/.claude/scan-runs.jsonl`. Skip this step with one line if missing or empty. Only the prohibition and acceptance-stub scans are active; the three whole-tree sweeps that once fed this file are retired, so their rows are history — report them as such and never as a current rate. For each active scan, compute:

- **Precision**: `sum(confirmed) / sum(candidates)`. A scan trending toward zero is training its reader to skim; say so and propose tightening its threshold or retiring it. Report the raw pair, never the ratio alone — 3/4 and 300/400 are not the same evidence.
- **Did-not-run rate**: share of rows with `exit=2`. Any non-trivial rate means the scan is silently absent from runs that reported clean, and every clean report since is suspect.
- Report scan findings BESIDE the agent-gate numbers, never merged into them.

1d. **Per-class recall** — join `review-findings.jsonl` (`kind=finding`) and `review-escapes.jsonl` on `class`. Per class report the raw pair:

- **caught** = `kind=finding` rows of that class (newest row per `finding_id` only), listed by `gate`.
- **missed** = `review-escapes.jsonl` rows of that class, listed by `gate_missed`.
- **recall** = caught / (caught + missed), reported with both numbers beside it and never alone.

Read it by class, not by gate — the two sides only meet at the class. Three corrections:

- **Attribute a miss only to a gate that could have caught it.** `gate_missed=eng-spec` rows are plan defects, read them against step 1e instead.
- **A class with zero escapes is not a gate with perfect recall.** Zero escapes with no downstream capture point for the class = recall unmeasured (name the missing capture point), not perfect recall.
- **A class with no value in the logging vocabulary cannot be scored at all.** A domain with no `class` value of its own scores under `other`: report the missing value as an instrument defect, never a recall number.

Headline = the LOWEST-recall class a reviewer owns. Never propose retiring a gate on unmeasured recall; propose the missing capture point first.

1e. **Planning denominator** — read `~/.claude/spec-runs.jsonl` (`SPEC_RUNS_FILE`). Skip with one line if the file is absent or the rows are thin. The numerator is the count of `gate_missed=eng-spec` rows in `~/.claude/review-escapes.jsonl` (`REVIEW_ESCAPES_FILE`). Report defects per finalized plan AND per criterion (`sum(criteria)` across rows). Report `sum(falsified)` beside them — sweep yield is `falsified / (falsified + eng-spec escapes)`; a yield trending to zero over 10+ plans means the sweep is not running or is checking the wrong claims. Count `verdict=abandoned` rows separately, never drop them.

2. **Aggregate the `review_metrics` rows** from `~/.claude/review-metrics.jsonl` (`REVIEW_METRICS_FILE`), with jq/awk in a single pass over its output (redirect to a temp file if long). Compute:
   - **Run count** total and per repo. Exclude `lane=stage`, `lane=phase-gate`, and `lane=test-audit` rows from all loop math; they feed only their own metrics below.
   - **Iteration distribution**: runs at `iter=0`, `1`, `2`. A run reaches 2 whenever its first review's `fix` findings got a coder, so 2 is no tail — read it beside the share of runs with `fixed > 0`. Count rows at `3` or `oneshot` apart: they predate the present counter.
   - **Disposition totals and per-run averages**: `fix` / `ask` / `nit`, plus `blocker` as a share of `fix`.
   - **False-positive rate**: `sum(skipped_fp) / sum(fixed + skipped_fp + ask)` across runs where triage ran. This is the key calibration signal.
   - **Ask rate**: `sum(ask)` over the same denominator — high means findings are chronically arriving without a decidable correction. Exclude rows carrying `ask_outcome` from every yield denominator here (they are resolutions of an earlier `ask`, not new findings); report their split (`accepted`/`rejected`/`modified`) beside the ask rate instead, counting only the last `ask_outcome` row per `finding_id` (latest `date`), since `--correct` logs a second row for a corrected ask — rejected-heavy means the gate cries wolf.
   - **Test-intent yield**: firings = rows with `test_intent_ran=1`; findings = sum(`test_intent`). Findings-per-firing, split by `lane` (`phase-gate` = bug-pinning half, `test-audit` = cull + coverage-net + weak half, whose rows also carry `coverage_lost`).
   - **Cull volume**: sum(`culled`) and per-run average — diff-added tests the loop had to delete (`[test-cull]`).
   - **Smell yield**: sum(`smells`) and findings per run. Compare against `class=smell|duplication` escape volume.
   - **Complexity escapes**: count `class=complexity` rows (logged by `/refactor simplify`) separately from `smell`/`duplication` — Zero rows means the mode has not run — check that before reading the count.
   - **Result distribution**: `PASS` / `PASS WITH WARNINGS` / `NEEDS CHANGES`, with `NOT DISPATCHED` reported as its own bucket. Any other value on a pre-2026-09-01 row counts as no-verdict-recorded (`log-review-metrics` refuses an unknown verdict, so only those older rows can hold one).
   - **Escapes** (`~/.claude/review-escapes.jsonl`, `REVIEW_ESCAPES_FILE`; skip with one line if the file is absent): counts by `gate_missed`, by `class`, by `stage_found`; level mix from `~/.claude/escape-text.jsonl` (`ESCAPE_TEXT_FILE`; legacy rows by `severity`); per repo; by `lane` (`eng-spec` vs bare `code`); guard-rung distribution, bucketed by `guard` and split by `gate_missed`; counts by `class` and `miss_reason`. Headline per gate: **escape ratio** = its escapes vs. its catch volume over the same period.
   - If a repo filter was passed in arguments, scope everything to that repo.

3. **Interpret** — flag every hit:

| Signal                                              | Threshold            | Action                                                                                                                                                                                                                                       |
| --------------------------------------------------- | -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| FP rate                                             | > 30%                | reviewer over-flagging; name the false-finding class from the transcripts before any suppression rule goes into code-reviewer                                                                                                                |
| nit volume                                          | avg > 4/run          | reporting bar too low                                                                                                                                                                                                                        |
| blocker share                                       | > 15% of `fix`       | flag used for emphasis; check the tagged lines against the must-fix rules in `severity-core.md`                                                                                                                                                        |
| test_intent                                         | frequent > 0         | bug-pinning recurring; reinforce spec-first test writing in coders                                                                                                                                                                           |
| culled                                              | not trending to 0    | the coder overproducing tests; name the test class from the transcripts before any budget rule goes into `coder-core`. Sustained 0 at healthy volume = the coder's test volume holds |
| test-intent yield                                   | ≈ 0 over 10+ firings | tighten trigger at the dead lane's dispatch site (`code` phase gate or `test-audit`) or drop that half                                                                                                                                       |
| drift-gate escapes                                  | recurring            | phase drift gates untrustworthy; raise more phases to `risk: high` until zero                                                                                                                                                                |
| walkthrough / cc / pr-human `class=bug`             | any cluster          | reviewer missing real bugs; name the missed class from the escape rows before any rule goes into code-reviewer                                                                                                 |
| pr-bot escapes                                      | recurring class      | fold that class into the in-loop reviewer's domain (the lens runs too late)                                                                                                                                                                  |
| eng-spec escapes                                    | any volume           | never a review miss; remediate upstream in `/eng-spec` only. `plan-drift` clusters = criteria written un-runnable; `bug` clusters = wrong domain model in spec. Healthy shape = caught at phase-gate; arriving at `verify` / pr-human is not |
| walkthrough share of escapes                        | rising               | the skim dial: near-zero at healthy catch volume = walkthrough redundant, skimming safe; rising = walkthrough is load-bearing                                                                                                                |
| guard `none` share, plan-stage rows                 | rising               | finalization sweep waved through. Weight rungs 1–2 (`type` / `convention`); `rule`-heavy = guards parked in prompt budget                                                                                                                    |
| smell / duplication escapes                         | dominating           | smell gate not closing its gap; check its size trigger fires before re-tuning its prompt                                                                                                                                                     |
| escapes ≈ 0 with healthy catches                    | sustained            | gates earning trust; low-risk phase boundaries stay mechanical                                                                                                                                                                               |
| smell yield ≈ 0 over 10+ firings with smell escapes | —                    | specialist prompt or prior-art search too weak; read transcripts before tuning                                                                                                                                                               |
| smell never firing                                  | healthy volume       | 40-added-lines trigger miscalibrated; recheck the large-diff rule in `review_loop_plan.py`                                                                                                                                                          |
| one smell category dominating                       | —                    | strengthen matching coder-core write-time rule (cheaper to prevent)                                                                                                                                                                          |

4. **Report**: a short table of the numbers, then the flags from step 3 (or "calibration looks healthy"). Note the data limitation once: metrics are counts only — refining the reviewer's specific rules requires reading actual review transcripts, not this file.
