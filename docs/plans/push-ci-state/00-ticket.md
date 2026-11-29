# Nothing reads dotfiles master CI after a push so it stays red for runs
Source: ~/agent-evals/queue/nothing-reads-dotfiles-master-ci-after-a-push-so.md

## Context
Dotfiles master CI failed on the same test across four runs before anyone looked; it was found only when the user
asked for a merge and a poll. The fix of that one test is closed; the gap is that no step reads CI after a push.
Cost about 3.0M tokens of polling and diagnosis in one session, plus red runs nobody saw.

## Done when
The push path (pull_keep_index or the push gate) prints the latest CI conclusion for the target branch, and a test
with a stubbed gh shows a failed run is named in the output. Fails today, passes after.

Lets the toolkit delete: the manual poll-master-CI step sessions run by hand.

## Comments
none
