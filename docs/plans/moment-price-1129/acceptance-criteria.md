# Acceptance Criteria — moment-price-1129

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — price accepts repeated --since/--until pairs (or several block ranges) and prints one summed line; a test with two short ranges far apart sums only those two. The hillclimb skill's price step says to pass one range per turn for a repeated moment.
- **AC2** — Pricing two short turns far apart in an export or a live session counts only the calls inside those two turns, not the unrelated work between them.
- **AC3** — A block, or a request, that falls in more than one of the given ranges is counted once in the calls and the tokens.
- **AC4** — The minutes of several ranges are added from the merged ranges and rounded once, so four 20 second ranges do not read as 0 min and a repeated range does not double the minutes.
- **AC5** — The line names every range as given, in command-line order, and the same range given twice is accepted and counted once.
- **AC6** — The order the ranges are given in does not change the totals.
- **AC7** — With `--json`, several ranges print the same five keys as one range, with the ranges in the label.
- **AC8** — Giving a different number of --since and --until flags, with either given more than once, exits 2 with a usage message that states both counts; a lone --since or --until, and an empty one, still exit 2 with today's usage text.
- **AC9** — If any one range is malformed, reversed, outside the export, or crosses midnight, the whole call stops with that range named and prints no line.
- **AC10** — A bad --since/--until pair among good ones stops the call before the ledger is read.
- **AC11** — A live window with no overlapping requests stops the whole call, names that window, and gives the check query for that window alone.
- **AC12** — A single range prints the same line, JSON, query and error messages as before the change.
- **AC13** — Several live windows are read from the ledger with one query.
- **AC15** — A comma list of block ranges prints the same line as the same ranges given with spaces.
- **AC16** — One bad part of a comma list stops the whole call with that part's message and prints no line.

## Rulings

The second sentence of the first criterion (the hillclimb skill's price step) is overridden: cut by the ruling of agent-evals-c3-owner, 2026-11-29, recorded in `03-decisions.md` and the spec's `## Plan Deviations`. Its first sentence stands.

## Manual only

- **AC14** — Running `price --session` on a real recent session with two windows minutes apart gives calls and tokens equal to the two single-window calls when no request overlaps both; it needs a live ledger the tests only stub.
