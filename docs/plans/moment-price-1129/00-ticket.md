# moment_price sums several short ranges so a repeated moment is not priced as the whole span between its first and last turn

Source: ~/agent-evals/queue/moment-price-sums-several-short-ranges-so-a.md

## Context
A hillclimb priced a moment that recurred four times (a refused push) with one since/until window from the first to the last refusal. The window held 80 minutes of unrelated subagent work, so the line read 39.7M tokens for four short refused calls. The script takes one range per call, and the skill says a repeated moment is one moment, so the wide window is the natural misuse.

## Done when
price accepts repeated --since/--until pairs (or several block ranges) and prints one summed line; a test with two short ranges far apart sums only those two. The hillclimb skill's price step says to pass one range per turn for a repeated moment.


## Comments

none
